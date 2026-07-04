import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.config import settings
from app.models.user import RefreshToken, User

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")


class AuthService:
    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        if not hashed_password:
            return False
        try:
            return pwd_context.verify(plain_password, hashed_password)
        except Exception:
            return False

    @staticmethod
    def get_password_hash(password: str) -> str:
        return pwd_context.hash(password)

    @staticmethod
    def create_access_token(user_id: uuid.UUID, role: str, username: str) -> str:
        expire = datetime.now(UTC) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        payload = {
            "sub": str(user_id),
            "role": role,
            "username": username,
            "exp": expire,
        }
        return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

    @staticmethod
    def decode_access_token(token: str) -> dict | None:
        try:
            return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        except jwt.PyJWTError:
            return None

    @staticmethod
    def hash_token(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    @classmethod
    def create_refresh_token(cls, db: Session, user_id: uuid.UUID) -> str:
        raw_token = secrets.token_hex(32)
        token_hash = cls.hash_token(raw_token)
        expires_at = datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

        db_token = RefreshToken(
            id=uuid.uuid4(),
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            is_revoked=False,
        )
        db.add(db_token)
        db.flush()
        return raw_token

    @classmethod
    def rotate_refresh_token(cls, db: Session, raw_token: str) -> tuple[str, str] | None:
        """Rotates a refresh token: verifies the old one, marks it revoked, and creates a new one."""
        token_hash = cls.hash_token(raw_token)
        db_token = (
            db.query(RefreshToken)
            .filter(
                RefreshToken.token_hash == token_hash,
                RefreshToken.is_revoked == False,  # noqa: E712
            )
            .first()
        )

        if not db_token:
            return None

        # Check expiration
        now = datetime.now(UTC)
        expires_at = db_token.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at < now:
            db_token.is_revoked = True
            db.flush()
            return None

        # Revoke the old token
        db_token.is_revoked = True
        db.flush()

        # Get user
        user = db.query(User).filter(User.id == db_token.user_id, User.is_active == True).first()  # noqa: E712
        if not user:
            return None

        # Create new tokens
        new_access_token = cls.create_access_token(user.id, user.role.value, user.username)
        new_refresh_token = cls.create_refresh_token(db, user.id)

        return new_access_token, new_refresh_token

    @classmethod
    def revoke_refresh_token(cls, db: Session, raw_token: str) -> bool:
        token_hash = cls.hash_token(raw_token)
        db_token = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
        if db_token:
            db_token.is_revoked = True
            db.flush()
            return True
        return False
