"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings validated via Pydantic."""

    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local", "../.env", "../.env.local"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "AI-Based Seizure Classification Using EEG Signals and LSTM Networks"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api"
    CORS_ORIGINS: List[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
        ]
    )

    # Supabase
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_STORAGE_BUCKET: str = "eeg-datasets"

    # Neon Lakebase Postgres
    DATABASE_URL: str = ""
    DATABASE_URL_UNPOOLED: str = ""
    NEON_BRANCH: str = ""
    NEON_BRANCH_ID: str = ""
    ADMIN_ACCESS_KEY: str = ""

    # Celery / Redis
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # File Upload & Paths
    MAX_UPLOAD_SIZE_MB: int = 50
    ALLOWED_DATASET_EXTENSIONS: str = ".csv,.edf"
    LOCAL_ARTIFACTS_DIR: str = "./artifacts"
    TEMP_DIR: str = "./tmp_uploads"

    # ML Training & Resource Limits
    DEFAULT_EPOCHS: int = 30
    MAX_EPOCHS: int = 200
    DEFAULT_BATCH_SIZE: int = 32
    MAX_BATCH_SIZE: int = 256
    RANDOM_SEED: int = 42
    RATE_LIMIT_DEFAULT: str = "60/minute"

    @property
    def use_neon_db(self) -> bool:
        """Use Neon Lakebase Postgres directly when DATABASE_URL is set and Supabase is not."""
        return bool(self.DATABASE_URL and not self.SUPABASE_URL)

    @property
    def effective_jwt_secret(self) -> str:
        """JWT secret used for HS256 token verification and local Neon auth issuance."""
        if self.SUPABASE_JWT_SECRET:
            return self.SUPABASE_JWT_SECRET
        if self.use_neon_db:
            return "neon-local-research-jwt-secret-key-32-chars!"
        return ""

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def allowed_extensions_set(self) -> set[str]:
        return {
            ext.strip().lower()
            for ext in self.ALLOWED_DATASET_EXTENSIONS.split(",")
            if ext.strip()
        }

    @property
    def artifacts_path(self) -> Path:
        path = Path(self.LOCAL_ARTIFACTS_DIR).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def temp_path(self) -> Path:
        path = Path(self.TEMP_DIR).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
