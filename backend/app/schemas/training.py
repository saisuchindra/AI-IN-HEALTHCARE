"""Pydantic schemas for training jobs and ML models."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.dataset import DatasetColumnMapping


class TrainingStartRequest(BaseModel):
    """Request payload to enqueue an asynchronous LSTM training job."""

    dataset_id: str
    model_name: str = Field(default="eeg-lstm-classifier", min_length=2, max_length=120)
    classification_mode: Literal["binary", "multiclass"] = "binary"
    epochs: int = Field(default=30, ge=1, le=200)
    batch_size: int = Field(default=32, ge=4, le=256)
    lstm_units_1: int = Field(default=64, ge=8, le=512)
    lstm_units_2: int = Field(default=32, ge=8, le=512)
    dropout_rate: float = Field(default=0.3, ge=0.0, le=0.7)
    dense_units: int = Field(default=32, ge=8, le=256)
    learning_rate: float = Field(default=0.001, gt=1e-6, le=0.1)
    test_size: float = Field(default=0.2, gt=0.05, lt=0.5)
    val_size: float = Field(default=0.15, gt=0.05, lt=0.4)
    random_seed: int = Field(default=42, ge=0)
    use_class_weights: bool = True
    use_group_split: bool = True
    column_mapping: DatasetColumnMapping | None = None


class TrainingJobResponse(BaseModel):
    """API representation of a background training job."""

    id: str
    user_id: str
    dataset_id: str
    status: str
    model_type: str
    classification_mode: str
    epochs: int
    batch_size: int
    progress: float = 0.0
    logs: list[str] = Field(default_factory=list)
    started_at: datetime | str | None = None
    completed_at: datetime | str | None = None
    error_message: str | None = None
    created_at: datetime | str


class ModelResponse(BaseModel):
    """API representation of a trained ML model."""

    id: str
    user_id: str
    training_job_id: str | None = None
    model_name: str
    model_version: str
    model_type: str
    classification_mode: str
    evaluation_metrics: dict[str, Any] | None = None
    is_active: bool
    created_at: datetime | str


class ModelMetricsResponse(BaseModel):
    """Detailed evaluation metrics and reliability context for a trained model."""

    model_id: str
    model_name: str
    model_version: str
    classification_mode: str
    evaluation_metrics: dict[str, Any]
    clinical_disclaimer: str
