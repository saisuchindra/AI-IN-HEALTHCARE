"""Administrator-only monitoring and governance endpoints."""

from fastapi import APIRouter, Depends

from app.config import get_settings
from app.core.neon_db import check_neon_health, get_neon_pool
from app.core.security import AuthenticatedUser, require_admin
from app.core.supabase import get_supabase_admin_client
from app.services.dataset_service import _serialize_row

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/dashboard")
async def admin_dashboard(
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict:
    """Return system-wide aggregate counts for verified administrators."""
    settings = get_settings()
    if settings.use_neon_db:
        pool = get_neon_pool()
        assert pool is not None
        with pool.connection() as conn:
            ds_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM public.neon_eeg_datasets").fetchone()["cnt"]
            jobs_rows = conn.execute("SELECT status FROM public.neon_training_jobs").fetchall()
            mdl_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM public.neon_ml_models").fetchone()["cnt"]
            pred_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM public.neon_predictions").fetchone()["cnt"]
        running_jobs = sum(1 for j in jobs_rows if j.get("status") == "running")
        failed_jobs = sum(1 for j in jobs_rows if j.get("status") == "failed")
        return {
            "success": True,
            "database": check_neon_health(),
            "summary": {
                "total_datasets": ds_cnt,
                "total_training_jobs": len(jobs_rows),
                "running_training_jobs": running_jobs,
                "failed_training_jobs": failed_jobs,
                "total_models": mdl_cnt,
                "total_predictions": pred_cnt,
            },
        }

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
    settings = get_settings()
    if settings.use_neon_db:
        pool = get_neon_pool()
        assert pool is not None
        with pool.connection() as conn:
            rows = conn.execute(
                """
                SELECT id, user_id, dataset_name, file_size, file_format, total_samples,
                       feature_count, validation_status, created_at
                FROM public.neon_eeg_datasets
                ORDER BY created_at DESC
                LIMIT 200
                """
            ).fetchall()
        return [_serialize_row(r) for r in rows]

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
    settings = get_settings()
    if settings.use_neon_db:
        pool = get_neon_pool()
        assert pool is not None
        with pool.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM public.neon_training_jobs ORDER BY created_at DESC LIMIT 200"
            ).fetchall()
        return [_serialize_row(r) for r in rows]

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
    settings = get_settings()
    if settings.use_neon_db:
        pool = get_neon_pool()
        assert pool is not None
        with pool.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM public.neon_ml_models ORDER BY created_at DESC LIMIT 200"
            ).fetchall()
        return [_serialize_row(r) for r in rows]

    client = get_supabase_admin_client()
    res = (
        client.table("ml_models")
        .select("*")
        .order("created_at", desc=True)
        .limit(200)
        .execute()
    )
    return res.data or []
