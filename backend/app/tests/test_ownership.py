import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
import pytest

from app.models.attack_story import AttackStory, InvestigationState
from app.models.evidence import Evidence, EvidenceType
from app.engine.investigation.ownership.candidate_discovery import CandidateDiscovery
from app.engine.investigation.ownership.hard_match import HardMatchEvaluator
from app.engine.investigation.ownership.scoring import ScoringEngine
from app.engine.investigation.ownership.engine import OwnershipEngine
from app.engine.investigation.ownership.types import CandidateStory, OwnershipDecision
from app.schemas.correlation import EvidenceCluster, EvidenceItem, CorrelationType


@pytest.fixture
def mock_session():
    return MagicMock()


def make_cluster(
    host_id=None,
    user_id=None,
    ip_address=None,
    hash=None,
    type=EvidenceType.process,
    data=None,
) -> EvidenceCluster:
    item = EvidenceItem(
        source_alert_id=uuid.uuid4(),
        type=type,
        timestamp=datetime.now(timezone.utc),
        host_id=host_id,
        user_id=user_id,
        ip_address=ip_address,
        hash=hash,
        data=data or {},
    )
    return EvidenceCluster.create(
        correlation_type=CorrelationType.HOST,
        correlation_key=host_id or "key",
        items=[item],
    )


def test_candidate_discovery_success(mock_session):
    """Test candidate discovery retrieves matching investigations."""
    discovery = CandidateDiscovery(correlation_window_hours=2)
    cluster = make_cluster(
        host_id="host-123",
        user_id="user-456",
        ip_address="192.168.1.100",
        hash="abcdef123456",
    )

    story = AttackStory(
        id=uuid.uuid4(),
        title="Test Story",
        investigation_state=InvestigationState.active,
        updated_at=datetime.now(timezone.utc),
    )

    # Setup session query mock to return our story
    query_mock = MagicMock()
    mock_session.query.return_value = query_mock
    query_mock.join.return_value = query_mock
    query_mock.filter.return_value = query_mock
    query_mock.distinct.return_value = query_mock
    query_mock.all.return_value = [story]

    results = discovery.discover(cluster, mock_session)
    assert len(results) == 1
    assert results[0].id == story.id


def test_candidate_discovery_no_dimensions(mock_session):
    """Test candidate discovery returns empty when evidence has no dimensions."""
    discovery = CandidateDiscovery(correlation_window_hours=2)
    cluster = make_cluster(
        host_id=None,
        user_id=None,
        ip_address=None,
        hash=None,
    )

    results = discovery.discover(cluster, mock_session)
    assert results == []


def test_hard_match_hm01_hash(mock_session):
    """Test HM-01 IOC match on file hash."""
    evaluator = HardMatchEvaluator()
    story = AttackStory(id=uuid.uuid4(), title="Test Story")
    cluster = make_cluster(type=EvidenceType.process, hash="matching-hash")
    existing = Evidence(type=EvidenceType.process, hash="matching-hash")

    query_mock = MagicMock()
    mock_session.query.return_value = query_mock
    query_mock.join.return_value = query_mock
    query_mock.filter.return_value = query_mock
    query_mock.order_by.return_value = query_mock
    query_mock.all.return_value = [existing]

    results = evaluator.evaluate([story], cluster, mock_session)
    assert len(results) == 1
    assert results[0].story.id == story.id
    assert "HM-01:hash" in results[0].hard_match_rules


def test_hard_match_hm01_ip(mock_session):
    """Test HM-01 IOC match on IP address."""
    evaluator = HardMatchEvaluator()
    story = AttackStory(id=uuid.uuid4(), title="Test Story")
    cluster = make_cluster(type=EvidenceType.network, ip_address="8.8.8.8")
    existing = Evidence(type=EvidenceType.network, ip_address="8.8.8.8")

    query_mock = MagicMock()
    mock_session.query.return_value = query_mock
    query_mock.join.return_value = query_mock
    query_mock.filter.return_value = query_mock
    query_mock.order_by.return_value = query_mock
    query_mock.all.return_value = [existing]

    results = evaluator.evaluate([story], cluster, mock_session)
    assert len(results) == 1
    assert results[0].story.id == story.id
    assert "HM-01:ip" in results[0].hard_match_rules


