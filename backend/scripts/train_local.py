"""CLI helper to validate, preprocess, train, and evaluate the LSTM model on a local CSV."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ml.train import train_and_evaluate_lstm
from app.services.preprocessing_service import (
    load_dataset_dataframe,
    preprocess_eeg_dataframe,
    validate_eeg_dataframe,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Train EEG Seizure LSTM model locally.")
    parser.add_argument("--csv", required=True, help="Path to Epileptic Seizure Recognition CSV")
    parser.add_argument("--mode", choices=["binary", "multiclass"], default="binary")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--output-dir", default="./artifacts/local_run")
    args = parser.parse_args()

    df = load_dataset_dataframe(Path(args.csv), "csv")
    summary = validate_eeg_dataframe(df)
    print("Dataset Summary:", json.dumps(summary.model_dump(), indent=2))

    data = preprocess_eeg_dataframe(df, classification_mode=args.mode)
    print(
        f"Split ({data.split_strategy}): train={len(data.X_train)}, "
        f"val={len(data.X_val)}, test={len(data.X_test)}"
    )

    result = train_and_evaluate_lstm(
        data=data,
        artifact_dir=Path(args.output_dir),
        epochs=args.epochs,
        batch_size=args.batch_size,
    )
    print("Evaluation Metrics:", json.dumps(result["evaluation_metrics"], indent=2))


if __name__ == "__main__":
    main()
