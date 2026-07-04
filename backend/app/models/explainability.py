import uuid

from sqlalchemy import ARRAY, Column, Float, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.models.base import Base


class StoryReasoning(Base):
    """Explainability layer tracking AI claims against supporting evidence."""

    __tablename__ = "story_reasoning"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    story_id = Column(UUID(as_uuid=True), ForeignKey("attack_stories.id"), nullable=False)
    claim = Column(Text, nullable=False)
    confidence = Column(Float, nullable=False)
    supporting_evidence_ids = Column(ARRAY(UUID(as_uuid=True)), nullable=False)

    story = relationship("AttackStory", back_populates="reasonings")
