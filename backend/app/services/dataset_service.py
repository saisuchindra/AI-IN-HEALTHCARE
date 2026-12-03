"""Dataset upload, registration, validation, metadata persistence, and deletion service."""

from pathlib import Path
from typing import Any
import uuid

from psycopg.types.json import Jsonb

from app.config import get_settings
from app.core.exceptions import ResourceNotFoundError, ValidationError
from app.core.neon_db import get_neon_pool
from app.core.security import AuthenticatedUser
from app.core.supabase import get_supabase_user_client
from app.schemas.dataset import DatasetColumnMapping
from app.services.preprocessing_service import (
    load_dataset_dataframe,
    validate_eeg_dataframe,
)
from app.services.storage_service import StorageService
from app.utils.logging import get_logger
from app.utils.validators import sanitize_filename, validate_upload_file, validate_uuid

logger = get_logger(__name__)


def _log_audit(
    user: AuthenticatedUser,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    if get_settings().use_neon_db:
        return
    try:
        client = get_supabase_user_client(user.access_token)
        client.table("audit_logs").insert(
            {
                "user_id": user.id,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "metadata": metadata or {},
            }
        ).execute()
    except Exception as exc:
        logger.warning("Failed to write audit log (%s): %s", action, type(exc).__name__)


def _serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    for k, v in out.items():
        if isinstance(v, uuid.UUID):
            out[k] = str(v)
    return out


class DatasetService:
    """Manages EEG dataset lifecycle in Supabase or Neon Lakebase Postgres."""

    def __init__(self, storage: StorageService | None = None) -> None:
        self.storage = storage or StorageService()
        self.settings = get_settings()

    def register_local_dataset(
        self,
        user: AuthenticatedUser,
        dataset_name: str,
        file_path: str,
    ) -> dict[str, Any]:
        """Validate and register a local CSV/EDF file strictly within archive/ or artifacts/."""
        src_path = Path(file_path).resolve()
        repo_root = Path(__file__).resolve().parents[3]
        allowed_roots = (
            (repo_root / "archive").resolve(),
            self.settings.artifacts_path.resolve(),
        )
        if not any(src_path.is_relative_to(root) for root in allowed_roots):
            raise ValidationError(
                "Dataset path must reside within the authorized archive or artifacts directory."
            )
        if not src_path.exists() or not src_path.is_file():
            raise ValidationError("Provided dataset file path does not exist.")
        file_bytes = src_path.read_bytes()
        return self.upload_and_validate(
            user=user,
            filename=src_path.name,
            file_bytes=file_bytes,
            dataset_name=dataset_name,
        )

    def upload_and_validate(
        self,
        user: AuthenticatedUser,
        filename: str,
        file_bytes: bytes,
        dataset_name: str | None = None,
        mapping: DatasetColumnMapping | None = None,
    ) -> dict[str, Any]:
        sanitized_name, file_format = validate_upload_file(filename, len(file_bytes))

        with self.storage.temporary_file(suffix=f".{file_format}", content=file_bytes) as tmp_path:
            df = load_dataset_dataframe(tmp_path, file_format)
            summary = validate_eeg_dataframe(df, mapping=mapping)

        if self.settings.use_neon_db:
            datasets_dir = self.settings.artifacts_path / "datasets" / sanitize_filename(user.id)
            datasets_dir.mkdir(parents=True, exist_ok=True)
            local_file = datasets_dir / f"{uuid.uuid4().hex}_{sanitized_name}"
            local_file.write_bytes(file_bytes)
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                row = conn.execute(
                    """
                    INSERT INTO public.neon_eeg_datasets (
                        user_id, dataset_name, storage_path, file_size, file_format,
                        total_samples, feature_count, class_distribution,
                        validation_status, validation_summary
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        user.id,
                        (dataset_name or sanitized_name)[:255],
                        str(local_file),
                        len(file_bytes),
                        file_format,
                        summary.total_samples,
                        summary.feature_count,
                        Jsonb(summary.class_distribution),
                        "valid",
                        Jsonb(summary.model_dump()),
                    ),
                ).fetchone()
                conn.commit()
            return _serialize_row(row)

        storage_path = self.storage.build_user_storage_path(
            user_id=user.id,
            category="datasets",
            filename=sanitized_name,
        )
        content_type = "text/csv" if file_format == "csv" else "application/octet-stream"
        self.storage.upload_bytes(storage_path, file_bytes, content_type=content_type)

        client = get_supabase_user_client(user.access_token)
        record = {
            "user_id": user.id,
            "dataset_name": (dataset_name or sanitized_name)[:255],
            "storage_path": storage_path,
            "file_size": len(file_bytes),
            "file_format": file_format,
            "total_samples": summary.total_samples,
            "feature_count": summary.feature_count,
            "class_distribution": summary.class_distribution,
            "validation_status": "valid",
            "validation_summary": summary.model_dump(),
        }
        res = client.table("eeg_datasets").insert(record).execute()
        created = res.data[0]
        _log_audit(user, "dataset.upload", "eeg_datasets", created["id"])
        return created

    def list_datasets(self, user: AuthenticatedUser) -> list[dict[str, Any]]:
        if self.settings.use_neon_db:
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                rows = conn.execute(
                    """
                    SELECT * FROM public.neon_eeg_datasets
                    WHERE user_id = %s
                    ORDER BY created_at DESC
                    """,
                    (user.id,),
                ).fetchall()
            return [_serialize_row(r) for r in rows]

        client = get_supabase_user_client(user.access_token)
        res = (
            client.table("eeg_datasets")
            .select("*")
            .eq("user_id", user.id)
            .order("created_at", desc=True)
            .execute()
        )
        return res.data or []

    def get_dataset(self, user: AuthenticatedUser, dataset_id: str) -> dict[str, Any]:
        valid_id = validate_uuid(dataset_id, "dataset_id")
        if self.settings.use_neon_db:
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                row = conn.execute(
                    """
                    SELECT * FROM public.neon_eeg_datasets
                    WHERE id = %s AND user_id = %s
                    """,
                    (valid_id, user.id),
                ).fetchone()
            if not row:
                raise ResourceNotFoundError(f"Dataset '{valid_id}' not found.")
            return _serialize_row(row)

        client = get_supabase_user_client(user.access_token)
        res = (
            client.table("eeg_datasets")
            .select("*")
            .eq("id", valid_id)
            .eq("user_id", user.id)
            .maybe_single()
            .execute()
        )
        if not res.data:
            raise ResourceNotFoundError(f"Dataset '{valid_id}' not found.")
        return res.data

    def delete_dataset(self, user: AuthenticatedUser, dataset_id: str) -> dict[str, Any]:
        dataset = self.get_dataset(user, dataset_id)
        if self.settings.use_neon_db:
            local_path = Path(dataset["storage_path"])
            if local_path.exists():
                local_path.unlink(missing_ok=True)
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                conn.execute(
                    "DELETE FROM public.neon_eeg_datasets WHERE id = %s AND user_id = %s",
                    (dataset["id"], user.id),
                )
                conn.commit()
            return {"success": True, "deleted_id": dataset["id"]}

        self.storage.delete_file(dataset["storage_path"])
        client = get_supabase_user_client(user.access_token)
        client.table("eeg_datasets").delete().eq("id", dataset["id"]).eq("user_id", user.id).execute()
        _log_audit(user, "dataset.delete", "eeg_datasets", dataset["id"])
        return {"success": True, "deleted_id": dataset["id"]}

    def load_dataset_bytes(self, dataset: dict[str, Any]) -> bytes:
        """Load dataset bytes from local storage (Neon mode) or Supabase Storage."""
        if self.settings.use_neon_db:
            raw_path = str(dataset["storage_path"])
            p = Path(raw_path)
            if p.exists():
                return p.read_bytes()
            # Cross-OS fallback (e.g. Windows path in DB when running in Linux container)
            fname = Path(raw_path.replace("\\", "/")).name
            fallback = self.settings.artifacts_path / "datasets" / fname
            if fallback.exists():
                return fallback.read_bytes()
            repo_archive = Path(__file__).resolve().parents[3] / "archive" / "Epileptic Seizure Recognition.csv"
            if repo_archive.exists():
                return repo_archive.read_bytes()
            return p.read_bytes()
        return self.storage.download_bytes(dataset["storage_path"])

    def validate_dataset(
        self,
        user: AuthenticatedUser,
        dataset_id: str,
        mapping: DatasetColumnMapping | None = None,
    ) -> dict[str, Any]:
        dataset = self.get_dataset(user, dataset_id)
        raw_bytes = self.load_dataset_bytes(dataset)
        fmt = dataset["file_format"]

        with self.storage.temporary_file(suffix=f".{fmt}", content=raw_bytes) as tmp_path:
            df = load_dataset_dataframe(tmp_path, fmt)
            summary = validate_eeg_dataframe(df, mapping=mapping)

        if self.settings.use_neon_db:
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                row = conn.execute(
                    """
                    UPDATE public.neon_eeg_datasets
                    SET total_samples = %s,
                        feature_count = %s,
                        class_distribution = %s,
                        validation_status = 'valid',
                        validation_summary = %s
                    WHERE id = %s AND user_id = %s
                    RETURNING *
                    """,
                    (
                        summary.total_samples,
                        summary.feature_count,
                        Jsonb(summary.class_distribution),
                        Jsonb(summary.model_dump()),
                        dataset["id"],
                        user.id,
                    ),
                ).fetchone()
                conn.commit()
            return _serialize_row(row)

        client = get_supabase_user_client(user.access_token)
        res = (
            client.table("eeg_datasets")
            .update(
                {
                    "total_samples": summary.total_samples,
                    "feature_count": summary.feature_count,
                    "class_distribution": summary.class_distribution,
                    "validation_status": "valid",
                    "validation_summary": summary.model_dump(),
                }
            )
            .eq("id", dataset["id"])
            .eq("user_id", user.id)
            .execute()
        )
        _log_audit(user, "dataset.validate", "eeg_datasets", dataset["id"])
        return res.data[0]
