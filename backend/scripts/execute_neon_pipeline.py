"""Phases 2-8: Register Kaggle EEG dataset, train & evaluate LSTM, store model & real predictions in Neon."""

import json
import shutil
import sys
import time
import uuid
from pathlib import Path

import numpy as np
from psycopg.types.json import Jsonb

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.core.neon_db import close_neon_pool, get_neon_pool, run_neon_migrations
from app.ml.predict import ModelCache, predict_signals
from app.ml.train import train_and_evaluate_lstm
from app.services.preprocessing_service import (
    load_dataset_dataframe,
    preprocess_eeg_dataframe,
    validate_eeg_dataframe,
)


def main() -> None:
    settings = get_settings()
    user_id = "system-researcher"

    # Apply safe additive migrations via direct unpooled connection
    applied = run_neon_migrations()
    print("Applied Neon migrations:", applied)

    # Locate & validate dataset
    repo_root = Path(__file__).resolve().parents[2]
    src_csv = repo_root / "archive" / "Epileptic Seizure Recognition.csv"
    if not src_csv.exists():
        raise FileNotFoundError(f"Dataset not found at {src_csv}")

    df = load_dataset_dataframe(src_csv, "csv")
    summary = validate_eeg_dataframe(df)
    file_size = src_csv.stat().st_size

    # Copy dataset to configured artifact storage
    datasets_dir = settings.artifacts_path / "datasets"
    datasets_dir.mkdir(parents=True, exist_ok=True)
    stored_csv = datasets_dir / "epileptic_seizure_recognition.csv"
    shutil.copy2(src_csv, stored_csv)

    pool = get_neon_pool()
    if pool is None:
        raise RuntimeError("Neon pool unavailable.")

    # Phase 2: Register dataset in neon_eeg_datasets
    with pool.connection() as conn:
        existing_ds = conn.execute(
            """
            SELECT id FROM public.neon_eeg_datasets
            WHERE dataset_name = %s AND user_id = %s
            LIMIT 1
            """,
            ("Epileptic Seizure Recognition", user_id),
        ).fetchone()

        if existing_ds:
            dataset_id = str(existing_ds["id"])
            print(f"Dataset already registered with id={dataset_id}")
        else:
            row = conn.execute(
                """
                INSERT INTO public.neon_eeg_datasets (
                    user_id, dataset_name, storage_path, file_size, file_format,
                    total_samples, feature_count, class_distribution,
                    validation_status, validation_summary
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    user_id,
                    "Epileptic Seizure Recognition",
                    str(stored_csv),
                    file_size,
                    "csv",
                    summary.total_samples,
                    summary.feature_count,
                    Jsonb(summary.class_distribution),
                    "valid",
                    Jsonb(summary.model_dump()),
                ),
            ).fetchone()
            conn.commit()
            dataset_id = str(row["id"])
            print(f"Registered dataset in neon_eeg_datasets: id={dataset_id}")

    # Phase 3: Preprocess (Binary mode, source-group-aware split)
    preprocessed = preprocess_eeg_dataframe(
        df=df,
        classification_mode="binary",
        test_size=0.2,
        val_size=0.15,
        random_seed=42,
        use_group_split=True,
    )
    print(
        f"Preprocessed ({preprocessed.split_strategy}): "
        f"train={len(preprocessed.X_train)}, val={len(preprocessed.X_val)}, "
        f"test={len(preprocessed.X_test)}"
    )

    # Phase 4 & 5: Train & evaluate real LSTM
    model_id = str(uuid.uuid4())
    artifact_dir = settings.artifacts_path / "models" / model_id
    t0 = time.perf_counter()
    train_result = train_and_evaluate_lstm(
        data=preprocessed,
        artifact_dir=artifact_dir,
        epochs=30,
        batch_size=32,
        lstm_units_1=64,
        lstm_units_2=32,
        dropout_rate=0.3,
        dense_units=32,
        learning_rate=0.001,
        random_seed=42,
        use_class_weights=True,
    )
    duration_sec = round(time.perf_counter() - t0, 2)
    metrics = train_result["evaluation_metrics"]
    metrics["training_duration_seconds"] = duration_sec
    print(f"LSTM training completed in {duration_sec}s. Metrics:", json.dumps(metrics, indent=2))

    # Verify model reloads cleanly from disk
    cache = ModelCache()
    bundle = cache.get_or_load(model_id, artifact_dir)
    assert (artifact_dir / "model.keras").exists()
    assert (artifact_dir / "scaler.joblib").exists()

    # Phase 6: Store model metadata in neon_ml_models
    with pool.connection() as conn:
        existing_cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM public.neon_ml_models WHERE user_id = %s",
            (user_id,),
        ).fetchone()["cnt"]
        model_version = f"1.0.{existing_cnt + 1}"

        conn.execute(
            "UPDATE public.neon_ml_models SET is_active = false WHERE user_id = %s",
            (user_id,),
        )
        conn.execute(
            """
            INSERT INTO public.neon_ml_models (
                id, user_id, dataset_id, model_name, model_version, storage_path,
                model_type, classification_mode, evaluation_metrics, model_architecture,
                training_samples, validation_samples, test_samples, is_active
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                model_id,
                user_id,
                dataset_id,
                "eeg-seizure-lstm-binary",
                model_version,
                str(artifact_dir),
                "lstm",
                "binary",
                Jsonb(metrics),
                Jsonb(train_result["config"]["config"]),
                int(len(preprocessed.X_train)),
                int(len(preprocessed.X_val)),
                int(len(preprocessed.X_test)),
                True,
            ),
        )
        conn.commit()
    print(f"Stored model in neon_ml_models: id={model_id}, version={model_version}")

    # Phase 7: Run 20 real sample predictions from held-out test set (10 seizure, 10 non-seizure)
    # Note: preprocessed.X_test is already scaled; recover raw signal via inverse_transform
    # so predict_signals exercises the full saved StandardScaler + LSTM pipeline!
    X_test_flat = preprocessed.X_test.reshape((-1, 178))
    X_test_raw = preprocessed.scaler.inverse_transform(X_test_flat)

    pos_idx = np.where(preprocessed.y_test == 1)[0][:10]
    neg_idx = np.where(preprocessed.y_test == 0)[0][:10]
    chosen_idx = np.concatenate([pos_idx, neg_idx])

    raw_batch = X_test_raw[chosen_idx]
    actual_labels = preprocessed.y_test[chosen_idx]
    pred_outputs = predict_signals(raw_batch, bundle)

    with pool.connection() as conn:
        for out, actual in zip(pred_outputs, actual_labels):
            conn.execute(
                """
                INSERT INTO public.neon_predictions (
                    user_id, dataset_id, model_id, prediction_type,
                    predicted_class, actual_class, confidence, probabilities
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    user_id,
                    dataset_id,
                    model_id,
                    "classification",
                    int(out["class_label"]),
                    int(actual),
                    float(out["probability"]),
                    Jsonb(out["probabilities"]),
                ),
            )
        conn.commit()
    print(f"Inserted {len(pred_outputs)} real test predictions into neon_predictions.")

    # Phase 8: SQL Verification
    with pool.connection() as conn:
        ds_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM public.neon_eeg_datasets").fetchone()["cnt"]
        mdl_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM public.neon_ml_models").fetchone()["cnt"]
        pred_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM public.neon_predictions").fetchone()["cnt"]
        pred_dist = conn.execute(
            """
            SELECT predicted_class, actual_class, COUNT(*) AS cnt
            FROM public.neon_predictions
            WHERE model_id = %s
            GROUP BY predicted_class, actual_class
            ORDER BY actual_class, predicted_class
            """,
            (model_id,),
        ).fetchall()
        print("\n=== NEON DATABASE VERIFICATION ===")
        print(f"neon_eeg_datasets count: {ds_cnt}")
        print(f"neon_ml_models count:    {mdl_cnt}")
        print(f"neon_predictions count:  {pred_cnt}")
        print("Prediction vs Actual breakdown:", [dict(r) for r in pred_dist])

    close_neon_pool()


if __name__ == "__main__":
    main()
