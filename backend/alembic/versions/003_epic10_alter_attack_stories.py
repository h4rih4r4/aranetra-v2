"""Epic 10: Add lifecycle columns and trigger to attack_stories

Revision ID: 003_epic10_alter_attack_stories
Revises: 002_epic10_enums
Create Date: 2026-06-19

ADR refs: ADR-011, ADR-012, ADR-014
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '003_epic10_alter_attack_stories'
down_revision = '002_epic10_enums'
branch_labels = None
depends_on = None


def upgrade():
    # ADR-014: Investigation lifecycle state
    op.add_column(
        'attack_stories',
        sa.Column(
            'investigation_state',
            postgresql.ENUM(
                name='investigation_state_enum',
                create_type=False
            ),
            nullable=False,
            server_default='active'
        )
    )

    # ADR-011: Recovery flag for failed narrative generation
    op.add_column(
        'attack_stories',
        sa.Column(
            'needs_revision',
            sa.Boolean(),
            nullable=False,
            server_default=sa.text('FALSE')
        )
    )

    # ADR-014: Investigation ownership
    op.add_column(
        'attack_stories',
        sa.Column(
            'claimed_by',
            sa.String(length=255),
            nullable=True
        )
    )

    # ADR-014: Closure tracking
    op.add_column(
        'attack_stories',
        sa.Column(
            'closed_at',
            sa.DateTime(timezone=True),
            nullable=True
        )
    )

    # Keep updated_at accurate even for direct SQL updates
    op.execute("""
    CREATE OR REPLACE FUNCTION set_updated_at()
    RETURNS TRIGGER AS $$
    BEGIN
        NEW.updated_at = now();
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;
    """)

    op.execute("""
    CREATE TRIGGER attack_stories_set_updated_at
    BEFORE UPDATE ON attack_stories
    FOR EACH ROW
    EXECUTE FUNCTION set_updated_at();
    """)

    # ADR-011 recovery scan optimization
    op.create_index(
        'idx_attack_stories_needs_revision',
        'attack_stories',
        ['needs_revision'],
        postgresql_where=sa.text('needs_revision = TRUE')
    )

    # ADR-012 candidate discovery optimization
    op.create_index(
        'idx_attack_stories_investigation_state_updated_at',
        'attack_stories',
        ['investigation_state', 'updated_at']
    )


def downgrade():
    op.drop_index(
        'idx_attack_stories_investigation_state_updated_at',
        table_name='attack_stories'
    )

    op.drop_index(
        'idx_attack_stories_needs_revision',
        table_name='attack_stories'
    )

    op.execute("""
    DROP TRIGGER IF EXISTS attack_stories_set_updated_at
    ON attack_stories;
    """)

    op.execute("""
    DROP FUNCTION IF EXISTS set_updated_at();
    """)

    op.drop_column('attack_stories', 'closed_at')
    op.drop_column('attack_stories', 'claimed_by')
    op.drop_column('attack_stories', 'needs_revision')
    op.drop_column('attack_stories', 'investigation_state')
