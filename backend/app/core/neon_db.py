"""Neon Lakebase Postgres connection pool (pooled runtime) and direct migration runner."""

from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import get_settings
from app.utils.logging import get_logger

logger = get_logger(__name__)

_pool: ConnectionPool | None = None


def get_neon_pool() -> ConnectionPool | None:
    """
    Return a lazy-initialized psycopg ConnectionPool using the pooled DATABASE_URL.
    Returns None if DATABASE_URL is not configured.
    """
    global _pool
    settings = get_settings()
    if not settings.DATABASE_URL:
        return None
    if _pool is None:
        _pool = ConnectionPool(
            conninfo=settings.DATABASE_URL,
            min_size=1,
            max_size=5,
            kwargs={"row_factory": dict_row},
            open=True,
        )
    return _pool


def close_neon_pool() -> None:
    """Close the global Neon connection pool on shutdown."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def check_neon_health() -> dict[str, Any]:
    """Verify live connectivity to Neon Lakebase Postgres via the pooled connection."""
    settings = get_settings()
    if not settings.DATABASE_URL:
        return {
            "configured": False,
            "connected": False,
            "branch": settings.NEON_BRANCH or None,
        }

    pool = get_neon_pool()
    if pool is None:
        return {"configured": False, "connected": False, "branch": settings.NEON_BRANCH or None}

    try:
        with pool.connection() as conn:
            row = conn.execute("SELECT 1 AS ok, current_database() AS db_name").fetchone()
            return {
                "configured": True,
                "connected": bool(row and row.get("ok") == 1),
                "database": row.get("db_name") if row else None,
                "branch": settings.NEON_BRANCH or None,
            }
    except Exception as exc:
        logger.warning("Neon Postgres health check failed: %s", type(exc).__name__)
        return {
            "configured": True,
            "connected": False,
            "branch": settings.NEON_BRANCH or None,
        }


def run_neon_migrations() -> list[str]:
    """
    Apply Neon Postgres schema migrations (003, 004) using the direct (non-pooled)
    DATABASE_URL_UNPOOLED connection string, following Neon best practices.
    """
    settings = get_settings()
    conninfo = settings.DATABASE_URL_UNPOOLED or settings.DATABASE_URL
    if not conninfo:
        raise RuntimeError("DATABASE_URL_UNPOOLED / DATABASE_URL is not configured.")

    migrations_dir = Path(__file__).resolve().parents[1] / "database" / "migrations"
    applied: list[str] = []
    with psycopg.connect(conninfo) as conn:
        for fname in ("003_neon_postgres_schema.sql", "004_neon_enhancements.sql"):
            migration_path = migrations_dir / fname
            if migration_path.exists():
                conn.execute(migration_path.read_text(encoding="utf-8"))
                applied.append(fname)
        conn.commit()

    return applied
