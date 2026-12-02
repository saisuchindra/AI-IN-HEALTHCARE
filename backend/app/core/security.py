"""JWT authentication, role verification, and rate-limiting helpers."""

from typing import Any

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import get_settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.supabase import get_supabase_admin_client, get_supabase_user_client
from app.utils.logging import get_logger

logger = get_logger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)
limiter = Limiter(key_func=get_remote_address)


class AuthenticatedUser(BaseModel):
    """Authenticated user context extracted from a verified Supabase JWT."""

    id: str
    email: str | None = None
    role: str = "user"
    access_token: str


def verify_supabase_jwt(token: str) -> dict[str, Any]:
    """
    Verify a Supabase Auth JWT.
    Uses SUPABASE_JWT_SECRET when configured; otherwise validates via Supabase Auth API.
    """
    settings = get_settings()
    jwt_secret = settings.effective_jwt_secret
    if jwt_secret:
        try:
            payload = jwt.decode(
                token,
                jwt_secret,
                algorithms=["HS256"],
                audience="authenticated",
            )
            if not payload.get("sub"):
                raise AuthenticationError("Token missing subject claim.")
            return payload
        except jwt.ExpiredSignatureError as exc:
            raise AuthenticationError("Authentication token has expired.") from exc
        except jwt.InvalidTokenError as exc:
            raise AuthenticationError("Invalid authentication token.") from exc

    # Fallback: verify token directly with Supabase Auth server
    try:
        admin_client = get_supabase_admin_client()
        user_resp = admin_client.auth.get_user(token)
        if not user_resp or not user_resp.user:
            raise AuthenticationError("Invalid or expired authentication token.")
        return {
            "sub": str(user_resp.user.id),
            "email": user_resp.user.email,
        }
    except AuthenticationError:
        raise
    except Exception as exc:
        logger.warning("Supabase JWT verification failed: %s", type(exc).__name__)
        raise AuthenticationError("Could not validate authentication credentials.") from exc


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthenticatedUser:
    """FastAPI dependency to authenticate the caller via Supabase Bearer JWT."""
    if not credentials or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Missing Bearer authentication token.")

    token = credentials.credentials
    payload = verify_supabase_jwt(token)
    user_id = str(payload["sub"])
    email = payload.get("email")

    # Fetch role from public.profiles under RLS when Supabase is configured
    role = str(payload.get("app_role", "user"))
    settings = get_settings()
    if settings.SUPABASE_URL and settings.SUPABASE_ANON_KEY:
        try:
            user_client = get_supabase_user_client(token)
            res = (
                user_client.table("profiles")
                .select("role")
                .eq("id", user_id)
                .maybe_single()
                .execute()
            )
            if res.data and res.data.get("role"):
                role = str(res.data["role"])
        except Exception as exc:
            logger.warning("Failed to fetch user profile role for %s: %s", user_id, type(exc).__name__)

    return AuthenticatedUser(
        id=user_id,
        email=email,
        role=role,
        access_token=token,
    )


async def require_admin(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    """FastAPI dependency requiring verified admin role."""
    if current_user.role != "admin":
        raise AuthorizationError("Administrator privileges are required for this endpoint.")
    return current_user
