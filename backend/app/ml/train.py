"""End-to-end LSTM training orchestrator saving model, scaler, encoder, and evaluation artifacts."""

import json
from pathlib import Path
from typing import Any, Callable

import joblib
import numpy as np
import tensorflow as tf
from sklearn.utils.class_weight import compute_class_weight

from app.ml.evaluate import evaluate_model
from app.ml.lstm_model import LSTMConfig, build_lstm_model
from app.services.preprocessing_service import PreprocessedData, distribution_dict


class _ProgressCallback(tf.keras.callbacks.Callback):
    """Report epoch-level training progress to an optional callback."""

    def __init__(
        self,
        total_epochs: int,
        on_epoch: Callable[[int, int, dict[str, float]], None] | None = None,
    ) -> None:
        super().__init__()
        self.total_epochs = total_epochs
        self.on_epoch = on_epoch

    def on_epoch_end(self, epoch: int, logs: dict[str, Any] | None = None) -> None:
        if self.on_epoch is not None:
            safe_logs = {k: float(v) for k, v in (logs or {}).items()}
            self.on_epoch(epoch + 1, self.total_epochs, safe_logs)


def train_and_evaluate_lstm(
    data: PreprocessedData,
    artifact_dir: Path,
    epochs: int = 30,
    batch_size: int = 32,
    lstm_units_1: int = 64,
    lstm_units_2: int = 32,
    dropout_rate: float = 0.3,
    dense_units: int = 32,
    learning_rate: float = 0.001,
    random_seed: int = 42,
    use_class_weights: bool = True,
    on_epoch: Callable[[int, int, dict[str, float]], None] | None = None,
) -> dict[str, Any]:
    """
    Train the LSTM model on preprocessed EEG sequences, evaluate strictly on the
    held-out test set, and persist all required artifacts to `artifact_dir`.
    """
    tf.keras.utils.set_random_seed(random_seed)
    artifact_dir.mkdir(parents=True, exist_ok=True)

    config = LSTMConfig(
        sequence_length=data.X_train.shape[1],
        n_features=data.X_train.shape[2],
        num_classes=data.num_classes,
        classification_mode=data.classification_mode,
        lstm_units_1=lstm_units_1,
        lstm_units_2=lstm_units_2,
        dropout_rate=dropout_rate,
        dense_units=dense_units,
        learning_rate=learning_rate,
    )

    model = build_lstm_model(config)

    class_weight_map: dict[int, float] | None = None
    if use_class_weights:
        classes = np.unique(data.y_train)
        weights = compute_class_weight(class_weight="balanced", classes=classes, y=data.y_train)
        class_weight_map = {int(c): float(w) for c, w in zip(classes, weights)}

    checkpoint_path = artifact_dir / "best_checkpoint.keras"
    callbacks: list[tf.keras.callbacks.Callback] = [
        tf.keras.callbacks.EarlyStopping(
            monitor="val_loss",
            patience=5,
            restore_best_weights=True,
        ),
        tf.keras.callbacks.ModelCheckpoint(
            filepath=str(checkpoint_path),
            monitor="val_loss",
            save_best_only=True,
        ),
        tf.keras.callbacks.ReduceLROnPlateau(
            monitor="val_loss",
            factor=0.5,
            patience=3,
            min_lr=1e-6,
        ),
        _ProgressCallback(total_epochs=epochs, on_epoch=on_epoch),
    ]

    history = model.fit(
        data.X_train,
        data.y_train,
        validation_data=(data.X_val, data.y_val),
        epochs=epochs,
        batch_size=batch_size,
        class_weight=class_weight_map,
        callbacks=callbacks,
        verbose=0,
    )

    history_dict = {
        k: [float(val) for val in vals] for k, vals in history.history.items()
    }

    # Save final trained model, scaler, label encoder, config, and training history
    model_path = artifact_dir / "model.keras"
    model.save(model_path)

    scaler_path = artifact_dir / "scaler.joblib"
    joblib.dump(data.scaler, scaler_path)

    encoder_path = artifact_dir / "label_encoder.joblib"
    joblib.dump(data.label_encoder, encoder_path)

    metadata = {
        "config": config.to_dict(),
        "signal_columns": data.signal_columns,
        "target_column": data.target_column,
        "split_strategy": data.split_strategy,
        "leakage_warning": data.leakage_warning,
        "class_names": {str(k): v for k, v in data.class_names.items()},
        "train_distribution": distribution_dict(data.y_train, data.class_names),
        "val_distribution": distribution_dict(data.y_val, data.class_names),
        "test_distribution": distribution_dict(data.y_test, data.class_names),
    }
    (artifact_dir / "model_config.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    (artifact_dir / "training_history.json").write_text(
        json.dumps(history_dict, indent=2), encoding="utf-8"
    )

    # Evaluate on held-out test set
    metrics = evaluate_model(
        model=model,
        X_test=data.X_test,
        y_test=data.y_test,
        classification_mode=data.classification_mode,
        class_names=data.class_names,
        history_dict=history_dict,
        output_dir=artifact_dir,
    )
    metrics["split_strategy"] = data.split_strategy
    if data.leakage_warning:
        metrics["leakage_warning"] = data.leakage_warning

    (artifact_dir / "evaluation_metrics.json").write_text(
        json.dumps(metrics, indent=2), encoding="utf-8"
    )

    return {
        "artifact_dir": str(artifact_dir),
        "model_path": str(model_path),
        "evaluation_metrics": metrics,
        "history": history_dict,
        "config": metadata,
    }
