"""Prediction service connecting Supabase/Neon model registry, storage, and real LSTM inference."""

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from psycopg.types.json import Jsonb

from app.config import get_settings
from app.core.exceptions import ModelNotTrainedError, ResourceNotFoundError, ValidationError
from app.core.neon_db import get_neon_pool
from app.core.security import AuthenticatedUser
from app.core.supabase import get_supabase_user_client
from app.ml.predict import LoadedModelBundle, model_cache, predict_signals
from app.schemas.prediction import (
    EXPERIMENTAL_DISCLAIMER,
    BatchPredictionItem,
    BatchPredictionResponse,
    PredictionResponse,
    SinglePredictionRequest,
)
from app.services.dataset_service import _log_audit, _serialize_row
from app.services.preprocessing_service import EXPECTED_SIGNAL_COUNT, inspect_and_resolve_columns
from app.services.storage_service import StorageService
from app.utils.validators import validate_upload_file, validate_uuid


class PredictionService:
    """Runs real EEG seizure classification predictions and records history."""

    def __init__(self, storage: StorageService | None = None) -> None:
        self.storage = storage or StorageService()
        self.settings = get_settings()

    def _resolve_user_model(
        self,
        user: AuthenticatedUser,
        model_id: str | None = None,
    ) -> dict[str, Any]:
        if self.settings.use_neon_db:
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                if model_id:
                    valid_id = validate_uuid(model_id, "model_id")
                    row = conn.execute(
                        "SELECT * FROM public.neon_ml_models WHERE id = %s AND user_id = %s",
                        (valid_id, user.id),
                    ).fetchone()
                else:
                    row = conn.execute(
                        """
                        SELECT * FROM public.neon_ml_models
                        WHERE user_id = %s AND is_active = true
                        ORDER BY created_at DESC
                        LIMIT 1
                        """,
                        (user.id,),
                    ).fetchone()
            if not row:
                raise ModelNotTrainedError()
            return _serialize_row(row)

        client = get_supabase_user_client(user.access_token)
        if model_id:
            valid_id = validate_uuid(model_id, "model_id")
            res = (
                client.table("ml_models")
                .select("*")
                .eq("id", valid_id)
                .eq("user_id", user.id)
                .maybe_single()
                .execute()
            )
            if not res.data:
                raise ModelNotTrainedError(f"Trained model '{valid_id}' was not found.")
            return res.data

        res = (
            client.table("ml_models")
            .select("*")
            .eq("user_id", user.id)
            .eq("is_active", True)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        if not res.data:
            raise ModelNotTrainedError()
        return res.data[0]

    def _ensure_local_artifacts(self, model_record: dict[str, Any]) -> Path:
        storage_path = Path(model_record["storage_path"])
        if storage_path.exists() and (storage_path / "model.keras").exists():
            return storage_path

        # Cross-OS fallback for Neon local artifacts (artifacts/models/<id> or repo-root artifacts/models/<id>)
        for base in (
            self.settings.artifacts_path / "models" / model_record["id"],
            Path(__file__).resolve().parents[3] / "artifacts" / "models" / model_record["id"],
        ):
            if base.exists() and (base / "model.keras").exists():
                return base

        model_dir = self.settings.artifacts_path / model_record["id"]
        model_dir.mkdir(parents=True, exist_ok=True)
        storage_prefix = model_record["storage_path"].rstrip("/")

        required_files = [
            "model.keras",
            "scaler.joblib",
            "label_encoder.joblib",
            "model_config.json",
        ]
        for fname in required_files:
            local_file = model_dir / fname
            if not local_file.exists():
                try:
                    content = self.storage.download_bytes(f"{storage_prefix}/{fname}")
                    local_file.write_bytes(content)
                except Exception as exc:
                    raise ModelNotTrainedError(
                        f"Required model artifact '{fname}' is missing from storage."
                    ) from exc
        return model_dir

    def _load_bundle(self, model_record: dict[str, Any]) -> LoadedModelBundle:
        local_dir = self._ensure_local_artifacts(model_record)
        return model_cache.get_or_load(model_record["id"], local_dir)

    def predict_single(
        self,
        user: AuthenticatedUser,
        request: SinglePredictionRequest,
    ) -> PredictionResponse:
        model_record = self._resolve_user_model(user, request.model_id)
        bundle = self._load_bundle(model_record)

        signal_arr = np.asarray(request.signal, dtype=np.float32).reshape(1, EXPECTED_SIGNAL_COUNT)
        outputs = predict_signals(signal_arr, bundle)
        result = outputs[0]

        if self.settings.use_neon_db:
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                row = conn.execute(
                    """
                    INSERT INTO public.neon_predictions (
                        user_id, dataset_id, model_id, prediction_type,
                        predicted_class, confidence, probabilities
                    )
                    VALUES (%s, %s, %s, 'classification', %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        user.id,
                        model_record.get("dataset_id"),
                        model_record["id"],
                        int(result["class_label"]),
                        float(result["probability"]),
                        Jsonb(result["probabilities"]),
                    ),
                ).fetchone()
                conn.commit()
            pred_id = str(row["id"]) if row else None
        else:
            client = get_supabase_user_client(user.access_token)
            inserted = (
                client.table("predictions")
                .insert(
                    {
                        "user_id": user.id,
                        "model_id": model_record["id"],
                        "prediction_type": "classification",
                        "predicted_class": result["class_label"],
                        "confidence": result["probability"],
                        "probabilities": result["probabilities"],
                    }
                )
                .execute()
            )
            pred_id = inserted.data[0]["id"] if inserted.data else None
            _log_audit(user, "prediction.single", "predictions", pred_id)

        return PredictionResponse(
            success=True,
            prediction_id=pred_id,
            prediction=result["prediction"],
            class_label=result["class_label"],
            probability=result["probability"],
            probabilities=result["probabilities"],
            model_id=model_record["id"],
            model_version=model_record["model_version"],
            classification_mode=bundle.classification_mode,
            prediction_type="classification",
            disclaimer=EXPERIMENTAL_DISCLAIMER,
        )

    def predict_csv(
        self,
        user: AuthenticatedUser,
        filename: str,
        file_bytes: bytes,
        model_id: str | None = None,
    ) -> BatchPredictionResponse:
        sanitized, fmt = validate_upload_file(filename, len(file_bytes))
        if fmt != "csv":
            raise ValidationError("Batch prediction upload currently supports CSV files.")

        model_record = self._resolve_user_model(user, model_id)
        bundle = self._load_bundle(model_record)

        with self.storage.temporary_file(suffix=".csv", content=file_bytes) as tmp_path:
            try:
                df = pd.read_csv(tmp_path)
            except Exception as exc:
                raise ValidationError(f"Invalid CSV file: {exc}") from exc

        if df.empty:
            raise ValidationError("Uploaded prediction CSV is empty.")

        expected_cols = bundle.config.get("signal_columns")
        if expected_cols and all(c in df.columns for c in expected_cols):
            signal_df = df[expected_cols]
        elif df.shape[1] == EXPECTED_SIGNAL_COUNT:
            signal_df = df
        else:
            _, _, resolved_cols = inspect_and_resolve_columns(df)
            signal_df = df[resolved_cols]

        numeric_df = signal_df.apply(pd.to_numeric, errors="coerce")
        if numeric_df.isna().any().any():
            raise ValidationError("Prediction CSV contains missing or non-numeric EEG values.")

        outputs = predict_signals(numeric_df.to_numpy(dtype=np.float32), bundle)

        if self.settings.use_neon_db:
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                for out in outputs:
                    conn.execute(
                        """
                        INSERT INTO public.neon_predictions (
                            user_id, dataset_id, model_id, prediction_type,
                            predicted_class, confidence, probabilities
                        )
                        VALUES (%s, %s, %s, 'classification', %s, %s, %s)
                        """,
                        (
                            user.id,
                            model_record.get("dataset_id"),
                            model_record["id"],
                            int(out["class_label"]),
                            float(out["probability"]),
                            Jsonb(out["probabilities"]),
                        ),
                    )
                conn.commit()
        else:
            client = get_supabase_user_client(user.access_token)
            rows_to_insert = [
                {
                    "user_id": user.id,
                    "model_id": model_record["id"],
                    "prediction_type": "classification",
                    "predicted_class": out["class_label"],
                    "confidence": out["probability"],
                    "probabilities": out["probabilities"],
                }
                for out in outputs
            ]
            if rows_to_insert:
                client.table("predictions").insert(rows_to_insert).execute()

            _log_audit(
                user,
                "prediction.batch",
                "ml_models",
                model_record["id"],
                metadata={"filename": sanitized, "sample_count": len(outputs)},
            )

        items = [
            BatchPredictionItem(
                row_index=idx,
                prediction=out["prediction"],
                class_label=out["class_label"],
                probability=out["probability"],
                probabilities=out["probabilities"],
            )
            for idx, out in enumerate(outputs)
        ]

        return BatchPredictionResponse(
            success=True,
            total_samples=len(items),
            model_id=model_record["id"],
            model_version=model_record["model_version"],
            classification_mode=bundle.classification_mode,
            prediction_type="classification",
            predictions=items,
            disclaimer=EXPERIMENTAL_DISCLAIMER,
        )

    def get_history(self, user: AuthenticatedUser) -> list[dict[str, Any]]:
        if self.settings.use_neon_db:
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                rows = conn.execute(
                    """
                    SELECT * FROM public.neon_predictions
                    WHERE user_id = %s
                    ORDER BY created_at DESC
                    LIMIT 100
                    """,
                    (user.id,),
                ).fetchall()
            return [_serialize_row(r) for r in rows]

        client = get_supabase_user_client(user.access_token)
        res = (
            client.table("predictions")
            .select("*")
            .eq("user_id", user.id)
            .order("created_at", desc=True)
            .limit(100)
            .execute()
        )
        return res.data or []

    def get_prediction(self, user: AuthenticatedUser, prediction_id: str) -> dict[str, Any]:
        valid_id = validate_uuid(prediction_id, "prediction_id")
        if self.settings.use_neon_db:
            pool = get_neon_pool()
            assert pool is not None
            with pool.connection() as conn:
                row = conn.execute(
                    """
                    SELECT * FROM public.neon_predictions
                    WHERE id = %s AND user_id = %s
                    """,
                    (valid_id, user.id),
                ).fetchone()
            if not row:
                raise ResourceNotFoundError(f"Prediction '{valid_id}' not found.")
            return _serialize_row(row)

        client = get_supabase_user_client(user.access_token)
        res = (
            client.table("predictions")
            .select("*")
            .eq("id", valid_id)
            .eq("user_id", user.id)
            .maybe_single()
            .execute()
        )
        if not res.data:
            raise ResourceNotFoundError(f"Prediction '{valid_id}' not found.")
        return res.data
