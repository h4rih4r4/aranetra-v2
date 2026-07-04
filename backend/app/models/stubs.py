import uuid

from sqlalchemy import Column, DateTime, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.sql import func

from app.models.base import Base


class Alert(Base):
    """Stub for the legacy/external Alert table."""

    __tablename__ = "alerts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    raw_data = Column(JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Incident(Base):
    """Stub for the legacy/external Incident table."""

    __tablename__ = "incidents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(500))
    severity = Column(String(50))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
