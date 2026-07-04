"""Centralized configuration for Aranetra backend.

All settings are sourced from environment variables with the ``ARANETRA_``
prefix (e.g. ``ARANETRA_DATABASE_URL``).  Dev-safe defaults are provided so
the application starts without any env vars in development/testing.

In **production** (``ARANETRA_ENV=production``), the application fails fast
at import time if required secrets are missing or still set to their dev
defaults.
"""

from __future__ import annotations

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Sentinel value for the development-only API key.
# Kept as a module-level constant so tests can import it for assertions.
DEFAULT_DEV_API_KEY = "aranetra-dev-api-key"


class Settings(BaseSettings):
    """Application settings bound to ``ARANETRA_*`` environment variables.

    Attributes:
        ENV: Runtime environment name (``development``, ``testing``,
            ``production``).  Controls fail-fast validation and debug mode.
        DATABASE_URL: SQLAlchemy-compatible PostgreSQL connection string.
        API_KEY: Shared secret for ``X-API-Key`` header authentication.
        ALLOWED_ORIGINS: Comma-separated list of CORS origins.
        DEBUG: Enable debug-level behaviour.  Defaults to ``True`` outside
            production.
    """

    model_config = SettingsConfigDict(
        env_prefix="ARANETRA_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    ENV: str = "development"
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost/test_db"
    API_KEY: str = DEFAULT_DEV_API_KEY
    ALLOWED_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
    ]
    DEBUG: bool = True

    # Wazuh Indexer configuration (defaults to None to support optional deployment)
    WAZUH_INDEXER_URL: str = "https://localhost:9200"
    WAZUH_USERNAME: str | None = None
    WAZUH_PASSWORD: str | None = None
    WAZUH_VERIFY_TLS: bool = True
    WAZUH_REQUEST_TIMEOUT: float = 10.0
    WAZUH_PAGE_SIZE: int = 250

    # Phase C — Polling & Checkpointing
    WAZUH_ENABLED: bool = False
    WAZUH_POLL_INTERVAL: float = 30.0  # seconds between poll cycles
    WAZUH_CHECKPOINT_FILE: str = "/tmp/aranetra_wazuh_checkpoint.json"
    WAZUH_LOCK_FILE: str = "/tmp/aranetra_wazuh_poller.lock"

    # Epic 12 — Platform Security & Hardening Settings
    JWT_SECRET_KEY: str = "aranetra-dev-jwt-secret-do-not-use-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 5
    DATABASE_POOL_RECYCLE: int = 1800

    @model_validator(mode="after")
    def _enforce_production_constraints(self) -> Settings:
        """Fail fast if production/configuration is missing required secrets or uses insecure settings."""
        # Check invalid JWT config in all environments to prevent configuration bugs
        if not self.JWT_SECRET_KEY:
            raise ValueError("JWT_SECRET_KEY must be a non-empty string.")
        if not self.JWT_ALGORITHM:
            raise ValueError("JWT_ALGORITHM must be a non-empty string.")
        if self.ACCESS_TOKEN_EXPIRE_MINUTES <= 0:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be greater than 0.")
        if self.REFRESH_TOKEN_EXPIRE_DAYS <= 0:
            raise ValueError("REFRESH_TOKEN_EXPIRE_DAYS must be greater than 0.")

        if self.ENV == "production":
            # 1. API key checks
            if not self.API_KEY or self.API_KEY == DEFAULT_DEV_API_KEY:
                raise ValueError(
                    "CRITICAL: Application startup failed. "
                    "ARANETRA_API_KEY must be set in production "
                    "and cannot equal DEFAULT_DEV_API_KEY."
                )

            # 2. JWT Secret Key checks
            if self.JWT_SECRET_KEY == "aranetra-dev-jwt-secret-do-not-use-in-production":
                raise ValueError(
                    "CRITICAL: Application startup failed. "
                    "ARANETRA_JWT_SECRET_KEY must be set to a secure secret in production "
                    "and cannot equal the development default."
                )

            # 3. Database Pool Size checks
            if self.DATABASE_POOL_SIZE < 20:
                raise ValueError(
                    "CRITICAL: Application startup failed. ARANETRA_DATABASE_POOL_SIZE must be >= 20 in production."
                )

            # 4. Checkpoint & Lock file checks in production
            def is_in_tmp(path: str) -> bool:
                try:
                    import os

                    resolved = os.path.abspath(path)
                    return (
                        resolved == "/tmp"
                        or resolved.startswith("/tmp/")
                        or resolved == "/private/tmp"
                        or resolved.startswith("/private/tmp/")
                    )
                except Exception:
                    return False

            if is_in_tmp(self.WAZUH_CHECKPOINT_FILE):
                raise ValueError(
                    "CRITICAL: Application startup failed. "
                    "WAZUH_CHECKPOINT_FILE cannot point to ephemeral /tmp directory in production."
                )
            if is_in_tmp(self.WAZUH_LOCK_FILE):
                raise ValueError(
                    "CRITICAL: Application startup failed. "
                    "WAZUH_LOCK_FILE cannot point to ephemeral /tmp directory in production."
                )

            # Production should not run with debug enabled by default.
            # Explicitly allow override via ARANETRA_DEBUG=true if needed.
            if self.DEBUG is True:
                object.__setattr__(self, "DEBUG", False)
        return self


settings = Settings()
