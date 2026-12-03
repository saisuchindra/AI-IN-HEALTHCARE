"""Independent EEG dataset validation and preprocessing engine."""

import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit, StratifiedGroupKFold, train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler

from app.core.exceptions import ValidationError
from app.schemas.dataset import DatasetColumnMapping, DatasetSummary
from app.utils.logging import get_logger

logger = get_logger(__name__)

EXPECTED_SIGNAL_COUNT = 178
COMMON_TARGET_COLUMNS = ("y", "target", "label", "class", "seizure", "status")
COMMON_ID_COLUMNS = ("unnamed", "unnamed: 0", "id", "sample_id", "record_id", "index")

SCIENTIFIC_DATASET_NOTE = (
    "The UCI/Kaggle Epileptic Seizure Recognition dataset is a seizure-classification "
    "benchmark derived from 1-second (178-sample) EEG segments. It does not contain "
    "continuous preictal recordings or forecasting horizons; outputs represent EEG "
    "window classification/detection rather than genuine preictal seizure forecasting."
)


@dataclass
class PreprocessedData:
    """Container for split, scaled, and sequence-reshaped EEG arrays."""

    X_train: np.ndarray
    X_val: np.ndarray
    X_test: np.ndarray
    y_train: np.ndarray
    y_val: np.ndarray
    y_test: np.ndarray
    scaler: StandardScaler
    label_encoder: LabelEncoder
    classification_mode: Literal["binary", "multiclass"]
    num_classes: int
    signal_columns: list[str]
    target_column: str
    split_strategy: str
    leakage_warning: str | None
    class_names: dict[int, str]


def set_global_seed(seed: int) -> None:
    """Set reproducible seeds for Python and NumPy."""
    random.seed(seed)
    np.random.seed(seed)


def _extract_source_group(sample_id: Any) -> str | None:
    """
    Extract recording/subject identifier from UCI/Bonn IDs like 'X21.V1.791' -> '791'
    or 'X8.V14' -> 'V14'. Returns None if no structured group identifier is detected.
    """
    if pd.isna(sample_id):
        return None
    text = str(sample_id).strip()
    match = re.match(r"^X\d+\.(?:V\d+\.)?([A-Za-z0-9_-]+)$", text, flags=re.IGNORECASE)
    if match:
        return match.group(1)
    return None


def inspect_and_resolve_columns(
    df: pd.DataFrame,
    mapping: DatasetColumnMapping | None = None,
) -> tuple[str, str | None, list[str]]:
    """
    Inspect the actual uploaded DataFrame columns and resolve:
    (target_column, id_column, signal_columns[178]).
    Never assumes column names without inspecting the DataFrame.
    """
    if df.empty:
        raise ValidationError("Dataset contains zero rows.")

    cols = list(df.columns)
    lower_to_actual = {str(c).strip().lower(): str(c) for c in cols}

    # 1. Resolve target column
    target_col: str | None = None
    if mapping and mapping.target_column:
        if mapping.target_column not in cols:
            raise ValidationError(
                f"Configured target column '{mapping.target_column}' not found in CSV."
            )
        target_col = mapping.target_column
    else:
        for candidate in COMMON_TARGET_COLUMNS:
            if candidate in lower_to_actual:
                target_col = lower_to_actual[candidate]
                break
        if target_col is None:
            # Fallback: inspect last column if it contains small discrete integer labels
            last_col = str(cols[-1])
            unique_vals = df[last_col].dropna().unique()
            if 2 <= len(unique_vals) <= 10:
                target_col = last_col

    if target_col is None:
        raise ValidationError(
            "Could not detect a target label column. Provide column_mapping.target_column "
            "(expected a column such as 'y', 'target', or 'label')."
        )

    # 2. Resolve optional ID/index column
    id_col: str | None = None
    if mapping and mapping.id_column:
        if mapping.id_column not in cols:
            raise ValidationError(f"Configured ID column '{mapping.id_column}' not found in CSV.")
        id_col = mapping.id_column
    else:
        for candidate in COMMON_ID_COLUMNS:
            if candidate in lower_to_actual and lower_to_actual[candidate] != target_col:
                id_col = lower_to_actual[candidate]
                break
        if id_col is None and len(cols) > EXPECTED_SIGNAL_COUNT + 1:
            first_col = str(cols[0])
            if first_col != target_col and df[first_col].dtype == object:
                id_col = first_col

    # 3. Resolve 178 EEG signal columns
    if mapping and mapping.signal_columns:
        missing_sigs = [c for c in mapping.signal_columns if c not in cols]
        if missing_sigs:
            raise ValidationError(f"Missing configured signal columns: {missing_sigs[:5]}")
        signal_cols = list(mapping.signal_columns)
    else:
        excluded = {target_col}
        if id_col:
            excluded.add(id_col)
        signal_cols = [str(c) for c in cols if str(c) not in excluded]

    if len(signal_cols) != EXPECTED_SIGNAL_COUNT:
        raise ValidationError(
            f"Expected {EXPECTED_SIGNAL_COUNT} EEG signal columns, but found {len(signal_cols)}. "
            "Ensure the CSV has 178 EEG feature columns plus a target column."
        )

    return target_col, id_col, signal_cols


