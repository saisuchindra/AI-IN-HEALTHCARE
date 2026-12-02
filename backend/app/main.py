"""FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.api.routes import (
    admin,
    auth,
    datasets,
    health,
    models,
    predictions,
    preprocessing,
    training,
)
from app.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.neon_db import close_neon_pool
from app.core.security import limiter
from app.utils.logging import setup_logging


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    close_neon_pool()


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()
    setup_logging("DEBUG" if settings.DEBUG else "INFO")

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Experimental AI Healthcare backend for EEG seizure classification using "
            "LSTM neural networks, FastAPI, Celery, and Supabase. "
            "Not a medical diagnostic or clinical warning device."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_middleware(SlowAPIMiddleware)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    register_exception_handlers(app)

    prefix = settings.API_V1_PREFIX
    app.include_router(auth.router, prefix=prefix)
    app.include_router(health.router, prefix=prefix)
    app.include_router(datasets.router, prefix=prefix)
    app.include_router(preprocessing.router, prefix=prefix)
    app.include_router(training.router, prefix=prefix)
    app.include_router(models.router, prefix=prefix)
    app.include_router(predictions.router, prefix=prefix)
    app.include_router(admin.router, prefix=prefix)

    return app


app = create_app()
