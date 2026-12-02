"""Pydantic schemas for datasets and preprocessing."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class DatasetColumnMapping(BaseModel):
    """Optional configurable column mapping for non-standard CSV layouts."""

    target_column: str | None = Field(default=None, description="Explicit target label column name")
    id_column: str | None = Field(default=None, description="Optional sample/recording identifier column")
    signal_columns: list[str] | None = Field(
        default=None,
        description="Explicit ordered list of 178 EEG signal column names",
    )


class DatasetSummary(BaseModel):
    """Structured summary produced by CSV/EEG dataset validation."""

    total_samples: int
    feature_count: int
    target_column: str
    id_column: str | None = None
    signal_columns_sample: list[str] = Field(default_factory=list)
    missing_values_count: int
    duplicate_rows_count: int
    invalid_numeric_count: int
    class_distribution: dict[str, int]
    source_groups_detected: int = 0
    scientific_note: str


class DatasetResponse(BaseModel):
    """API representation of an uploaded EEG dataset."""

    id: str
    user_id: str
    dataset_name: str
    file_size: int
    file_format: str
    total_samples: int | None = None
    feature_count: int | None = None
    class_distribution: dict[str, Any] | None = None
    validation_status: str
    validation_summary: dict[str, Any] | None = None
    created_at: datetime | str


class PreprocessingRequest(BaseModel):
    """Configuration for preprocessing an EEG dataset."""

    classification_mode: Literal["binary", "multiclass"] = "binary"
    test_size: float = Field(default=0.2, gt=0.05, lt=0.5)
    val_size: float = Field(default=0.15, gt=0.05, lt=0.4)
    random_seed: int = Field(default=42, ge=0)
    use_group_split: bool = Field(
        default=True,
        description="Use source/subject-aware group splitting when recording IDs are present to prevent data leakage.",
    )
    column_mapping: DatasetColumnMapping | None = None


class PreprocessingResponse(BaseModel):
    """Summary returned after running preprocessing on a dataset."""

    success: bool = True
    dataset_id: str
    classification_mode: str
    num_classes: int
    feature_count: int
    train_samples: int
    val_samples: int
    test_samples: int
    split_strategy: str
    leakage_warning: str | None = None
    class_distribution_train: dict[str, int]
    class_distribution_val: dict[str, int]
    class_distribution_test: dict[str, int]
