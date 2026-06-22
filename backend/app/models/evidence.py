import uuid
from enum import Enum
from sqlalchemy import Column, String, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB, ENUM, INET
from sqlalchemy.sql import func
from app.models.base import Base


class EvidenceType(str, Enum):
    process = 'process'
    network = 'network'
    auth = 'auth'
    file = 'file'
    registry = 'registry'
    dns = 'dns'

class CorrelationStatus(str, Enum):
    pending = 'pending'
    correlated = 'correlated'
    failed = 'failed'

class Evidence(Base):
    """Structured, decomposed artifact from a raw alert."""
    __tablename__ = 'evidence'

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_alert_id = Column(UUID(as_uuid=True), ForeignKey('alerts.id'), nullable=False)
    type = Column(ENUM(EvidenceType, name='evidence_type_enum', create_type=False), nullable=False)
    timestamp = Column(DateTime(timezone=True), nullable=False)
    
    # Standardized searchable fields
    host_id = Column(String(255))
    user_id = Column(String(255))
    process_name = Column(String(500))
    ip_address = Column(INET)
    file_path = Column(String(1000))
    hash = Column(String(128))
    
    # Remaining evidence-specific data
    data = Column(JSONB, nullable=False, default=dict)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    correlation_status = Column(
        ENUM(
            CorrelationStatus,
            name='correlation_status_enum',
            create_type=False
        ),
        nullable=False,
        default=CorrelationStatus.pending
   )
