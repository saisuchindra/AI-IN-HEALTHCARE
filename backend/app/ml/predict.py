"""Trained LSTM model loader, in-memory cache, and real inference engine."""

import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import tensorflow as tf

from app.core.exceptions import ModelNotTrainedError, ValidationError
from app.services.preprocessing_service import EXPECTED_SIGNAL_COUNT


@dataclass
class LoadedModelBundle:
    """Cached bundle containing a trained Keras model and its preprocessing state."""

    model: tf.keras.Model
    scaler: Any
    label_encoder: Any
    config: dict[str, Any]
    classification_mode: str
    class_names: dict[int, str]


class ModelCache:
    """Thread-safe cache for loaded LSTM model bundles."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cache: dict[str, LoadedModelBundle] = {}

    def get_or_load(self, cache_key: str, artifact_dir: Path) -> LoadedModelBundle:
        with self._lock:
            if cache_key in self._cache:
                return self._cache[cache_key]

        model_path = artifact_dir / "model.keras"
        scaler_path = artifact_dir / "scaler.joblib"
        encoder_path = artifact_dir / "label_encoder.joblib"
        config_path = artifact_dir / "model_config.json"

        required = [model_path, scaler_path, encoder_path, config_path]
        if any(not p.exists() for p in required):
            raise ModelNotTrainedError(
                "Trained model artifacts are missing. Train a model before requesting predictions."
            )

        model = tf.keras.models.load_model(model_path)
        scaler = joblib.load(scaler_path)
        label_encoder = joblib.load(encoder_path)
        meta = json.loads(config_path.read_text(encoding="utf-8"))

        classification_mode = meta["config"]["classification_mode"]
        raw_class_names = meta.get("class_names", {})
        class_names = {int(k): str(v) for k, v in raw_class_names.items()}

        bundle = LoadedModelBundle(
            model=model,
            scaler=scaler,
            label_encoder=label_encoder,
            config=meta,
            classification_mode=classification_mode,
            class_names=class_names,
        )
        with self._lock:
            self._cache[cache_key] = bundle
        return bundle

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()


model_cache = ModelCache()


def predict_signals(
    signals: np.ndarray,
    bundle: LoadedModelBundle,
) -> list[dict[str, Any]]:
    """
    Run real inference on a 2D array of shape (N, 178) using the trained model
    and its fitted StandardScaler.
    """
    if signals.ndim != 2 or signals.shape[1] != EXPECTED_SIGNAL_COUNT:
        raise ValidationError(
            f"Expected input shape (N, {EXPECTED_SIGNAL_COUNT}), got {signals.shape}."
        )
    if not np.all(np.isfinite(signals)):
        raise ValidationError("Input EEG signals contain NaN or infinite values.")

    scaled = bundle.scaler.transform(signals.astype(np.float32)).astype(np.float32)
    seq_input = scaled.reshape((-1, EXPECTED_SIGNAL_COUNT, 1))
    raw_outputs = bundle.model.predict(seq_input, verbose=0)

    results: list[dict[str, Any]] = []
    if bundle.classification_mode == "binary":
        for row in raw_outputs:
            p_seizure = float(np.clip(row[0], 0.0, 1.0))
            p_non_seizure = float(1.0 - p_seizure)
            pred_idx = 1 if p_seizure >= 0.5 else 0
            confidence = p_seizure if pred_idx == 1 else p_non_seizure
            probs = {
                bundle.class_names.get(0, "Non-seizure EEG"): round(p_non_seizure, 6),
                bundle.class_names.get(1, "Seizure-related EEG"): round(p_seizure, 6),
            }
            orig_label = int(bundle.label_encoder.inverse_transform([pred_idx])[0])
            results.append(
                {
                    "prediction": bundle.class_names.get(pred_idx, f"Class {orig_label}"),
                    "class_label": orig_label,
                    "probability": round(confidence, 6),
                    "probabilities": probs,
                }
            )
    else:
        for row in raw_outputs:
            probs_arr = np.clip(row.astype(float), 0.0, 1.0)
            total = float(probs_arr.sum())
            if total > 0:
                probs_arr = probs_arr / total
            pred_idx = int(np.argmax(probs_arr))
            confidence = float(probs_arr[pred_idx])
            orig_label = int(bundle.label_encoder.inverse_transform([pred_idx])[0])
            probs = {
                bundle.class_names.get(i, f"Class {i}"): round(float(p), 6)
                for i, p in enumerate(probs_arr)
            }
            results.append(
                {
                    "prediction": bundle.class_names.get(pred_idx, f"Class {orig_label}"),
                    "class_label": orig_label,
                    "probability": round(confidence, 6),
                    "probabilities": probs,
                }
            )

    return results
