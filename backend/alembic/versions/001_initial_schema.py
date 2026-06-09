"""Initial Schema

Revision ID: 001_initial
Revises: 
Create Date: 2026-06-09 22:30:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '001_initial'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    # 1. Create ENUMs
    evidence_type = postgresql.ENUM('process', 'network', 'auth', 'file', 'registry', 'dns', name='evidence_type_enum')
    evidence_type.create(op.get_bind())

    story_status = postgresql.ENUM('draft', 'reviewing', 'confirmed', 'rejected', 'escalated', 'open', 'investigating', 'contained', 'resolved', name='story_status_enum')
    story_status.create(op.get_bind())

    incident_severity = postgresql.ENUM('critical', 'high', 'medium', 'low', 'informational', name='incident_severity_enum')
    incident_severity.create(op.get_bind())

    # 2. Stub Tables (alerts, incidents)
    op.create_table('alerts',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('raw_data', postgresql.JSONB(astext_type=sa.Text())),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'))
    )

    op.create_table('incidents',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('title', sa.String(length=500)),
        sa.Column('severity', sa.String(length=50)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'))
    )

    # 3. Evidence Table (Task 1.1)
    op.create_table('evidence',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('source_alert_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('alerts.id'), nullable=False),
        sa.Column('type', postgresql.ENUM(name='evidence_type_enum', create_type=False), nullable=False),
        sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('host_id', sa.String(length=255)),
        sa.Column('user_id', sa.String(length=255)),
        sa.Column('process_name', sa.String(length=500)),
        sa.Column('ip_address', postgresql.INET()),
        sa.Column('file_path', sa.String(length=1000)),
        sa.Column('hash', sa.String(length=128)),
        sa.Column('data', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'))
    )
    
    op.create_index('idx_evidence_source_alert_id', 'evidence', ['source_alert_id'])
    op.create_index('idx_evidence_host_id', 'evidence', ['host_id'])
    op.create_index('idx_evidence_user_id', 'evidence', ['user_id'])
    op.create_index('idx_evidence_ip_address', 'evidence', ['ip_address'])
    op.create_index('idx_evidence_hash', 'evidence', ['hash'])
    op.create_index('idx_evidence_timestamp', 'evidence', ['timestamp'])

    # 4. Attack Stories Table (Task 1.2)
    op.create_table('attack_stories',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('title', sa.String(length=500), nullable=False),
        sa.Column('narrative', sa.Text(), nullable=False),
        sa.Column('severity', postgresql.ENUM(name='incident_severity_enum', create_type=False), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=False),
        sa.Column('status', postgresql.ENUM(name='story_status_enum', create_type=False), server_default='draft'),
        sa.Column('incident_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('incidents.id')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'))
    )

    # 5. Story Evidence Table
    op.create_table('story_evidence',
        sa.Column('story_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('attack_stories.id'), primary_key=True),
        sa.Column('evidence_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('evidence.id'), primary_key=True),
        sa.Column('sequence_order', sa.Integer(), nullable=False)
    )

    # 6. Story Mitre Mappings Table
    op.create_table('story_mitre_mappings',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('story_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('attack_stories.id'), nullable=False),
        sa.Column('technique_id', sa.String(length=20), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=False),
        sa.Column('evidence_ids', postgresql.ARRAY(postgresql.UUID(as_uuid=True)), nullable=False)
    )

    # 7. Story Reasoning Table (Task 1.3)
    op.create_table('story_reasoning',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('story_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('attack_stories.id'), nullable=False),
        sa.Column('claim', sa.Text(), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=False),
        sa.Column('supporting_evidence_ids', postgresql.ARRAY(postgresql.UUID(as_uuid=True)), nullable=False)
    )

def downgrade():
    op.drop_index('idx_evidence_timestamp', table_name='evidence')
    op.drop_index('idx_evidence_hash', table_name='evidence')
    op.drop_index('idx_evidence_ip_address', table_name='evidence')
    op.drop_index('idx_evidence_user_id', table_name='evidence')
    op.drop_index('idx_evidence_host_id', table_name='evidence')
    op.drop_index('idx_evidence_source_alert_id', table_name='evidence')

    op.drop_table('story_reasoning')
    op.drop_table('story_mitre_mappings')
    op.drop_table('story_evidence')
    op.drop_table('attack_stories')
    op.drop_table('evidence')
    op.drop_table('incidents')
    op.drop_table('alerts')
    
    postgresql.ENUM(name='incident_severity_enum').drop(op.get_bind())
    postgresql.ENUM(name='story_status_enum').drop(op.get_bind())
    postgresql.ENUM(name='evidence_type_enum').drop(op.get_bind())
