"""Phase 1: Pre-execution audit of Kaggle EEG CSV and Neon PostgreSQL schemas."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.neon_db import close_neon_pool, get_neon_pool
from app.services.preprocessing_service import load_dataset_dataframe, validate_eeg_dataframe


def main() -> None:
    csv_path = Path(__file__).resolve().parents[2] / "archive" / "Epileptic Seizure Recognition.csv"
    print(f"CSV path: {csv_path}")
    print(f"CSV exists: {csv_path.exists()}, size_bytes: {csv_path.stat().st_size}")

    df = load_dataset_dataframe(csv_path, "csv")
    print(f"Shape: {df.shape}")
    print(f"First 5 columns: {list(df.columns[:5])}, Last 5 columns: {list(df.columns[-5:])}")

    summary = validate_eeg_dataframe(df)
    print("Validation Summary:")
    print(summary.model_dump_json(indent=2))

    pool = get_neon_pool()
    if pool is None:
        raise RuntimeError("Neon DATABASE_URL is not configured.")

    with pool.connection() as conn:
        for tbl in ("neon_eeg_datasets", "neon_ml_models", "neon_predictions"):
            cols = conn.execute(
                """
                SELECT column_name, data_type, is_nullable, column_default
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = %s
                ORDER BY ordinal_position
                """,
                (tbl,),
            ).fetchall()
            cnt = conn.execute(f"SELECT COUNT(*) AS cnt FROM public.{tbl}").fetchone()["cnt"]
            print(f"\n--- {tbl} (rows={cnt}) ---")
            for c in cols:
                print(
                    f"  {c['column_name']}: {c['data_type']} "
                    f"nullable={c['is_nullable']} default={c['column_default']}"
                )
            fks = conn.execute(
                """
                SELECT tc.constraint_name, kcu.column_name,
                       ccu.table_name AS foreign_table, ccu.column_name AS foreign_column
                FROM information_schema.table_constraints tc
                JOIN information_schema.key_column_usage kcu
                  ON tc.constraint_name = kcu.constraint_name
                JOIN information_schema.constraint_column_usage ccu
                  ON ccu.constraint_name = tc.constraint_name
                WHERE tc.table_schema = 'public' AND tc.table_name = %s
                  AND tc.constraint_type = 'FOREIGN KEY'
                """,
                (tbl,),
            ).fetchall()
            if fks:
                print("  Foreign Keys:", [dict(fk) for fk in fks])
    close_neon_pool()


if __name__ == "__main__":
    main()
