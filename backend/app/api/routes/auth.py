"""Authentication routes for researcher/admin JWT sessions in Neon mode."""

from datetime import datetime, timedelta, timezone
import hmac
from typing import Literal

import jwt
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.config import get_settings
from app.core.exceptions import AppError, AuthorizationError
from app.core.security import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/auth", tags=["Auth"])


class TokenRequest(BaseModel):
    """Sign-in request for Neon research session."""

    email: str = Field(default="researcher@neuroseize.ai", min_length=3, max_length=255)
    role: Literal["user", "admin"] = "user"
    user_id: str | None = None
    admin_secret: str | None = None


@router.post("/token")
async def issue_token(request: TokenRequest) -> dict:
    """
    Issue a signed HS256 Bearer JWT when running in Neon mode.
    Admin role issuance requires a verified ADMIN_ACCESS_KEY.
    """
    settings = get_settings()
    secret = settings.effective_jwt_secret
    if not secret:
        raise AppError(
            "JWT signing secret is not configured. Use Supabase Auth to obtain a token.",
            status_code=400,
            error_code="AUTH_NOT_CONFIGURED",
        )

    if request.role == "admin":
        expected = settings.ADMIN_ACCESS_KEY
        provided = request.admin_secret or ""
        if not expected or not hmac.compare_digest(provided, expected):
            raise AuthorizationError(
                "Valid administrator access key is required to obtain an admin session."
            )

    subject = request.user_id or ("admin-researcher" if request.role == "admin" else "system-researcher")
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "email": request.email,
        "app_role": request.role,
        "aud": "authenticated",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=12)).timestamp()),
    }
    token = jwt.encode(payload, secret, algorithm="HS256")
    return {
        "success": True,
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": subject,
            "email": request.email,
            "role": request.role,
        },
    }


@router.get("/me")
async def get_me(current_user: AuthenticatedUser = Depends(get_current_user)) -> dict:
    """Return the currently authenticated user's profile context."""
    return {
        "id": current_user.id,
        "email": current_user.email,
        "role": current_user.role,
    }
