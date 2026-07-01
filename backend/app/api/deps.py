"""Shared FastAPI dependency functions for Aranetra.

Epic 12 adds JWT-based authentication dependencies alongside the existing
database session provider.  All RBAC enforcement goes through these helpers
so that business logic never contains inline auth checks.
"""

from __future__ import annotations

import uuid
from collections.abc import Generator

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.user import User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


# ---------------------------------------------------------------------------
# Database session
# ---------------------------------------------------------------------------


def get_db() -> Generator[Session, None, None]:
    """Provide a request-scoped database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# JWT resolution
# ---------------------------------------------------------------------------


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve a Bearer JWT to a live User ORM object.

    Raises HTTP 401 if the token is absent, malformed, expired, or belongs to
    a disabled user.
    """
    from app.api.services.auth import AuthService

    _unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not credentials:
        raise _unauthorized

    payload = AuthService.decode_access_token(credentials.credentials)
    if not payload:
        raise _unauthorized

    user_id_str: str | None = payload.get("sub")
    if not user_id_str:
        raise _unauthorized

    try:
        user_id = uuid.UUID(user_id_str)
    except ValueError:
        raise _unauthorized

    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user:
        raise _unauthorized

    return user


# ---------------------------------------------------------------------------
# Role-based guards
# ---------------------------------------------------------------------------


def _require_role(allowed: list[UserRole]):
    """Return a FastAPI dependency that enforces role membership."""

    def dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation requires one of the following roles: "
                f"{[r.value for r in allowed]}",
            )
        return current_user

    return dependency


def require_system(user: User = Depends(_require_role([UserRole.system]))) -> User:
    """Allow only the 'system' role (ingestion, poller endpoints)."""
    return user


def require_analyst(
    user: User = Depends(
        _require_role([UserRole.analyst, UserRole.manager, UserRole.system])
    ),
) -> User:
    """Allow analyst, manager, and system roles (read/triage)."""
    return user


def require_manager(user: User = Depends(_require_role([UserRole.manager]))) -> User:
    """Allow only the 'manager' role (high-privilege lifecycle operations)."""
    return user
