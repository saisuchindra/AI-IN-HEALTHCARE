"""Dataset management API routes."""

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from pydantic import BaseModel

from app.core.security import AuthenticatedUser, get_current_user
from app.schemas.dataset import DatasetColumnMapping, DatasetResponse
from app.services.dataset_service import DatasetService

router = APIRouter(prefix="/datasets", tags=["Datasets"])


class DatasetRegisterRequest(BaseModel):
    """Request to register an existing validated dataset file."""

    dataset_name: str
    file_path: str


@router.post("/register", response_model=DatasetResponse, status_code=status.HTTP_201_CREATED)
async def register_dataset(
    request: DatasetRegisterRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Register and validate an existing local EEG CSV dataset in the database."""
    return DatasetService().register_local_dataset(
        user=current_user,
        dataset_name=request.dataset_name,
        file_path=request.file_path,
    )


@router.post("/upload", response_model=DatasetResponse, status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    file: UploadFile = File(...),
    dataset_name: str | None = Form(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Upload, validate, and store an EEG dataset (CSV or EDF) in Supabase."""
    content = await file.read()
    service = DatasetService()
    return service.upload_and_validate(
        user=current_user,
        filename=file.filename or "dataset.csv",
        file_bytes=content,
        dataset_name=dataset_name,
    )


@router.get("", response_model=list[DatasetResponse])
async def list_datasets(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict]:
    """List datasets owned by the authenticated user."""
    return DatasetService().list_datasets(current_user)


@router.get("/{dataset_id}", response_model=DatasetResponse)
async def get_dataset(
    dataset_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Retrieve metadata for a specific dataset owned by the user."""
    return DatasetService().get_dataset(current_user, dataset_id)


@router.delete("/{dataset_id}")
async def delete_dataset(
    dataset_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Delete a dataset from Supabase Storage and PostgreSQL."""
    return DatasetService().delete_dataset(current_user, dataset_id)


@router.post("/{dataset_id}/validate", response_model=DatasetResponse)
async def validate_dataset(
    dataset_id: str,
    mapping: DatasetColumnMapping | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Re-run dataset validation with optional custom column mapping."""
    return DatasetService().validate_dataset(current_user, dataset_id, mapping=mapping)


@router.get("/{dataset_id}/samples")
async def get_dataset_samples(
    dataset_id: str,
    offset: int = 0,
    limit: int = 12,
    class_filter: int | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Return real 178-point EEG signal windows from the selected dataset for visualization."""
    from app.services.preprocessing_service import (
        inspect_and_resolve_columns,
        load_dataset_dataframe,
    )

    service = DatasetService()
    dataset = service.get_dataset(current_user, dataset_id)
    raw_bytes = service.load_dataset_bytes(dataset)
    fmt = dataset["file_format"]

    with service.storage.temporary_file(suffix=f".{fmt}", content=raw_bytes) as tmp_path:
        df = load_dataset_dataframe(tmp_path, fmt)

    target_col, id_col, signal_cols = inspect_and_resolve_columns(df)
    if class_filter is not None:
        df = df[df[target_col] == class_filter]

    total_matching = int(len(df))
    safe_limit = max(1, min(limit, 50))
    safe_offset = max(0, offset)
    sliced = df.iloc[safe_offset : safe_offset + safe_limit]

    samples = []
    for idx, row in sliced.iterrows():
        samples.append(
            {
                "row_index": int(idx),
                "sample_id": str(row[id_col]) if id_col else f"sample_{idx}",
                "label": int(row[target_col]),
                "is_seizure": int(row[target_col]) == 1,
                "signal": [float(row[c]) for c in signal_cols],
            }
        )

    return {
        "dataset_id": dataset["id"],
        "dataset_name": dataset["dataset_name"],
        "total_matching": total_matching,
        "feature_count": len(signal_cols),
        "samples": samples,
    }
