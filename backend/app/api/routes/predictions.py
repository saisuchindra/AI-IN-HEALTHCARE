"""EEG seizure classification prediction API routes."""

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.core.security import AuthenticatedUser, get_current_user
from app.schemas.prediction import (
    BatchPredictionResponse,
    PredictionHistoryRecord,
    PredictionResponse,
    SinglePredictionRequest,
)
from app.services.prediction_service import PredictionService

router = APIRouter(prefix="/predictions", tags=["Predictions"])


@router.post("/single", response_model=PredictionResponse)
async def predict_single_window(
    request: SinglePredictionRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PredictionResponse:
    """Classify a single 178-sample EEG window using the trained LSTM model."""
    return PredictionService().predict_single(current_user, request)


@router.post("/upload", response_model=BatchPredictionResponse)
@router.post("/batch", response_model=BatchPredictionResponse)
async def predict_csv_upload(
    file: UploadFile = File(...),
    model_id: str | None = Form(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> BatchPredictionResponse:
    """Classify all 178-sample EEG rows in an uploaded CSV file."""
    content = await file.read()
    return PredictionService().predict_csv(
        user=current_user,
        filename=file.filename or "samples.csv",
        file_bytes=content,
        model_id=model_id,
    )


@router.get("/history", response_model=list[PredictionHistoryRecord])
async def get_prediction_history(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict]:
    """Retrieve the authenticated user's prediction history."""
    return PredictionService().get_history(current_user)


@router.get("/{prediction_id}", response_model=PredictionHistoryRecord)
async def get_prediction(
    prediction_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Retrieve a specific prediction record owned by the user."""
    return PredictionService().get_prediction(current_user, prediction_id)
