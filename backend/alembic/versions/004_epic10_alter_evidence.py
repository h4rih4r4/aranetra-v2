"""Epic 10: Add correlation_status to evidence

Revision ID: 004_epic10_alter_evidence
Revises: 003_epic10_alter_attack_stories
Create Date: 2026-06-19

ADR refs: ADR-011, ADR-012
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '004_epic10_alter_evidence'
down_revision = '003_epic10_alter_attack_stories'
branch_labels = None
depends_on = None


def upgrade():
    # Historical evidence should not be reprocessed
    op.add_column(
        'evidence',
        sa.Column(
            'correlation_status',
            postgresql.ENUM(
                name='correlation_status_enum',
                create_type=False
            ),
            nullable=False,
            server_default='correlated'
        )
    )

    # Explicit backfill for safety
    op.execute("""
    UPDATE evidence
    SET correlation_status = 'correlated'
    WHERE id IN (
        SELECT evidence_id
        FROM story_evidence
    );
    """)

    # New evidence should enter the worker queue
    op.alter_column(
        'evidence',
        'correlation_status',
        server_default='pending'
    )

    op.create_index(
        'idx_evidence_correlation_status',
        'evidence',
        ['correlation_status'],
        postgresql_where=sa.text(
            "correlation_status = 'pending'"
        )
    )


def downgrade():
    op.drop_index(
        'idx_evidence_correlation_status',
        table_name='evidence'
    )

    op.drop_column(
        'evidence',
        'correlation_status'
    )
