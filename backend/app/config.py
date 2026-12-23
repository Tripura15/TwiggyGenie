from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET_DIR = PROJECT_ROOT / "1797832421911-twiggy_genie_v1" / "twiggy_genie_v1"
DEFAULT_SQLITE_PATH = PROJECT_ROOT / "twiggy_genie.db"


DEV_JWT_SECRET = "dev-only-change-me-in-production"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    database_url: str = f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"
    dataset_dir: Path = DEFAULT_DATASET_DIR

    jwt_secret_key: str = DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    order_preview_ttl_seconds: int = 300
    high_value_order_threshold: int = 2000

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    mcp_server_url: str = "http://localhost:8001/mcp"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    def validate_production_config(self) -> None:
        """Fail fast if unsafe defaults are used when ENVIRONMENT=production."""
        if self.environment.strip().lower() != "production":
            return
        secret = (self.jwt_secret_key or "").strip()
        if not secret or secret == DEV_JWT_SECRET or len(secret) < 32:
            raise RuntimeError(
                "Insecure JWT_SECRET_KEY in production. Set a random secret of at least 32 characters."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
