"""EEG preprocessing API routes."""

from fastapi import APIRouter, Depends

from app.core.security import AuthenticatedUser, get_current_user
from app.schemas.dataset import PreprocessingRequest, PreprocessingResponse
from app.services.dataset_service import DatasetService
from app.services.preprocessing_service import (
    distribution_dict,
    load_dataset_dataframe,
    preprocess_eeg_dataframe,
)
from app.services.storage_service import StorageService

router = APIRouter(prefix="/preprocessing", tags=["Preprocessing"])


@router.post("/{dataset_id}", response_model=PreprocessingResponse)
async def preprocess_dataset(
    dataset_id: str,
    request: PreprocessingRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PreprocessingResponse:
    """Run leakage-free preprocessing on an uploaded dataset and return split diagnostics."""
    dataset_service = DatasetService()
    storage = StorageService()

    dataset = dataset_service.get_dataset(current_user, dataset_id)
    raw_bytes = storage.download_bytes(dataset["storage_path"])
    fmt = dataset["file_format"]

    with storage.temporary_file(suffix=f".{fmt}", content=raw_bytes) as tmp_path:
        df = load_dataset_dataframe(tmp_path, fmt)

    result = preprocess_eeg_dataframe(
        df=df,
        classification_mode=request.classification_mode,
        test_size=request.test_size,
        val_size=request.val_size,
        random_seed=request.random_seed,
        use_group_split=request.use_group_split,
        mapping=request.column_mapping,
    )

    return PreprocessingResponse(
        success=True,
        dataset_id=dataset["id"],
        classification_mode=result.classification_mode,
        num_classes=result.num_classes,
        feature_count=result.X_train.shape[1],
        train_samples=len(result.X_train),
        val_samples=len(result.X_val),
        test_samples=len(result.X_test),
        split_strategy=result.split_strategy,
        leakage_warning=result.leakage_warning,
        class_distribution_train=distribution_dict(result.y_train, result.class_names),
        class_distribution_val=distribution_dict(result.y_val, result.class_names),
        class_distribution_test=distribution_dict(result.y_test, result.class_names),
    )
