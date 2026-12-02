"""Background LSTM training job API routes."""

from fastapi import APIRouter, Depends, status

from app.core.security import AuthenticatedUser, get_current_user
from app.schemas.training import TrainingJobResponse, TrainingStartRequest
from app.services.training_service import TrainingService

router = APIRouter(prefix="/training", tags=["Training"])


@router.post("/start", response_model=TrainingJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def start_training(
    request: TrainingStartRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Queue a background Celery LSTM training job."""
    return TrainingService().start_training(current_user, request)


@router.get("/jobs", response_model=list[TrainingJobResponse])
async def list_training_jobs(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict]:
    """List training jobs owned by the authenticated user."""
    return TrainingService().list_jobs(current_user)


@router.get("/jobs/{job_id}", response_model=TrainingJobResponse)
async def get_training_job(
    job_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Get status, progress, and logs for a specific training job."""
    return TrainingService().get_job(current_user, job_id)


@router.post("/jobs/{job_id}/cancel", response_model=TrainingJobResponse)
async def cancel_training_job(
    job_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Cancel a queued or running training job."""
    return TrainingService().cancel_job(current_user, job_id)
