"""Unit tests for AuthService and Rate Limiting (Epic 12)."""

import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.api.rate_limit import InMemoryRateLimiter
from app.api.services.auth import AuthService
from app.models.user import RefreshToken, User, UserRole


# ── AuthService Tests ────────────────────────────────────────────────────────


def test_auth_service_hash_password():
    """Verify Argon2id password hashing."""
    service = AuthService()
    password = "SuperSecretPassword123!"
    hashed = service.get_password_hash(password)

    assert hashed != password
    assert hashed.startswith("$argon2id$")
    assert service.verify_password(password, hashed)
    assert not service.verify_password("wrong-password", hashed)


def test_auth_service_token_generation():
    """Verify access and refresh token generation."""
    service = AuthService()
    db = MagicMock(spec=Session)
    user_id = uuid.uuid4()

    access_token = service.create_access_token(user_id, "manager", "test_admin")
    assert access_token is not None

    refresh_token = service.create_refresh_token(db, user_id)
    assert refresh_token is not None
    assert len(refresh_token) == 64

    # Verify that the refresh token was persisted
    db.add.assert_called_once()
    db.flush.assert_called_once()
    added_token = db.add.call_args[0][0]
    assert isinstance(added_token, RefreshToken)
    assert added_token.user_id == user_id
    assert added_token.token_hash is not None


def test_auth_service_token_generation():
    """Verify access and refresh token generation."""
    service = AuthService()
    db = MagicMock(spec=Session)
    user_id = uuid.uuid4()

    access_token = service.create_access_token(user_id, "manager", "test_admin")


# ── Rate Limiter Tests ───────────────────────────────────────────────────────


def test_in_memory_rate_limiter_allow():
    """Verify rate limiter allows requests under the limit."""
    limiter = InMemoryRateLimiter(rate=5, window_seconds=60)
    ip = "127.0.0.1"

    # Should allow 5 requests immediately
    for _ in range(5):
        assert limiter.is_allowed(ip) is True

    # 6th request should fail
    assert limiter.is_allowed(ip) is False


def test_in_memory_rate_limiter_refill():
    """Verify rate limiter refills tokens over time."""
    limiter = InMemoryRateLimiter(rate=2, window_seconds=1)
    ip = "192.168.1.1"

    assert limiter.is_allowed(ip) is True
    assert limiter.is_allowed(ip) is True
    assert limiter.is_allowed(ip) is False

    with patch("time.monotonic", return_value=__import__("time").monotonic() + 0.5):
        # After 0.5 seconds (half window), 1 token should be refilled
        assert limiter.is_allowed(ip) is True
        assert limiter.is_allowed(ip) is False

        with patch("time.monotonic", return_value=__import__("time").monotonic() + 1.1):
            # After full window, all tokens refilled
            assert limiter.is_allowed(ip) is True
            assert limiter.is_allowed(ip) is True
            assert limiter.is_allowed(ip) is False
