"""Celery background worker for asynchronous LSTM training and artifact publishing."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import uuid

from celery import Celery

from app.config import get_settings
from app.core.supabase import get_supabase_admin_client
from app.ml.train import train_and_evaluate_lstm
from app.schemas.dataset import DatasetColumnMapping
from app.services.preprocessing_service import (
    load_dataset_dataframe,
    preprocess_eeg_dataframe,
)
from app.services.storage_service import StorageService
from app.utils.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

celery_app = Celery(
    "eeg_seizure_worker",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_soft_time_limit=1800,
    task_time_limit=2100,
)


@celery_app.task(bind=True, name="app.workers.tasks.run_lstm_training_task")
def run_lstm_training_task(
    self: Any,
    job_id: str,
    user_id: str,
    dataset_storage_path: str,
    dataset_format: str,
    config_payload: dict[str, Any],
) -> dict[str, Any]:
    """Execute EEG preprocessing, LSTM training, evaluation, and artifact upload."""
    admin_client = get_supabase_admin_client()
    storage = StorageService()
    logs: list[str] = ["Worker picked up training job."]

    def _update_job(fields: dict[str, Any]) -> None:
        admin_client.table("training_jobs").update(fields).eq("id", job_id).execute()

    try:
        _update_job(
            {
                "status": "running",
                "started_at": datetime.now(timezone.utc).isoformat(),
                "progress": 5.0,
                "logs": logs,
            }
        )

        raw_bytes = storage.download_bytes(dataset_storage_path)
        logs.append("Downloaded dataset from Supabase Storage.")
        _update_job({"progress": 15.0, "logs": logs})

        mapping_data = config_payload.get("column_mapping")
        mapping = DatasetColumnMapping(**mapping_data) if mapping_data else None

        with storage.temporary_file(suffix=f".{dataset_format}", content=raw_bytes) as tmp_path:
            df = load_dataset_dataframe(tmp_path, dataset_format)

        preprocessed = preprocess_eeg_dataframe(
            df=df,
            classification_mode=config_payload.get("classification_mode", "binary"),
            test_size=float(config_payload.get("test_size", 0.2)),
            val_size=float(config_payload.get("val_size", 0.15)),
            random_seed=int(config_payload.get("random_seed", 42)),
            use_group_split=bool(config_payload.get("use_group_split", True)),
            mapping=mapping,
        )
        logs.append(
            f"Preprocessed dataset ({preprocessed.split_strategy}): "
            f"train={len(preprocessed.X_train)}, val={len(preprocessed.X_val)}, "
            f"test={len(preprocessed.X_test)}."
        )
        _update_job({"progress": 25.0, "logs": logs})

        model_id = str(uuid.uuid4())
        artifact_dir: Path = settings.artifacts_path / model_id

        def on_epoch(epoch: int, total_epochs: int, epoch_logs: dict[str, float]) -> None:
            pct = 25.0 + (epoch / max(total_epochs, 1)) * 60.0
            msg = (
                f"Epoch {epoch}/{total_epochs} - "
                f"loss={epoch_logs.get('loss', 0.0):.4f}, "
                f"val_loss={epoch_logs.get('val_loss', 0.0):.4f}, "
                f"val_acc={epoch_logs.get('val_accuracy', 0.0):.4f}"
            )
            logs.append(msg)
            _update_job({"progress": round(min(pct, 85.0), 2), "logs": logs[-50:]})

        result = train_and_evaluate_lstm(
            data=preprocessed,
            artifact_dir=artifact_dir,
            epochs=int(config_payload.get("epochs", 30)),
            batch_size=int(config_payload.get("batch_size", 32)),
            lstm_units_1=int(config_payload.get("lstm_units_1", 64)),
            lstm_units_2=int(config_payload.get("lstm_units_2", 32)),
            dropout_rate=float(config_payload.get("dropout_rate", 0.3)),
            dense_units=int(config_payload.get("dense_units", 32)),
            learning_rate=float(config_payload.get("learning_rate", 0.001)),
            random_seed=int(config_payload.get("random_seed", 42)),
            use_class_weights=bool(config_payload.get("use_class_weights", True)),
            on_epoch=on_epoch,
        )

        # Upload model artifacts & plots to Supabase Storage
        storage_prefix = f"{user_id}/models/{model_id}"
        for artifact_file in artifact_dir.iterdir():
            if artifact_file.is_file():
                ctype = "image/png" if artifact_file.suffix == ".png" else "application/octet-stream"
                storage.upload_file(
                    f"{storage_prefix}/{artifact_file.name}",
                    artifact_file,
                    content_type=ctype,
                )
        logs.append("Uploaded trained model artifacts and evaluation plots to Supabase Storage.")

        # Determine next version number for this user
        existing_models = (
            admin_client.table("ml_models")
            .select("id")
            .eq("user_id", user_id)
            .execute()
        )
        version_num = len(existing_models.data or []) + 1
        model_version = f"1.0.{version_num}"

        # Deactivate prior active models for this user
        admin_client.table("ml_models").update({"is_active": False}).eq("user_id", user_id).execute()

        admin_client.table("ml_models").insert(
            {
                "id": model_id,
                "user_id": user_id,
                "training_job_id": job_id,
                "model_name": config_payload.get("model_name", "eeg-lstm-classifier"),
                "model_version": model_version,
                "storage_path": storage_prefix,
                "model_type": "lstm",
                "classification_mode": preprocessed.classification_mode,
                "evaluation_metrics": result["evaluation_metrics"],
                "is_active": True,
            }
        ).execute()

        logs.append(f"Registered model {model_id} (v{model_version}) as active.")
        _update_job(
            {
                "status": "completed",
                "progress": 100.0,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "logs": logs[-50:],
            }
        )
        return {"job_id": job_id, "model_id": model_id, "status": "completed"}

    except Exception as exc:
        logger.error("Training job %s failed: %s", job_id, exc, exc_info=True)
        logs.append(f"Training failed: {exc}")
        _update_job(
            {
                "status": "failed",
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "error_message": str(exc)[:1000],
                "logs": logs[-50:],
            }
        )
        raise
