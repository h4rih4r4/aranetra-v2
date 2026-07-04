"""Authentication endpoints for Aranetra.

Implements OAuth2 Password Flow (ADR-013):
  POST /auth/token   — Login; issues JWT access token + DB refresh token.
  POST /auth/refresh — Rotates refresh token; issues new pair.
  POST /auth/logout  — Revokes the caller's active refresh token.
  POST /users/       — Create a user (manager only).
  GET  /users/       — List users (manager only).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Form, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_manager
from app.api.rate_limit import rate_limit_auth_token
from app.api.schemas import Token, UserCreate, UserRead, UserUpdate
from app.api.services.auth import AuthService
from app.models.user import User

# ---------------------------------------------------------------------------
# Auth router
# ---------------------------------------------------------------------------

auth_router = APIRouter(prefix="/auth", tags=["auth"])


@auth_router.post("/token", response_model=Token, summary="Login and obtain tokens")
def login(
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
    _rl: None = Depends(rate_limit_auth_token),
) -> Token:
    """Issue a JWT access token and a persisted refresh token.

    Implements the OAuth2 Password Flow as specified in ADR-013.
    Access token expires in 15 minutes; refresh token is valid for 7 days.
    """
    user = (
        db.query(User)
        .filter(
            User.username == username,
            User.is_active == True,  # noqa: E712
        )
        .first()
    )

    if not user or not AuthService.verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = AuthService.create_access_token(user.id, user.role.value, user.username)
    refresh_token = AuthService.create_refresh_token(db, user.id)
    db.commit()

    return Token(
        access_token=access_token,
        token_type="bearer",
        refresh_token=refresh_token,
    )


@auth_router.post("/refresh", response_model=Token, summary="Rotate refresh token")
def refresh_token(
    refresh_token: str = Form(...),
    db: Session = Depends(get_db),
) -> Token:
    """Exchange a valid refresh token for a new token pair.

    The old refresh token is immediately revoked and replaced with a new one.
    Returns HTTP 401 if the token is invalid, expired, or already revoked.
    """
    result = AuthService.rotate_refresh_token(db, refresh_token)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    new_access_token, new_refresh_token = result
    db.commit()

    return Token(
        access_token=new_access_token,
        token_type="bearer",
        refresh_token=new_refresh_token,
    )


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke refresh token")
def logout(
    refresh_token: str = Form(...),
    db: Session = Depends(get_db),
) -> None:
    """Revoke the caller's refresh token, effectively logging them out.

    Returns HTTP 204 regardless of whether the token was found, to avoid
    leaking token presence information.
    """
    AuthService.revoke_refresh_token(db, refresh_token)
    db.commit()


# ---------------------------------------------------------------------------
# Users router
# ---------------------------------------------------------------------------

users_router = APIRouter(prefix="/users", tags=["users"])


@users_router.post(
    "/",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user (manager only)",
)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_manager),
) -> User:
    """Create a new user account.  Only 'manager' role may create users."""
    existing = db.query(User).filter(User.username == payload.username).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{payload.username}' is already taken.",
        )

    hashed = AuthService.get_password_hash(payload.password)
    user = User(
        id=uuid.uuid4(),
        username=payload.username,
        password_hash=hashed,
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@users_router.get(
    "/",
    response_model=list[UserRead],
    summary="List all users (manager only)",
)
def list_users(
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_manager),
) -> list[User]:
    """List all user accounts.  Only 'manager' role may list users."""
    return db.query(User).order_by(User.username).all()


@users_router.patch(
    "/{user_id}",
    response_model=UserRead,
    summary="Update a user (manager only)",
)
def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_manager),
) -> User:
    """Update a user's password, role, or active status (manager only)."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} not found.",
        )

    if payload.password is not None:
        user.password_hash = AuthService.get_password_hash(payload.password)
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active

    db.commit()
    db.refresh(user)
    return user