def load_dataset_dataframe(file_path: Path, file_format: str) -> pd.DataFrame:
    """Load CSV or EDF EEG file into a tabular DataFrame with 178-sample windows."""
    fmt = file_format.lower().lstrip(".")
    if fmt == "csv":
        try:
            return pd.read_csv(file_path)
        except Exception as exc:
            raise ValidationError(f"Failed to parse CSV file: {exc}") from exc
    elif fmt == "edf":
        try:
            import mne

            raw = mne.io.read_raw_edf(str(file_path), preload=True, verbose="ERROR")
            data = raw.get_data()
            if data.shape[0] == 0 or data.shape[1] < EXPECTED_SIGNAL_COUNT:
                raise ValidationError("EDF file has insufficient samples for 178-point windows.")
            channel_signal = data[0]
            n_windows = len(channel_signal) // EXPECTED_SIGNAL_COUNT
            windows = channel_signal[: n_windows * EXPECTED_SIGNAL_COUNT].reshape(
                n_windows, EXPECTED_SIGNAL_COUNT
            )
            df = pd.DataFrame(windows, columns=[f"X{i + 1}" for i in range(EXPECTED_SIGNAL_COUNT)])
            return df
        except ValidationError:
            raise
        except Exception as exc:
            raise ValidationError(f"Failed to parse EDF file: {exc}") from exc
    else:
        raise ValidationError(f"Unsupported dataset format: {file_format}")


def validate_eeg_dataframe(
    df: pd.DataFrame,
    mapping: DatasetColumnMapping | None = None,
) -> DatasetSummary:
    """
    Validate an EEG DataFrame:
    - Detect target & 178 signal columns
    - Count missing values, duplicates, and non-numeric signal entries
    - Compute class distribution and source group count
    """
    target_col, id_col, signal_cols = inspect_and_resolve_columns(df, mapping)

    # Check numeric validity on signal columns
    numeric_signals = df[signal_cols].apply(pd.to_numeric, errors="coerce")
    original_nulls = int(df[signal_cols].isna().sum().sum())
    coerced_nulls = int(numeric_signals.isna().sum().sum())
    invalid_numeric_count = max(0, coerced_nulls - original_nulls)
    missing_values_count = original_nulls + int(df[target_col].isna().sum())

    if invalid_numeric_count > 0:
        raise ValidationError(
            f"Dataset contains {invalid_numeric_count} invalid non-numeric values in EEG signal columns."
        )

    # Check duplicate rows across signal + target
    duplicate_rows_count = int(df.duplicated(subset=signal_cols + [target_col]).sum())

    # Validate target labels
    valid_targets = df[target_col].dropna()
    if valid_targets.nunique() < 2:
        raise ValidationError("Target column must contain at least 2 distinct classes.")

    class_counts = {
        str(k): int(v) for k, v in valid_targets.value_counts().sort_index().items()
    }

    source_groups_detected = 0
    if id_col:
        groups = df[id_col].map(_extract_source_group).dropna()
        source_groups_detected = int(groups.nunique())

    return DatasetSummary(
        total_samples=int(len(df)),
        feature_count=len(signal_cols),
        target_column=target_col,
        id_column=id_col,
        signal_columns_sample=signal_cols[:5],
        missing_values_count=missing_values_count,
        duplicate_rows_count=duplicate_rows_count,
        invalid_numeric_count=invalid_numeric_count,
        class_distribution=class_counts,
        source_groups_detected=source_groups_detected,
        scientific_note=SCIENTIFIC_DATASET_NOTE,
    )


