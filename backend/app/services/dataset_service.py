"""Dataset upload, validation, metadata persistence, and deletion service."""

from typing import Any

from app.core.exceptions import ResourceNotFoundError
from app.core.security import AuthenticatedUser
from app.core.supabase import get_supabase_user_client
from app.schemas.dataset import DatasetColumnMapping
from app.services.preprocessing_service import (
    load_dataset_dataframe,
    validate_eeg_dataframe,
)
from app.services.storage_service import StorageService
from app.utils.logging import get_logger
from app.utils.validators import validate_upload_file, validate_uuid

logger = get_logger(__name__)


def _log_audit(
    user: AuthenticatedUser,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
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


class DatasetService:
    """Manages EEG dataset lifecycle in Supabase PostgreSQL and Storage."""

    def __init__(self, storage: StorageService | None = None) -> None:
        self.storage = storage or StorageService()

    def upload_and_validate(
        self,
        user: AuthenticatedUser,
        filename: str,
        file_bytes: bytes,
        dataset_name: str | None = None,
        mapping: DatasetColumnMapping | None = None,
    ) -> dict[str, Any]:
        sanitized_name, file_format = validate_upload_file(filename, len(file_bytes))

        # Validate structure in a secure temporary file before persisting
        with self.storage.temporary_file(suffix=f".{file_format}", content=file_bytes) as tmp_path:
            df = load_dataset_dataframe(tmp_path, file_format)
            summary = validate_eeg_dataframe(df, mapping=mapping)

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
        self.storage.delete_file(dataset["storage_path"])
        client = get_supabase_user_client(user.access_token)
        client.table("eeg_datasets").delete().eq("id", dataset["id"]).eq("user_id", user.id).execute()
        _log_audit(user, "dataset.delete", "eeg_datasets", dataset["id"])
        return {"success": True, "deleted_id": dataset["id"]}

    def validate_dataset(
        self,
        user: AuthenticatedUser,
        dataset_id: str,
        mapping: DatasetColumnMapping | None = None,
    ) -> dict[str, Any]:
        dataset = self.get_dataset(user, dataset_id)
        raw_bytes = self.storage.download_bytes(dataset["storage_path"])
        fmt = dataset["file_format"]

        with self.storage.temporary_file(suffix=f".{fmt}", content=raw_bytes) as tmp_path:
            df = load_dataset_dataframe(tmp_path, fmt)
            summary = validate_eeg_dataframe(df, mapping=mapping)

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
