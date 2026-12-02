"""Trained ML models and evaluation metrics API routes."""

from fastapi import APIRouter, Depends

from app.core.security import AuthenticatedUser, get_current_user
from app.schemas.prediction import EXPERIMENTAL_DISCLAIMER
from app.schemas.training import ModelMetricsResponse, ModelResponse
from app.services.training_service import TrainingService

router = APIRouter(prefix="/models", tags=["Models"])


@router.get("", response_model=list[ModelResponse])
async def list_models(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict]:
    """List trained ML models owned by the authenticated user."""
    return TrainingService().list_models(current_user)


@router.get("/{model_id}", response_model=ModelResponse)
async def get_model(
    model_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Get metadata for a specific trained model."""
    return TrainingService().get_model(current_user, model_id)


@router.get("/{model_id}/metrics", response_model=ModelMetricsResponse)
async def get_model_metrics(
    model_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ModelMetricsResponse:
    """Return test-set evaluation metrics and reliability disclaimer for a trained model."""
    model = TrainingService().get_model(current_user, model_id)
    return ModelMetricsResponse(
        model_id=model["id"],
        model_name=model["model_name"],
        model_version=model["model_version"],
        classification_mode=model["classification_mode"],
        evaluation_metrics=model.get("evaluation_metrics") or {},
        clinical_disclaimer=EXPERIMENTAL_DISCLAIMER,
    )
