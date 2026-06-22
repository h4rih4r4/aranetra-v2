import uuid

from sqlalchemy import (
    Column,
    String,
    Integer,
    DateTime,
    Text,
    ForeignKey,
)
from sqlalchemy.dialects.postgresql import (
    UUID,
    ARRAY,
    ENUM,
)
from sqlalchemy.sql import func

from app.models.base import Base


class InvestigationOwnershipAssignment(Base):
    __tablename__ = "investigation_ownership_assignments"

    assignment_id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    evidence_id = Column(
        UUID(as_uuid=True),
        ForeignKey("evidence.id", ondelete="RESTRICT"),
        nullable=False,
    )

    story_id = Column(
        UUID(as_uuid=True),
        ForeignKey("attack_stories.id", ondelete="RESTRICT"),
        nullable=True,
    )

    assignment_outcome = Column(
        ENUM(
            name="ownership_outcome_enum",
            create_type=False,
        ),
        nullable=False,
    )

    assigned_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    actor_type = Column(
        ENUM(
            name="actor_type_enum",
            create_type=False,
        ),
        nullable=False,
    )

    candidate_story_ids = Column(
        ARRAY(UUID(as_uuid=True)),
        nullable=False,
        default=list,
    )

    hard_match_rules_fired = Column(
        ARRAY(String(20)),
        nullable=False,
        default=list,
    )

    winning_score = Column(
        Integer,
        nullable=False,
        default=0,
    )

    correlation_window_seconds = Column(
        Integer,
        nullable=False,
    )

    rejection_reason = Column(
        String(100),
        nullable=True,
    )


class InvestigationStateTransition(Base):
    __tablename__ = "investigation_state_transitions"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    story_id = Column(
        UUID(as_uuid=True),
        ForeignKey("attack_stories.id", ondelete="RESTRICT"),
        nullable=False,
    )

    from_state = Column(
        ENUM(
            name="investigation_state_enum",
            create_type=False,
        ),
        nullable=False,
    )

    to_state = Column(
        ENUM(
            name="investigation_state_enum",
            create_type=False,
        ),
        nullable=False,
    )

    transitioned_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    actor_type = Column(
        ENUM(
            name="actor_type_enum",
            create_type=False,
        ),
        nullable=False,
    )

    actor_id = Column(
        String(255),
        nullable=True,
    )

    reason = Column(
        Text,
        nullable=True,
    )