def preprocess_eeg_dataframe(
    df: pd.DataFrame,
    classification_mode: Literal["binary", "multiclass"] = "binary",
    test_size: float = 0.2,
    val_size: float = 0.15,
    random_seed: int = 42,
    use_group_split: bool = True,
    mapping: DatasetColumnMapping | None = None,
) -> PreprocessedData:
    """
    Run full leakage-free preprocessing:
    1. Resolve & remove irrelevant index columns
    2. Handle missing values & drop exact duplicates
    3. Convert features to float32
    4. Encode labels (Mode A: Binary 1 vs {2,3,4,5}; Mode B: Multiclass 5-class)
    5. Split train/val/test (group-aware when source IDs exist, stratified otherwise)
    6. Fit StandardScaler strictly on train set and reshape to (N, 178, 1)
    """
    set_global_seed(random_seed)
    target_col, id_col, signal_cols = inspect_and_resolve_columns(df, mapping)

    work_df = df.copy()

    # Extract source groups before dropping id_col
    groups_series: pd.Series | None = None
    if id_col and use_group_split:
        extracted = work_df[id_col].map(_extract_source_group)
        if extracted.notna().all() and extracted.nunique() >= 10:
            groups_series = extracted

    # Coerce signal columns to numeric and drop rows with missing signal/target
    for col in signal_cols:
        work_df[col] = pd.to_numeric(work_df[col], errors="coerce")

    valid_mask = work_df[signal_cols + [target_col]].notna().all(axis=1)
    work_df = work_df.loc[valid_mask].copy()
    if groups_series is not None:
        groups_series = groups_series.loc[valid_mask]

    # Remove exact duplicate signal+target rows
    dedup_mask = ~work_df.duplicated(subset=signal_cols + [target_col], keep="first")
    work_df = work_df.loc[dedup_mask].reset_index(drop=True)
    if groups_series is not None:
        groups_series = groups_series.loc[dedup_mask].reset_index(drop=True)

    if len(work_df) < 20:
        raise ValidationError("Insufficient valid samples after cleaning (minimum 20 required).")

    X = work_df[signal_cols].to_numpy(dtype=np.float32)
    raw_y = pd.to_numeric(work_df[target_col], errors="coerce")
    if raw_y.isna().any():
        raw_y = work_df[target_col].astype(str)
    else:
        raw_y = raw_y.astype(int)

    label_encoder = LabelEncoder()
    if classification_mode == "binary":
        # Mode A: Label 1 = Seizure (1), Labels 2,3,4,5 = Non-seizure (0)
        y_binary = np.where(raw_y == 1, 1, 0)
        y_encoded = label_encoder.fit_transform(y_binary)
        num_classes = 2
        class_names = {0: "Non-seizure EEG", 1: "Seizure-related EEG"}
    else:
        # Mode B: Preserve all original classes
        y_encoded = label_encoder.fit_transform(raw_y)
        num_classes = len(label_encoder.classes_)
        if num_classes < 2:
            raise ValidationError("Multiclass mode requires at least 2 distinct classes.")
        class_names = {
            idx: f"Class {orig}" for idx, orig in enumerate(label_encoder.classes_)
        }

    # Train / Val / Test split
    leakage_warning: str | None = None
    if groups_series is not None:
        split_strategy = "source_group_aware_split"
        gss_test = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=random_seed)
        train_val_idx, test_idx = next(gss_test.split(X, y_encoded, groups=groups_series))

        rel_val_size = val_size / (1.0 - test_size)
        gss_val = GroupShuffleSplit(n_splits=1, test_size=rel_val_size, random_state=random_seed)
        tr_sub_idx, val_sub_idx = next(
            gss_val.split(
                X[train_val_idx],
                y_encoded[train_val_idx],
                groups=groups_series.iloc[train_val_idx],
            )
        )
        train_idx = train_val_idx[tr_sub_idx]
        val_idx = train_val_idx[val_sub_idx]
    else:
        split_strategy = "stratified_random_split"
        leakage_warning = (
            "Subject/recording identifiers were not available or insufficient for group splitting; "
            "random stratified splitting was used. Windows from the same subject may appear across splits."
        )
        indices = np.arange(len(X))
        train_val_idx, test_idx = train_test_split(
            indices,
            test_size=test_size,
            random_state=random_seed,
            stratify=y_encoded,
        )
        rel_val_size = val_size / (1.0 - test_size)
        train_idx, val_idx = train_test_split(
            train_val_idx,
            test_size=rel_val_size,
            random_state=random_seed,
            stratify=y_encoded[train_val_idx],
        )

    X_train_raw, y_train = X[train_idx], y_encoded[train_idx]
    X_val_raw, y_val = X[val_idx], y_encoded[val_idx]
    X_test_raw, y_test = X[test_idx], y_encoded[test_idx]

    # Fit scaler strictly on training data to avoid leakage
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train_raw).astype(np.float32)
    X_val_scaled = scaler.transform(X_val_raw).astype(np.float32)
    X_test_scaled = scaler.transform(X_test_raw).astype(np.float32)

    # Reshape to (samples, timesteps=178, features=1) for LSTM
    X_train_seq = X_train_scaled.reshape((-1, EXPECTED_SIGNAL_COUNT, 1))
    X_val_seq = X_val_scaled.reshape((-1, EXPECTED_SIGNAL_COUNT, 1))
    X_test_seq = X_test_scaled.reshape((-1, EXPECTED_SIGNAL_COUNT, 1))

    return PreprocessedData(
        X_train=X_train_seq,
        X_val=X_val_seq,
        X_test=X_test_seq,
        y_train=y_train,
        y_val=y_val,
        y_test=y_test,
        scaler=scaler,
        label_encoder=label_encoder,
        classification_mode=classification_mode,
        num_classes=num_classes,
        signal_columns=signal_cols,
        target_column=target_col,
        split_strategy=split_strategy,
        leakage_warning=leakage_warning,
        class_names=class_names,
    )


def distribution_dict(y: np.ndarray, class_names: dict[int, str] | None = None) -> dict[str, int]:
    """Compute class distribution dictionary for reporting."""
    unique, counts = np.unique(y, return_counts=True)
    result: dict[str, int] = {}
    for cls_id, count in zip(unique, counts):
        label = class_names.get(int(cls_id), str(cls_id)) if class_names else str(cls_id)
        result[label] = int(count)
    return result