def test_hard_match_hm02_chain(mock_session):
    """Test HM-02 Attack Chain progression on same host."""
    evaluator = HardMatchEvaluator()
    story = AttackStory(id=uuid.uuid4(), title="Test Story")
    cluster = make_cluster(type=EvidenceType.network, host_id="host-123")
    existing = Evidence(type=EvidenceType.process, host_id="host-123")

    query_mock = MagicMock()
    mock_session.query.return_value = query_mock
    query_mock.join.return_value = query_mock
    query_mock.filter.return_value = query_mock
    query_mock.order_by.return_value = query_mock
    query_mock.all.return_value = [existing]

    results = evaluator.evaluate([story], cluster, mock_session)
    assert len(results) == 1
    assert "HM-02" in results[0].hard_match_rules


def test_hard_match_hm02_different_host(mock_session):
    """Test HM-02 does not fire if host_ids differ."""
    evaluator = HardMatchEvaluator()
    story = AttackStory(id=uuid.uuid4(), title="Test Story")
    cluster = make_cluster(type=EvidenceType.network, host_id="host-abc")
    existing = Evidence(type=EvidenceType.process, host_id="host-xyz")

    query_mock = MagicMock()
    mock_session.query.return_value = query_mock
    query_mock.join.return_value = query_mock
    query_mock.filter.return_value = query_mock
    query_mock.order_by.return_value = query_mock
    query_mock.all.return_value = [existing]

    results = evaluator.evaluate([story], cluster, mock_session)
    assert len(results) == 0


def test_hard_match_hm03_lineage(mock_session):
    """Test HM-03 process lineage match."""
    evaluator = HardMatchEvaluator()
    story = AttackStory(id=uuid.uuid4(), title="Test Story")
    cluster = make_cluster(
        type=EvidenceType.process,
        data={"parent_process": "cmd.exe"},
    )
    existing = Evidence(
        type=EvidenceType.process,
        data={"image": "cmd.exe", "command_line": "cmd.exe /c whoami"},
    )

    query_mock = MagicMock()
    mock_session.query.return_value = query_mock
    query_mock.join.return_value = query_mock
    query_mock.filter.return_value = query_mock
    query_mock.order_by.return_value = query_mock
    query_mock.all.return_value = [existing]

    results = evaluator.evaluate([story], cluster, mock_session)
    assert len(results) == 1
    assert "HM-03" in results[0].hard_match_rules


def test_scoring_engine_hybrid_score(mock_session):
    """Test scoring calculation including hard matches and dimensions."""
    scorer = ScoringEngine()
    cluster = make_cluster(user_id="alice", host_id="host-1")

    story_a = AttackStory(id=uuid.uuid4(), updated_at=datetime.now(timezone.utc))
    candidate_a = CandidateStory(story=story_a, hard_match_rules=["HM-02"])

    existing_evidence = Evidence(user_id="alice", host_id="host-1")

    query_mock = MagicMock()
    mock_session.query.return_value = query_mock
    query_mock.join.return_value = query_mock
    query_mock.filter.return_value = query_mock
    query_mock.all.return_value = [existing_evidence]

    winner = scorer.score_candidates([candidate_a], cluster, mock_session)
    assert winner is not None
    # HM-02 (30) + Same User (10) + Same Host (10) = 50
    assert winner.score == 50


