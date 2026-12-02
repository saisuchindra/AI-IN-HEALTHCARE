"""Model evaluation on held-out test set and Matplotlib plot generation."""

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import tensorflow as tf
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)


def evaluate_model(
    model: tf.keras.Model,
    X_test: np.ndarray,
    y_test: np.ndarray,
    classification_mode: str,
    class_names: dict[int, str],
    history_dict: dict[str, list[float]],
    output_dir: Path,
) -> dict[str, Any]:
    """
    Evaluate trained model strictly on the held-out test dataset and generate
    Matplotlib evaluation plots (confusion matrix, training curves, and ROC curve).
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    raw_preds = model.predict(X_test, verbose=0)

    roc_auc: float | None = None
    if classification_mode == "binary":
        y_prob_pos = raw_preds.reshape(-1)
        y_pred = (y_prob_pos >= 0.5).astype(int)
        avg_mode = "binary"
        try:
            if len(np.unique(y_test)) == 2:
                roc_auc = float(roc_auc_score(y_test, y_prob_pos))
        except ValueError:
            roc_auc = None
    else:
        y_pred = np.argmax(raw_preds, axis=1)
        avg_mode = "weighted"

    acc = float(accuracy_score(y_test, y_pred))
    prec = float(precision_score(y_test, y_pred, average=avg_mode, zero_division=0))
    rec = float(recall_score(y_test, y_pred, average=avg_mode, zero_division=0))
    f1 = float(f1_score(y_test, y_pred, average=avg_mode, zero_division=0))
    cm = confusion_matrix(y_test, y_pred)

    # Test set class composition & imbalance
    unique_cls, cls_counts = np.unique(y_test, return_counts=True)
    test_composition = {
        class_names.get(int(c), str(c)): int(cnt) for c, cnt in zip(unique_cls, cls_counts)
    }
    max_cnt = int(cls_counts.max()) if len(cls_counts) > 0 else 0
    min_cnt = int(cls_counts.min()) if len(cls_counts) > 0 else 1
    imbalance_ratio = round(max_cnt / max(min_cnt, 1), 3)

    # Plot 1: Confusion Matrix
    cm_path = output_dir / "confusion_matrix.png"
    fig, ax = plt.subplots(figsize=(6, 5))
    im = ax.imshow(cm, interpolation="nearest", cmap=plt.cm.Blues)
    ax.figure.colorbar(im, ax=ax)
    labels = [class_names.get(i, str(i)) for i in range(cm.shape[0])]
    ax.set(
        xticks=np.arange(cm.shape[1]),
        yticks=np.arange(cm.shape[0]),
        xticklabels=labels,
        yticklabels=labels,
        title="Test Set Confusion Matrix",
        ylabel="True Label",
        xlabel="Predicted Label",
    )
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right", rotation_mode="anchor")
    thresh = cm.max() / 2.0 if cm.max() > 0 else 0.5
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(
                j,
                i,
                format(cm[i, j], "d"),
                ha="center",
                va="center",
                color="white" if cm[i, j] > thresh else "black",
            )
    fig.tight_layout()
    fig.savefig(cm_path, dpi=150)
    plt.close(fig)

    # Plot 2: Training & Validation Loss / Accuracy
    hist_path = output_dir / "training_history.png"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4))
    epochs_range = range(1, len(history_dict.get("loss", [])) + 1)
    ax1.plot(epochs_range, history_dict.get("loss", []), label="Train Loss")
    ax1.plot(epochs_range, history_dict.get("val_loss", []), label="Val Loss")
    ax1.set_title("Training vs Validation Loss")
    ax1.set_xlabel("Epoch")
    ax1.set_ylabel("Loss")
    ax1.legend()

    ax2.plot(epochs_range, history_dict.get("accuracy", []), label="Train Accuracy")
    ax2.plot(epochs_range, history_dict.get("val_accuracy", []), label="Val Accuracy")
    ax2.set_title("Training vs Validation Accuracy")
    ax2.set_xlabel("Epoch")
    ax2.set_ylabel("Accuracy")
    ax2.legend()
    fig.tight_layout()
    fig.savefig(hist_path, dpi=150)
    plt.close(fig)

    plot_files = [str(cm_path.name), str(hist_path.name)]

    # Plot 3: ROC Curve for binary classification
    if classification_mode == "binary" and roc_auc is not None:
        roc_path = output_dir / "roc_curve.png"
        fpr, tpr, _ = roc_curve(y_test, raw_preds.reshape(-1))
        fig, ax = plt.subplots(figsize=(6, 5))
        ax.plot(fpr, tpr, label=f"LSTM ROC (AUC = {roc_auc:.4f})")
        ax.plot([0, 1], [0, 1], linestyle="--", color="gray", label="Random")
        ax.set_title("Receiver Operating Characteristic (Test Set)")
        ax.set_xlabel("False Positive Rate")
        ax.set_ylabel("True Positive Rate")
        ax.legend(loc="lower right")
        fig.tight_layout()
        fig.savefig(roc_path, dpi=150)
        plt.close(fig)
        plot_files.append(str(roc_path.name))

    train_losses = history_dict.get("loss", [])
    val_losses = history_dict.get("val_loss", [])

    return {
        "accuracy": round(acc, 6),
        "precision": round(prec, 6),
        "recall": round(rec, 6),
        "f1_score": round(f1, 6),
        "roc_auc": round(roc_auc, 6) if roc_auc is not None else None,
        "confusion_matrix": cm.tolist(),
        "final_training_loss": round(float(train_losses[-1]), 6) if train_losses else None,
        "final_validation_loss": round(float(val_losses[-1]), 6) if val_losses else None,
        "best_validation_loss": round(float(min(val_losses)), 6) if val_losses else None,
        "test_set_samples": int(len(y_test)),
        "test_set_composition": test_composition,
        "class_imbalance_ratio": imbalance_ratio,
        "generated_plots": plot_files,
        "reliability_note": (
            "Accuracy and ROC-AUC on segmented 178-point benchmark windows do not "
            "establish clinical diagnostic reliability or prospective seizure forecasting."
        ),
    }
