"""Tests for EEG dataset validation, preprocessing, LSTM training, saving/loading, and prediction."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.core.exceptions import ModelNotTrainedError, ValidationError
from app.ml.predict import ModelCache, predict_signals
from app.ml.train import train_and_evaluate_lstm
from app.services.preprocessing_service import (
    load_dataset_dataframe,
    preprocess_eeg_dataframe,
    validate_eeg_dataframe,
)
from tests.conftest import build_synthetic_eeg_csv_bytes


def test_real_kaggle_csv_validation_if_present() -> None:
    """Validate the actual Kaggle Epileptic Seizure Recognition.csv if present in workspace."""
    csv_path = Path(__file__).resolve().parents[2] / "archive" / "Epileptic Seizure Recognition.csv"
    if not csv_path.exists():
        pytest.skip("Kaggle CSV not present in archive/")

    df = load_dataset_dataframe(csv_path, "csv")
    summary = validate_eeg_dataframe(df)
    assert summary.total_samples >= 11000
    assert summary.feature_count == 178
    assert summary.target_column == "y"
    assert summary.invalid_numeric_count == 0
    assert summary.source_groups_detected == 500


def test_dataset_validation_rejects_invalid_columns_and_non_numeric(tmp_path: Path) -> None:
    bad_df = pd.DataFrame({"X1": [1, 2], "X2": [3, 4], "y": [1, 2]})
    with pytest.raises(ValidationError, match="178 EEG signal columns"):
        validate_eeg_dataframe(bad_df)

    csv_bytes = build_synthetic_eeg_csv_bytes(n_samples=30)
    p = tmp_path / "bad_num.csv"
    p.write_bytes(csv_bytes)
    df = pd.read_csv(p)
    df["X10"] = df["X10"].astype(object)
    df.loc[0, "X10"] = "not_a_number"
    with pytest.raises(ValidationError, match="non-numeric"):
        validate_eeg_dataframe(df)


def test_preprocessing_binary_and_multiclass_modes(tmp_path: Path) -> None:
    p = tmp_path / "eeg.csv"
    p.write_bytes(build_synthetic_eeg_csv_bytes(n_samples=100))
    df = load_dataset_dataframe(p, "csv")

    bin_data = preprocess_eeg_dataframe(df, classification_mode="binary", random_seed=42)
    assert bin_data.num_classes == 2
    assert bin_data.X_train.shape[1:] == (178, 1)
    assert set(np.unique(bin_data.y_train)).issubset({0, 1})
    assert bin_data.split_strategy == "source_group_aware_split"

    multi_data = preprocess_eeg_dataframe(df, classification_mode="multiclass", random_seed=42)
    assert multi_data.num_classes == 5
    assert multi_data.X_train.shape[1:] == (178, 1)
    assert len(np.unique(multi_data.y_train)) == 5


def test_lstm_training_saving_loading_and_prediction_binary(tmp_path: Path) -> None:
    p = tmp_path / "eeg.csv"
    p.write_bytes(build_synthetic_eeg_csv_bytes(n_samples=100))
    df = load_dataset_dataframe(p, "csv")
    data = preprocess_eeg_dataframe(df, classification_mode="binary", random_seed=42)

    artifact_dir = tmp_path / "model_bin"
    result = train_and_evaluate_lstm(
        data=data,
        artifact_dir=artifact_dir,
        epochs=2,
        batch_size=16,
        lstm_units_1=16,
        lstm_units_2=8,
        dense_units=8,
        random_seed=42,
    )

    # Verify saved artifacts & Matplotlib plots
    for fname in (
        "model.keras",
        "scaler.joblib",
        "label_encoder.joblib",
        "model_config.json",
        "training_history.json",
        "evaluation_metrics.json",
        "confusion_matrix.png",
        "training_history.png",
    ):
        assert (artifact_dir / fname).exists(), f"Missing artifact {fname}"

    metrics = result["evaluation_metrics"]
    assert 0.0 <= metrics["accuracy"] <= 1.0
    assert "confusion_matrix" in metrics

    # Load from disk via ModelCache and run real inference
    cache = ModelCache()
    bundle = cache.get_or_load("bin-test", artifact_dir)
    sample = np.zeros((2, 178), dtype=np.float32)
    preds = predict_signals(sample, bundle)
    assert len(preds) == 2
    assert 0.0 <= preds[0]["probability"] <= 1.0
    assert preds[0]["class_label"] in (0, 1)


def test_lstm_training_multiclass(tmp_path: Path) -> None:
    p = tmp_path / "eeg.csv"
    p.write_bytes(build_synthetic_eeg_csv_bytes(n_samples=100))
    df = load_dataset_dataframe(p, "csv")
    data = preprocess_eeg_dataframe(df, classification_mode="multiclass", random_seed=42)

    artifact_dir = tmp_path / "model_multi"
    result = train_and_evaluate_lstm(
        data=data,
        artifact_dir=artifact_dir,
        epochs=2,
        batch_size=16,
        lstm_units_1=16,
        lstm_units_2=8,
        dense_units=8,
        random_seed=42,
    )
    assert result["evaluation_metrics"]["test_set_samples"] == len(data.y_test)

    cache = ModelCache()
    bundle = cache.get_or_load("multi-test", artifact_dir)
    preds = predict_signals(np.ones((1, 178), dtype=np.float32), bundle)
    assert len(preds) == 1
    assert len(preds[0]["probabilities"]) == 5


def test_missing_model_raises_409_error(tmp_path: Path) -> None:
    cache = ModelCache()
    with pytest.raises(ModelNotTrainedError):
        cache.get_or_load("missing", tmp_path / "nonexistent")
