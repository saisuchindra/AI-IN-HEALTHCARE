"""Pydantic schemas for EEG seizure classification predictions."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


EXPERIMENTAL_DISCLAIMER = (
    "DISCLAIMER: This is an experimental educational EEG classification system, "
    "not a medical diagnostic or clinical warning device. Model confidence scores "
    "reflect statistical classification on a 178-point EEG window and must not be "
    "interpreted as the probability that a patient will experience a future seizure."
)


class SinglePredictionRequest(BaseModel):
    """Request payload for classifying a single 178-sample EEG window."""

    signal: list[float] = Field(
        ...,
        min_length=178,
        max_length=178,
        description="Exactly 178 numeric EEG signal amplitude values.",
    )
    model_id: str | None = Field(
        default=None,
        description="Optional model UUID. Uses the user's active trained model if omitted.",
    )

    @field_validator("signal")
    @classmethod
    def check_finite_values(cls, values: list[float]) -> list[float]:
        import math

        for idx, val in enumerate(values):
            if not math.isfinite(val):
                raise ValueError(f"Non-finite EEG value at index {idx}.")
        return values


class PredictionResponse(BaseModel):
    """Structured prediction response from the trained LSTM model."""

    success: bool = True
    prediction_id: str | None = None
    prediction: str
    class_label: int
    probability: float
    probabilities: dict[str, float]
    model_id: str
    model_version: str
    classification_mode: str
    prediction_type: str = "classification"
    disclaimer: str = EXPERIMENTAL_DISCLAIMER


class BatchPredictionItem(BaseModel):
    """Single row result in a CSV batch prediction."""

    row_index: int
    prediction: str
    class_label: int
    probability: float
    probabilities: dict[str, float]


class BatchPredictionResponse(BaseModel):
    """Response for CSV file prediction."""

    success: bool = True
    total_samples: int
    model_id: str
    model_version: str
    classification_mode: str
    prediction_type: str = "classification"
    predictions: list[BatchPredictionItem]
    disclaimer: str = EXPERIMENTAL_DISCLAIMER


class PredictionHistoryRecord(BaseModel):
    """Stored prediction history record."""

    id: str
    user_id: str
    model_id: str
    prediction_type: str
    predicted_class: int
    confidence: float
    probabilities: dict[str, Any]
    created_at: datetime | str
