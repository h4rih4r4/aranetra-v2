"""Epic 10: Create ownership and lifecycle audit tables

Revision ID: 005_epic10_audit_tables
Revises: 004_epic10_alter_evidence
Create Date: 2026-06-19

ADR refs: ADR-012, ADR-014
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '005_epic10_audit_tables'
down_revision = '004_epic10_alter_evidence'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'investigation_ownership_assignments',

        sa.Column(
            'assignment_id',
            postgresql.UUID(as_uuid=True),
            primary_key=True
        ),

        sa.Column(
            'evidence_id',
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey('evidence.id', ondelete='RESTRICT'),
            nullable=False
        ),

        sa.Column(
            'story_id',
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey('attack_stories.id', ondelete='RESTRICT'),
            nullable=True
        ),

        sa.Column(
            'assignment_outcome',
            postgresql.ENUM(
                name='ownership_outcome_enum',
                create_type=False
            ),
            nullable=False
        ),

        sa.Column(
            'assigned_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False
        ),

        sa.Column(
            'actor_type',
            postgresql.ENUM(
                name='actor_type_enum',
                create_type=False
            ),
            nullable=False
        ),

        sa.Column(
            'candidate_story_ids',
            postgresql.ARRAY(
                postgresql.UUID(as_uuid=True)
            ),
            nullable=False,
            server_default='{}'
        ),

        sa.Column(
            'hard_match_rules_fired',
            postgresql.ARRAY(sa.String(20)),
            nullable=False,
            server_default='{}'
        ),

        sa.Column(
            'winning_score',
            sa.Integer(),
            nullable=False,
            server_default='0'
        ),

        sa.Column(
            'correlation_window_seconds',
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            'rejection_reason',
            sa.String(100),
            nullable=True
        ),
    )

    op.create_table(
        'investigation_state_transitions',

        sa.Column(
            'id',
            postgresql.UUID(as_uuid=True),
            primary_key=True
        ),

        sa.Column(
            'story_id',
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey('attack_stories.id', ondelete='RESTRICT'),
            nullable=False
        ),

        sa.Column(
            'from_state',
            postgresql.ENUM(
                name='investigation_state_enum',
                create_type=False
            ),
            nullable=False
        ),

        sa.Column(
            'to_state',
            postgresql.ENUM(
                name='investigation_state_enum',
                create_type=False
            ),
            nullable=False
        ),

        sa.Column(
            'transitioned_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False
        ),

        sa.Column(
            'actor_type',
            postgresql.ENUM(
                name='actor_type_enum',
                create_type=False
            ),
            nullable=False
        ),

        sa.Column(
            'actor_id',
            sa.String(255),
            nullable=True
        ),

        sa.Column(
            'reason',
            sa.Text(),
            nullable=True
        ),
    )

    op.create_index(
        'idx_ownership_evidence_id',
        'investigation_ownership_assignments',
        ['evidence_id']
    )

    op.create_index(
        'idx_ownership_story_id',
        'investigation_ownership_assignments',
        ['story_id']
    )

    op.create_index(
        'idx_ownership_assigned_at',
        'investigation_ownership_assignments',
        ['assigned_at']
    )

    op.create_index(
        'idx_state_transitions_story_id',
        'investigation_state_transitions',
        ['story_id']
    )

    op.create_index(
        'idx_state_transitions_transitioned_at',
        'investigation_state_transitions',
        ['transitioned_at']
    )


def downgrade():
    op.drop_index(
        'idx_state_transitions_transitioned_at',
        table_name='investigation_state_transitions'
    )

    op.drop_index(
        'idx_state_transitions_story_id',
        table_name='investigation_state_transitions'
    )

    op.drop_index(
        'idx_ownership_assigned_at',
        table_name='investigation_ownership_assignments'
    )

    op.drop_index(
        'idx_ownership_story_id',
        table_name='investigation_ownership_assignments'
    )

    op.drop_index(
        'idx_ownership_evidence_id',
        table_name='investigation_ownership_assignments'
    )

    op.drop_table('investigation_state_transitions')
    op.drop_table('investigation_ownership_assignments')
