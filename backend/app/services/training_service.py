"""Training job orchestration and ML model metadata service."""

from typing import Any

from app.core.exceptions import ResourceNotFoundError, ValidationError
from app.core.security import AuthenticatedUser
from app.core.supabase import get_supabase_user_client
from app.schemas.training import TrainingStartRequest
from app.services.dataset_service import DatasetService, _log_audit
from app.utils.validators import validate_uuid


class TrainingService:
    """Manages asynchronous LSTM training jobs and model registry queries."""

    def __init__(self, dataset_service: DatasetService | None = None) -> None:
        self.dataset_service = dataset_service or DatasetService()

    def start_training(
        self,
        user: AuthenticatedUser,
        request: TrainingStartRequest,
    ) -> dict[str, Any]:
        dataset = self.dataset_service.get_dataset(user, request.dataset_id)
        if dataset.get("validation_status") != "valid":
            raise ValidationError("Dataset must pass validation before training.")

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
