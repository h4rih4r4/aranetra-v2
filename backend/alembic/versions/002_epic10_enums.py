"""Epic 10 Phase 1: Create new enum types

Revision ID: 002_epic10_enums
Revises: 001_initial
Create Date: 2026-06-19

ADR refs: ADR-011, ADR-012, ADR-014
"""
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '002_epic10_enums'
down_revision = '001_initial'
branch_labels = None
depends_on = None


def upgrade():
    # ADR-014: Seven-state investigation lifecycle FSM
    postgresql.ENUM(
        'active',
        'investigating',
        'mitigated',
        'false_positive',
        'closed',
        'archived',
        'merged',
        name='investigation_state_enum',
    ).create(op.get_bind())

    # ADR-011: Two-phase worker evidence pipeline status
    postgresql.ENUM(
        'pending',
        'correlated',
        'failed',
        name='correlation_status_enum',
    ).create(op.get_bind())

    # ADR-012: Ownership assignment outcome
    postgresql.ENUM(
        'appended',
        'new_investigation',
        name='ownership_outcome_enum',
    ).create(op.get_bind())

    # ADR-014: Actor type for all audit transition records
    postgresql.ENUM(
        'system',
        'analyst',
        'manager',
        name='actor_type_enum',
    ).create(op.get_bind())


def downgrade():
    # Drop in reverse declaration order; safe only after 003/004/005 are downgraded first.
    for name in (
        'actor_type_enum',
        'ownership_outcome_enum',
        'correlation_status_enum',
        'investigation_state_enum',
    ):
        postgresql.ENUM(name=name).drop(op.get_bind())
