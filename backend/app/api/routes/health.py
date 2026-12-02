"""Health check endpoint."""

from datetime import datetime, timezone

from fastapi import APIRouter

from app.config import get_settings
from app.core.neon_db import check_neon_health

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check() -> dict:
    """Return service health status, Supabase readiness, and live Neon Postgres status."""
    settings = get_settings()
    neon_status = check_neon_health()
    return {
        "success": True,
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "supabase_configured": bool(settings.SUPABASE_URL and settings.SUPABASE_ANON_KEY),
        "neon_postgres": neon_status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
