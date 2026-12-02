"""Supabase client factories for user-scoped (RLS) and service-role operations."""

from functools import lru_cache
from supabase import Client, create_client

from app.config import get_settings
from app.core.exceptions import AppError


@lru_cache
def get_supabase_admin_client() -> Client:
    """
    Return a Supabase client authenticated with the service role key.
    Strictly for internal server/worker operations after explicit authorization checks.
    Never expose this client's key to any API response or frontend.
    """
    settings = get_settings()
    if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
        raise AppError(
            "Supabase server configuration is incomplete (SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY).",
            status_code=500,
            error_code="SUPABASE_CONFIG_ERROR",
        )
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)


def get_supabase_user_client(access_token: str) -> Client:
    """
    Return a Supabase client authenticated with the caller's JWT.
    All PostgreSQL queries through this client enforce Supabase RLS policies (auth.uid()).
    """
    settings = get_settings()
    if not settings.SUPABASE_URL or not settings.SUPABASE_ANON_KEY:
        raise AppError(
            "Supabase client configuration is incomplete (SUPABASE_URL / SUPABASE_ANON_KEY).",
            status_code=500,
            error_code="SUPABASE_CONFIG_ERROR",
        )
    client = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
    client.postgrest.auth(access_token)
    return client
