"""Epic 12 rate limiting — ADR-014.

Implements a simple in-process token-bucket limiter that is:
  - Thread-safe (threading.Lock).
  - Configurable via constructor arguments (limit, window_seconds).
  - Compatible with FastAPI dependency injection (no global state required).

Usage:
    Add ``Depends(rate_limit_auth_token)`` to POST /auth/token.
    Add ``Depends(rate_limit_investigations_post)`` to POST /investigations/.

The limiters use per-IP keying derived from the request's ``client.host``.
Clients behind a trusted reverse proxy should populate X-Forwarded-For,
but we fall back to ``request.client.host`` to keep dependencies minimal.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from fastapi import HTTPException, Request, status


# ---------------------------------------------------------------------------
# Token-bucket implementation
# ---------------------------------------------------------------------------


@dataclass
class _BucketState:
    tokens: float
    last_refill: float = field(default_factory=time.monotonic)


class InMemoryRateLimiter:
    """Thread-safe, per-key token-bucket rate limiter.

    Args:
        rate: Maximum requests allowed per window.
        window_seconds: Refill window in seconds.
    """

    def __init__(self, rate: int = 5, window_seconds: int = 60) -> None:
        self._rate = rate
        self._window = window_seconds
        self._buckets: dict[str, _BucketState] = {}
        self._lock = threading.Lock()

    def _refill(self, state: _BucketState) -> None:
        """Refill tokens proportionally to elapsed time."""
        now = time.monotonic()
        elapsed = now - state.last_refill
        refill_amount = (elapsed / self._window) * self._rate
        state.tokens = min(self._rate, state.tokens + refill_amount)
        state.last_refill = now

    def is_allowed(self, key: str) -> bool:
        """Return True if the request for *key* is within limits."""
        with self._lock:
            if key not in self._buckets:
                self._buckets[key] = _BucketState(tokens=float(self._rate))
            state = self._buckets[key]
            self._refill(state)
            if state.tokens >= 1.0:
                state.tokens -= 1.0
                return True
            return False


# ---------------------------------------------------------------------------
# Preconfigured limiters (ADR-014 §1 limits)
# ---------------------------------------------------------------------------

#: /auth/token — 5 requests per minute per IP
_auth_limiter = InMemoryRateLimiter(rate=5, window_seconds=60)

#: POST /investigations — 30 requests per minute per IP
_investigations_limiter = InMemoryRateLimiter(rate=30, window_seconds=60)


def _get_client_ip(request: Request) -> str:
    """Extract the real client IP, honouring X-Forwarded-For if present."""
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


def rate_limit_auth_token(request: Request) -> None:
    """FastAPI dependency: enforce 5 req/min per IP on POST /auth/token."""
    ip = _get_client_ip(request)
    if not _auth_limiter.is_allowed(ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please try again later.",
            headers={"Retry-After": "60"},
        )


def rate_limit_investigations_post(request: Request) -> None:
    """FastAPI dependency: enforce 30 req/min per IP on POST /investigations/."""
    ip = _get_client_ip(request)
    if not _investigations_limiter.is_allowed(ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please slow down.",
            headers={"Retry-After": "60"},
        )
