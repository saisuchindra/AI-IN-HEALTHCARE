"""Administrator-only monitoring and governance endpoints."""

from fastapi import APIRouter, Depends

from app.core.security import AuthenticatedUser, require_admin
from app.core.supabase import get_supabase_admin_client

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/dashboard")
async def admin_dashboard(
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict:
    """Return system-wide aggregate counts for verified administrators."""
    client = get_supabase_admin_client()
    datasets = client.table("eeg_datasets").select("id", count="exact").execute()
    jobs = client.table("training_jobs").select("id,status", count="exact").execute()
    models = client.table("ml_models").select("id", count="exact").execute()
    predictions = client.table("predictions").select("id", count="exact").execute()

    job_rows = jobs.data or []
    running_jobs = sum(1 for j in job_rows if j.get("status") == "running")
    failed_jobs = sum(1 for j in job_rows if j.get("status") == "failed")

    return {
        "success": True,
        "summary": {
            "total_datasets": datasets.count or len(datasets.data or []),
            "total_training_jobs": jobs.count or len(job_rows),
            "running_training_jobs": running_jobs,
            "failed_training_jobs": failed_jobs,
            "total_models": models.count or len(models.data or []),
            "total_predictions": predictions.count or len(predictions.data or []),
        },
    }


@router.get("/datasets")
async def admin_list_datasets(
    _admin: AuthenticatedUser = Depends(require_admin),
) -> list[dict]:
    """List all dataset metadata records across users (excludes raw EEG arrays)."""
    client = get_supabase_admin_client()
    res = (
        client.table("eeg_datasets")
        .select(
            "id,user_id,dataset_name,file_size,file_format,total_samples,"
            "feature_count,validation_status,created_at"
        )
        .order("created_at", desc=True)
        .limit(200)
        .execute()
    )
    return res.data or []


@router.get("/training-jobs")
async def admin_list_training_jobs(
    _admin: AuthenticatedUser = Depends(require_admin),
) -> list[dict]:
    """List all training jobs across users for operational monitoring."""
    client = get_supabase_admin_client()
    res = (
        client.table("training_jobs")
        .select("*")
        .order("created_at", desc=True)
        .limit(200)
        .execute()
    )
    return res.data or []


@router.get("/models")
async def admin_list_models(
    _admin: AuthenticatedUser = Depends(require_admin),
) -> list[dict]:
    """List all trained model metadata records across users."""
    client = get_supabase_admin_client()
    res = (
        client.table("ml_models")
        .select("*")
        .order("created_at", desc=True)
        .limit(200)
        .execute()
    )
    return res.data or []
