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
    WAZUH_POLL_INTERVAL: float = 30.0          # seconds between poll cycles
    WAZUH_CHECKPOINT_FILE: str = "/tmp/aranetra_wazuh_checkpoint.json"
    WAZUH_LOCK_FILE: str = "/tmp/aranetra_wazuh_poller.lock"

    @model_validator(mode="after")
    def _enforce_production_constraints(self) -> "Settings":
        """Fail fast if production is missing required secrets."""
        if self.ENV == "production":
            if not self.API_KEY or self.API_KEY == DEFAULT_DEV_API_KEY:
                raise ValueError(
                    "CRITICAL: Application startup failed. "
                    "ARANETRA_API_KEY must be set in production "
                    "and cannot equal DEFAULT_DEV_API_KEY."
                )
            # Production should not run with debug enabled by default.
            # Explicitly allow override via ARANETRA_DEBUG=true if needed.
            if self.DEBUG is True and self.ENV == "production":
                object.__setattr__(self, "DEBUG", False)
        return self


settings = Settings()
