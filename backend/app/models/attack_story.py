import uuid
from enum import Enum
from sqlalchemy import Column, String, Float, Text, DateTime, ForeignKey, Integer, ARRAY, Boolean 
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import relationship
from app.models.base import Base

class StoryStatus(str, Enum):
    draft = 'draft'
    reviewing = 'reviewing'
    confirmed = 'confirmed'
    rejected = 'rejected'
    escalated = 'escalated'
    open = 'open'
    investigating = 'investigating'
    contained = 'contained'
    resolved = 'resolved'

# Reusing a stub enum for incident severity based on earlier plans
class IncidentSeverity(str, Enum):
    critical = 'critical'
    high = 'high'
    medium = 'medium'
    low = 'low'
    informational = 'informational'

class InvestigationState(str, Enum):
    active = 'active'
    investigating = 'investigating'
    mitigated = 'mitigated'
    false_positive = 'false_positive'
    closed = 'closed'
    archived = 'archived'
    merged = 'merged'

class AttackStory(Base):
    """The primary analyst-facing investigation object."""
    __tablename__ = 'attack_stories'

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(500), nullable=False)
    narrative = Column(Text, nullable=False)
    severity = Column(ENUM(IncidentSeverity, name='incident_severity_enum', create_type=False), nullable=False)
    confidence = Column(Float, nullable=False) # 0.0 to 1.0
    status = Column(ENUM(StoryStatus, name='story_status_enum', create_type=False), default=StoryStatus.draft)
    incident_id = Column(UUID(as_uuid=True), ForeignKey('incidents.id'), nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    investigation_state = Column(
        ENUM(
            InvestigationState,
            name='investigation_state_enum',
            create_type=False
        ),
        nullable=False,
        default=InvestigationState.active
    )

    needs_revision = Column(
        Boolean,
        nullable=False,
        default=False
    )

    claimed_by = Column(
        String(255),
        nullable=True
    )

    closed_at = Column(
        DateTime(timezone=True),
        nullable=True
    )
    
    # Relationships
    evidence_mappings = relationship("StoryEvidence", back_populates="story", cascade="all, delete-orphan")
    mitre_mappings = relationship("StoryMitreMapping", back_populates="story", cascade="all, delete-orphan")
    reasonings = relationship("StoryReasoning", back_populates="story", cascade="all, delete-orphan")


class StoryEvidence(Base):
    """Mapping table for timeline evidence sequence."""
    __tablename__ = 'story_evidence'

    story_id = Column(UUID(as_uuid=True), ForeignKey('attack_stories.id'), primary_key=True)
    evidence_id = Column(UUID(as_uuid=True), ForeignKey('evidence.id'), primary_key=True)
    sequence_order = Column(Integer, nullable=False)

    story = relationship("AttackStory", back_populates="evidence_mappings")


class StoryMitreMapping(Base):
    """Validated MITRE techniques mapped to the story."""
    __tablename__ = 'story_mitre_mappings'

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    story_id = Column(UUID(as_uuid=True), ForeignKey('attack_stories.id'), nullable=False)
    technique_id = Column(String(20), nullable=False) # e.g. T1059.001
    confidence = Column(Float, nullable=False)
    evidence_ids = Column(ARRAY(UUID(as_uuid=True)), nullable=False) # Provenance
    
    story = relationship("AttackStory", back_populates="mitre_mappings")
