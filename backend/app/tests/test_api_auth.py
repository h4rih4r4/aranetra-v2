"""Tests for API key authentication and production config validation.

These tests verify:
- Missing / invalid / valid API key behavior on the investigations endpoint.
- Production fail-fast validation in Settings (TD-16).
"""

import uuid
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.deps import get_db
from app.main import app

client = TestClient(app)

VALID_API_KEY = "aranetra-test-api-key"
INVALID_API_KEY = "wrong-key"


def _override_get_db():
    """Override get_db to return a mock session to avoid connection errors."""
    from unittest.mock import MagicMock

    return MagicMock()


# ── API key authentication tests ────────────────────────────────────────────


def test_missing_api_key():
    response = client.post("/investigations/", json={})
    assert response.status_code == 403
    assert response.json()["detail"] == "Could not validate API key"


def test_invalid_api_key():
    response = client.post(
        "/investigations/",
        json={},
        headers={"X-API-Key": INVALID_API_KEY},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Could not validate API key"


def test_valid_api_key():
    # Override DB dependency to avoid connection errors
    app.dependency_overrides[get_db] = _override_get_db
    try:
        # Mock the service to avoid actual processing and potential errors
        with patch(
            "app.api.routers.investigations.create_investigation",
            return_value=uuid.uuid4(),
        ):
            response = client.post(
                "/investigations/",
                json={"test": "alert"},
                headers={"X-API-Key": VALID_API_KEY},
            )
        # Accept any status other than 403 (since auth passed).
        assert response.status_code != 403
    finally:
        app.dependency_overrides.clear()


# ── Production config validation tests (TD-16) ─────────────────────────────


def test_production_validation_fails_on_default_dev_key():
    from app.config import DEFAULT_DEV_API_KEY, Settings

    with pytest.raises(ValidationError, match="ARANETRA_API_KEY must be set in production"):
        Settings(ENV="production", API_KEY=DEFAULT_DEV_API_KEY)


def test_production_validation_fails_on_empty_key():
    from app.config import Settings

    with pytest.raises(ValidationError, match="ARANETRA_API_KEY must be set in production"):
        Settings(ENV="production", API_KEY="")


def test_production_validation_succeeds_with_secure_key():
    from app.config import Settings

    settings_instance = Settings(ENV="production", API_KEY="secure-production-only-key")
    assert settings_instance.ENV == "production"
    assert settings_instance.API_KEY == "secure-production-only-key"


def test_dev_validation_succeeds_with_dev_key():
    from app.config import DEFAULT_DEV_API_KEY, Settings

    settings_instance = Settings(ENV="development", API_KEY=DEFAULT_DEV_API_KEY)
    assert settings_instance.API_KEY == DEFAULT_DEV_API_KEY


def test_production_debug_defaults_to_false():
    """In production, DEBUG should auto-flip to False unless explicitly overridden."""
    from app.config import Settings

    settings_instance = Settings(ENV="production", API_KEY="secure-key-123")
    assert settings_instance.DEBUG is False


def test_development_debug_defaults_to_true():
    """In development, DEBUG should default to True."""
    from app.config import Settings

    settings_instance = Settings(ENV="development")
    assert settings_instance.DEBUG is True