def test_scoring_engine_tie_break(mock_session):
    """Test tie breaking logic by updated_at and UUID."""
    scorer = ScoringEngine()
    cluster = make_cluster(user_id="alice", host_id="host-1")

    now = datetime.now(timezone.utc)
    story_older = AttackStory(id=uuid.UUID("11111111-1111-1111-1111-111111111111"), updated_at=now - timedelta(minutes=5))
    story_newer = AttackStory(id=uuid.UUID("22222222-2222-2222-2222-222222222222"), updated_at=now)

    candidate_older = CandidateStory(story=story_older, hard_match_rules=["HM-02"])
    candidate_newer = CandidateStory(story=story_newer, hard_match_rules=["HM-02"])

    existing_evidence = Evidence(user_id="alice", host_id="host-1")

    query_mock = MagicMock()
    mock_session.query.return_value = query_mock
    query_mock.join.return_value = query_mock
    query_mock.filter.return_value = query_mock
    query_mock.all.return_value = [existing_evidence]

    winner = scorer.score_candidates([candidate_older, candidate_newer], cluster, mock_session)
    assert winner is not None
    # Both score 50. Newer updated_at should win.
    assert winner.story.id == story_newer.id

    # Test sub-second UUID tie break (same updated_at)
    story_uuid_a = AttackStory(id=uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"), updated_at=now)
    story_uuid_b = AttackStory(id=uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"), updated_at=now)

    cand_a = CandidateStory(story=story_uuid_a, hard_match_rules=["HM-02"])
    cand_b = CandidateStory(story=story_uuid_b, hard_match_rules=["HM-02"])

    winner_uuid = scorer.score_candidates([cand_b, cand_a], cluster, mock_session)
    assert winner_uuid is not None
    # Lexicographically smaller UUID wins (aaaaaaaa < bbbbbbbb)
    assert winner_uuid.story.id == story_uuid_a.id


def test_ownership_engine_outcome_appended(mock_session):
    """Test full OwnershipEngine orchestration leading to appended outcome."""
    engine = OwnershipEngine()
    cluster = make_cluster(
        host_id="host-1",
        user_id="alice",
        type=EvidenceType.network,
        ip_address="8.8.8.8",
    )

    story = AttackStory(
        id=uuid.uuid4(),
        title="Test Story",
        investigation_state=InvestigationState.active,
        updated_at=datetime.now(timezone.utc),
    )

    with patch.object(CandidateDiscovery, "discover", return_value=[story]), \
         patch.object(HardMatchEvaluator, "evaluate", return_value=[CandidateStory(story=story, hard_match_rules=["HM-01:ip"])]), \
         patch.object(ScoringEngine, "score_candidates", return_value=CandidateStory(story=story, score=60, hard_match_rules=["HM-01:ip"])):

        # Mock the Broad candidate query in determine_ownership
        mock_active_stories_query = MagicMock()
        mock_active_stories_query.filter.return_value.filter.return_value.all.return_value = [(story.id,)]
        mock_session.query.return_value = mock_active_stories_query

        decision = engine.determine_ownership(cluster, mock_session)
        assert decision.outcome == "appended"
        assert decision.winning_story_id == story.id
        assert decision.winning_score == 60
        assert decision.hard_match_rules_fired == ["HM-01"]
        assert decision.rejection_reason is None


def test_ownership_engine_outcome_new_investigation(mock_session):
    """Test OwnershipEngine returns new_investigation when no candidates are found."""
    engine = OwnershipEngine()
    cluster = make_cluster(host_id="host-1")

    with patch.object(CandidateDiscovery, "discover", return_value=[]), \
         patch.object(OwnershipEngine, "_determine_rejection_reason", return_value="no_hard_match"):

        # Mock broad query to return empty list
        mock_active_stories_query = MagicMock()
        mock_active_stories_query.filter.return_value.filter.return_value.all.return_value = []
        mock_session.query.return_value = mock_active_stories_query

        decision = engine.determine_ownership(cluster, mock_session)
        assert decision.outcome == "new_investigation"
        assert decision.winning_story_id is None
        assert decision.winning_score == 0
        assert decision.hard_match_rules_fired == []
        assert decision.rejection_reason == "no_hard_match"
