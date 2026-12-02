"""Dataset management API routes."""

from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from app.core.security import AuthenticatedUser, get_current_user
from app.schemas.dataset import DatasetColumnMapping, DatasetResponse
from app.services.dataset_service import DatasetService

router = APIRouter(prefix="/datasets", tags=["Datasets"])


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
