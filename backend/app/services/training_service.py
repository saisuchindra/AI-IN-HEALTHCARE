"""Training job orchestration and ML model metadata service."""

from typing import Any

from psycopg.types.json import Jsonb

from app.config import get_settings
from app.core.exceptions import ResourceNotFoundError, ValidationError
from app.core.neon_db import get_neon_pool
from app.core.security import AuthenticatedUser
from app.core.supabase import get_supabase_user_client
from app.schemas.training import TrainingStartRequest
from app.services.dataset_service import DatasetService, _log_audit, _serialize_row
from app.utils.validators import validate_uuid


class TrainingService:
    """Manages asynchronous LSTM training jobs and model registry queries."""

    def __init__(self, dataset_service: DatasetService | None = None) -> None:
        self.dataset_service = dataset_service or DatasetService()
        self.settings = get_settings()

    def start_training(
        self,
        user: AuthenticatedUser,
        request: TrainingStartRequest,
    ) -> dict[str, Any]:
        dataset = self.dataset_service.get_dataset(user, request.dataset_id)
        if dataset.get("validation_status") != "valid":
            raise ValidationError("Dataset must pass validation before training.")

        if self.settings.use_neon_db:
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                row = conn.execute(
                    """
                    INSERT INTO public.neon_training_jobs (
                        user_id, dataset_id, status, model_type, classification_mode,
                        epochs, batch_size, progress, logs
                    )
                    VALUES (%s, %s, 'queued', 'lstm', %s, %s, %s, 0.0, %s)
                    RETURNING *
                    """,
                    (
                        user.id,
                        dataset["id"],
                        request.classification_mode,
                        request.epochs,
                        request.batch_size,
                        Jsonb(["Training job queued."]),
                    ),
                ).fetchone()
                conn.commit()
            job = _serialize_row(row)
            try:
                from app.workers.tasks import run_lstm_training_task

                run_lstm_training_task.delay(
                    job_id=job["id"],
                    user_id=user.id,
                    dataset_storage_path=dataset["storage_path"],
                    dataset_format=dataset["file_format"],
                    config_payload=request.model_dump(),
                )
            except Exception as exc:
                with pool.connection() as conn:
                    row = conn.execute(
                        """
                        UPDATE public.neon_training_jobs
                        SET status = 'failed',
                            error_message = %s,
                            logs = %s
                        WHERE id = %s
                        RETURNING *
                        """,
                        (
                            f"Celery broker unavailable: {exc}",
                            Jsonb(["Training job queued.", f"Failed to dispatch to worker: {exc}"]),
                            job["id"],
                        ),
                    ).fetchone()
                    conn.commit()
                job = _serialize_row(row)
            return job

        client = get_supabase_user_client(user.access_token)
        job_row = {
            "user_id": user.id,
            "dataset_id": dataset["id"],
            "status": "queued",
            "model_type": "lstm",
            "classification_mode": request.classification_mode,
            "epochs": request.epochs,
            "batch_size": request.batch_size,
            "progress": 0.0,
            "logs": ["Training job queued."],
        }
        res = client.table("training_jobs").insert(job_row).execute()
        job = res.data[0]

        from app.workers.tasks import run_lstm_training_task

        task = run_lstm_training_task.delay(
            job_id=job["id"],
            user_id=user.id,
            dataset_storage_path=dataset["storage_path"],
            dataset_format=dataset["file_format"],
            config_payload=request.model_dump(),
        )

        updated = (
            client.table("training_jobs")
            .update({"celery_task_id": task.id})
            .eq("id", job["id"])
            .eq("user_id", user.id)
            .execute()
        )
        _log_audit(user, "training.start", "training_jobs", job["id"])
        return updated.data[0] if updated.data else job

    def list_jobs(self, user: AuthenticatedUser) -> list[dict[str, Any]]:
        if self.settings.use_neon_db:
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                rows = conn.execute(
                    """
                    SELECT * FROM public.neon_training_jobs
                    WHERE user_id = %s
                    ORDER BY created_at DESC
                    """,
                    (user.id,),
                ).fetchall()
            return [_serialize_row(r) for r in rows]

        client = get_supabase_user_client(user.access_token)
        res = (
            client.table("training_jobs")
            .select("*")
            .eq("user_id", user.id)
            .order("created_at", desc=True)
            .execute()
        )
        return res.data or []

    def get_job(self, user: AuthenticatedUser, job_id: str) -> dict[str, Any]:
        valid_id = validate_uuid(job_id, "job_id")
        if self.settings.use_neon_db:
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                row = conn.execute(
                    """
                    SELECT * FROM public.neon_training_jobs
                    WHERE id = %s AND user_id = %s
                    """,
                    (valid_id, user.id),
                ).fetchone()
            if not row:
                raise ResourceNotFoundError(f"Training job '{valid_id}' not found.")
            return _serialize_row(row)

        client = get_supabase_user_client(user.access_token)
        res = (
            client.table("training_jobs")
            .select("*")
            .eq("id", valid_id)
            .eq("user_id", user.id)
            .maybe_single()
            .execute()
        )
        if not res.data:
            raise ResourceNotFoundError(f"Training job '{valid_id}' not found.")
        return res.data

    def cancel_job(self, user: AuthenticatedUser, job_id: str) -> dict[str, Any]:
        job = self.get_job(user, job_id)
        if job["status"] in ("completed", "failed", "cancelled"):
            return job

        if self.settings.use_neon_db:
            logs = list(job.get("logs") or [])
            logs.append("Training job cancelled by user.")
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                row = conn.execute(
                    """
                    UPDATE public.neon_training_jobs
                    SET status = 'cancelled', logs = %s
                    WHERE id = %s AND user_id = %s
                    RETURNING *
                    """,
                    (Jsonb(logs), job["id"], user.id),
                ).fetchone()
                conn.commit()
            return _serialize_row(row)

        if job.get("celery_task_id"):
            from app.workers.tasks import celery_app

            celery_app.control.revoke(job["celery_task_id"], terminate=True)

        client = get_supabase_user_client(user.access_token)
        logs = list(job.get("logs") or [])
        logs.append("Training job cancelled by user.")
        res = (
            client.table("training_jobs")
            .update({"status": "cancelled", "logs": logs})
            .eq("id", job["id"])
            .eq("user_id", user.id)
            .execute()
        )
        _log_audit(user, "training.cancel", "training_jobs", job["id"])
        return res.data[0]

    def list_models(self, user: AuthenticatedUser) -> list[dict[str, Any]]:
        if self.settings.use_neon_db:
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                rows = conn.execute(
                    """
                    SELECT * FROM public.neon_ml_models
                    WHERE user_id = %s
                    ORDER BY created_at DESC
                    """,
                    (user.id,),
                ).fetchall()
            return [_serialize_row(r) for r in rows]

        client = get_supabase_user_client(user.access_token)
        res = (
            client.table("ml_models")
            .select("*")
            .eq("user_id", user.id)
            .order("created_at", desc=True)
            .execute()
        )
        return res.data or []

    def get_model(self, user: AuthenticatedUser, model_id: str) -> dict[str, Any]:
        valid_id = validate_uuid(model_id, "model_id")
        if self.settings.use_neon_db:
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                row = conn.execute(
                    """
                    SELECT * FROM public.neon_ml_models
                    WHERE id = %s AND user_id = %s
                    """,
                    (valid_id, user.id),
                ).fetchone()
            if not row:
                raise ResourceNotFoundError(f"Model '{valid_id}' not found.")
            return _serialize_row(row)

        client = get_supabase_user_client(user.access_token)
        res = (
            client.table("ml_models")
            .select("*")
            .eq("id", valid_id)
            .eq("user_id", user.id)
            .maybe_single()
            .execute()
        )
        if not res.data:
            raise ResourceNotFoundError(f"Model '{valid_id}' not found.")
        return res.data
