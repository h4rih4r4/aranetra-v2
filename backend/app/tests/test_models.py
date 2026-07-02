import os
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models.base import Base
from app.models.evidence import Evidence, EvidenceType
from app.models.attack_story import AttackStory, StoryStatus, IncidentSeverity, StoryEvidence, StoryMitreMapping
from app.models.explainability import StoryReasoning
from app.models.stubs import Alert, Incident
from datetime import datetime, timezone

# Mark all tests in this file as integration tests
pytestmark = pytest.mark.integration

@pytest.fixture(scope="module")
def engine():
    db_url = os.getenv("TEST_DATABASE_URL")
    if not db_url:
        pytest.skip("TEST_DATABASE_URL environment variable is not defined. Skipping database model tests.")
    engine = create_engine(db_url)
    # Note: normally we would call Base.metadata.create_all(engine)
    # but since this relies on ENUMs and ARRAYs specific to Postgres, 
    # it is best to run alembic migrations in CI. For this stub, we just yield the engine.
    yield engine

@pytest.fixture(scope="function")
def session(engine):
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    yield session
    session.rollback()
    session.close()

def test_evidence_creation(session):
    """Test that we can construct an Evidence object."""
    alert = Alert(raw_data={"test": "data"})
    evidence = Evidence(
        source_alert_id=alert.id,
        type=EvidenceType.process,
        timestamp=datetime.now(timezone.utc),
        host_id="host-123",
        process_name="powershell.exe",
        data={"pid": 1234, "ppid": 1000}
    )
    
    assert evidence.host_id == "host-123"
    assert evidence.type == EvidenceType.process
    assert evidence.process_name == "powershell.exe"

def test_attack_story_creation(session):
    """Test that we can construct an AttackStory object."""
    story = AttackStory(
        title="Test Attack Story",
        narrative="The attacker used powershell...",
        severity=IncidentSeverity.high,
        confidence=0.95,
        status=StoryStatus.reviewing
    )
    
    assert story.title == "Test Attack Story"
    assert story.severity == IncidentSeverity.high
    assert story.status == StoryStatus.reviewing

def test_story_reasoning_creation(session):
    """Test the explainability model."""
    reasoning = StoryReasoning(
        claim="Process execution matches T1059.001 based on command line args.",
        confidence=0.88,
        supporting_evidence_ids=[]
    )
    
    assert reasoning.confidence == 0.88
    assert "T1059.001" in reasoning.claim

def test_story_evidence_mapping(session):
    """Test mapping evidence to a story."""
    mapping = StoryEvidence(
        sequence_order=1
    )
    assert mapping.sequence_order == 1

def test_story_mitre_mapping(session):
    """Test mapping MITRE techniques to a story."""
    mitre_mapping = StoryMitreMapping(
        technique_id="T1059.001",
        confidence=0.9,
        evidence_ids=[]
    )
    assert mitre_mapping.technique_id == "T1059.001"
    assert mitre_mapping.confidence == 0.9
