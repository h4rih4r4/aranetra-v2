"""Tests for the Epic 5 AI Narrative Engine.

Unit tests (no DB required) run unconditionally.
Integration tests require a live PostgreSQL instance and are marked
@pytest.mark.integration — they are skipped in standard CI unless
the integration marker is explicitly selected.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List
from unittest.mock import MagicMock, call

import pytest

from app.engine.investigation.narrative.client import RuleBasedAIClient
from app.engine.investigation.narrative.engine import NarrativeEngine
from app.engine.investigation.narrative.persister import StoryPersister
from app.engine.investigation.narrative.validator import NarrativeValidator
from app.models.attack_story import AttackStory, StoryEvidence, StoryStatus, IncidentSeverity
from app.models.explainability import StoryReasoning
from app.models.evidence import EvidenceType, Evidence
from app.schemas.narrative import ClaimResult, NarrativeResult
from app.schemas.timeline import InvestigationTimelineSchema, TimelineEntrySchema

NOW = datetime.now(timezone.utc)
ALERT_A = uuid.uuid4()


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _timeline_entry(
    evidence_id: uuid.UUID | None = None,
    source_alert_id: uuid.UUID | None = None,
    sequence_order: int = 1,
    cluster_ids: List[str] | None = None,
    ev_type: EvidenceType = EvidenceType.process,
) -> TimelineEntrySchema:
    return TimelineEntrySchema(
        sequence_order=sequence_order,
        evidence_id=evidence_id or uuid.uuid4(),
        source_alert_id=source_alert_id or ALERT_A,
        timestamp=NOW,
        type=ev_type,
        host_id="host-1",
        user_id="user1",
        cluster_ids=cluster_ids if cluster_ids is not None else ["cluster-1"],
        data={},
    )


def _timeline(entries: List[TimelineEntrySchema]) -> InvestigationTimelineSchema:
    return InvestigationTimelineSchema(
        entry_count=len(entries),
        entries=entries,
    )


def _claim(
    claim_str: str = "A claim",
    confidence: float = 0.8,
    supporting_evidence_ids: List[uuid.UUID] | None = None,
) -> ClaimResult:
    return ClaimResult(
        claim=claim_str,
        confidence=confidence,
        supporting_evidence_ids=supporting_evidence_ids or [uuid.uuid4()],
    )


def _narrative_result(
    title: str = "Title",
    narrative: str = "Narrative text",
    severity: IncidentSeverity = IncidentSeverity.high,
    confidence: float = 0.8,
    claims: List[ClaimResult] | None = None,
) -> NarrativeResult:
    return NarrativeResult(
        title=title,
        narrative=narrative,
        severity=severity,
        confidence=confidence,
        claims=claims or [_claim()],
    )


# ---------------------------------------------------------------------------
# NarrativeValidator — unit tests
# ---------------------------------------------------------------------------


class TestNarrativeValidator:
    def setup_method(self):
        self.validator = NarrativeValidator()

    def test_narrative_validator_rejects_empty_claim(self):
        """Validator rejects a claim with empty text.

        Since ClaimResult enforces min_length=1 at schema level, we bypass
        Pydantic validation to test the validator's own guard.
        """
        ev_id = uuid.uuid4()
        timeline = _timeline([_timeline_entry(evidence_id=ev_id)])
        result = _narrative_result(claims=[_claim(supporting_evidence_ids=[ev_id])])
        # Bypass Pydantic to inject an empty claim
        result.claims[0].claim = ""
        with pytest.raises(ValueError, match="non-empty"):
            self.validator.validate(result, timeline)

    def test_narrative_validator_rejects_unknown_evidence_id(self):
        ev_id = uuid.uuid4()
        unknown_id = uuid.uuid4()
        timeline = _timeline([_timeline_entry(evidence_id=ev_id)])
        result = _narrative_result(claims=[_claim(supporting_evidence_ids=[unknown_id])])
        with pytest.raises(ValueError, match="does not exist in the timeline"):
            self.validator.validate(result, timeline)

    def test_narrative_validator_rejects_invalid_severity(self):
        ev_id = uuid.uuid4()
        timeline = _timeline([_timeline_entry(evidence_id=ev_id)])
        result = _narrative_result(claims=[_claim(supporting_evidence_ids=[ev_id])])
        # Bypass Pydantic's enum enforcement to test the validator guard
        result.severity = "invalid_severity"  # type: ignore
        with pytest.raises(ValueError, match="Severity"):
            self.validator.validate(result, timeline)

    def test_narrative_validator_rejects_confidence_out_of_range(self):
        """Validator rejects overall confidence outside [0.0, 1.0].

        NarrativeResult enforces ge=0.0, le=1.0 at schema level. We bypass
        Pydantic to test the validator's own guard.
        """
        ev_id = uuid.uuid4()
        timeline = _timeline([_timeline_entry(evidence_id=ev_id)])
        result = _narrative_result(
            confidence=0.8,
            claims=[_claim(supporting_evidence_ids=[ev_id])],
        )
        # Bypass Pydantic to inject out-of-range confidence
        result.confidence = 1.5
        with pytest.raises(ValueError, match="confidence"):
            self.validator.validate(result, timeline)

        # Also test claim-level confidence
        result2 = _narrative_result(
            confidence=0.8,
            claims=[_claim(supporting_evidence_ids=[ev_id])],
        )
        result2.claims[0].confidence = -0.1
        with pytest.raises(ValueError, match="confidence"):
            self.validator.validate(result2, timeline)

    def test_narrative_validator_rejects_empty_claims_list(self):
        """Validator rejects an empty claims list.

        NarrativeResult enforces min_length=1 at schema level. We bypass
        Pydantic to test the validator's own guard.
        """
        timeline = _timeline([_timeline_entry()])
        result = _narrative_result()
        # Bypass Pydantic to inject empty claims list
        result.claims = []
        with pytest.raises(ValueError, match="claims list must not be empty"):
            self.validator.validate(result, timeline)

    def test_narrative_validator_rejects_empty_supporting_ids(self):
        """Validator rejects a claim with no supporting evidence IDs.

        ClaimResult enforces min_length=1 at schema level. We bypass
        Pydantic to test the validator's own guard.
        """
        ev_id = uuid.uuid4()
        timeline = _timeline([_timeline_entry(evidence_id=ev_id)])
        result = _narrative_result(claims=[_claim(supporting_evidence_ids=[ev_id])])
        # Bypass Pydantic to inject empty supporting_evidence_ids
        result.claims[0].supporting_evidence_ids = []
        with pytest.raises(ValueError, match="must not be empty"):
            self.validator.validate(result, timeline)

    def test_narrative_validator_passes_valid_result(self):
        ev_id = uuid.uuid4()
        timeline = _timeline([_timeline_entry(evidence_id=ev_id)])
        result = _narrative_result(claims=[_claim(supporting_evidence_ids=[ev_id])])
        # Should not raise
        self.validator.validate(result, timeline)


# ---------------------------------------------------------------------------
# RuleBasedAIClient — unit tests
# ---------------------------------------------------------------------------


class TestRuleBasedAIClient:
    def setup_method(self):
        self.client = RuleBasedAIClient()

    def test_rule_based_client_deterministic(self):
        entry = _timeline_entry()
        timeline = _timeline([entry])
        result1 = self.client.generate(timeline)
        result2 = self.client.generate(timeline)
        assert result1.model_dump() == result2.model_dump()

    def test_rule_based_client_attack_chain_grouping(self):
        """Entries sharing a cluster_id produce a single multi-evidence claim."""
        ev1 = _timeline_entry(cluster_ids=["chain1"], ev_type=EvidenceType.process)
        ev2 = _timeline_entry(cluster_ids=["chain1"], ev_type=EvidenceType.network)
        timeline = _timeline([ev1, ev2])
        result = self.client.generate(timeline)
        # Should produce exactly one multi-evidence claim for the chain
        chain_claims = [
            c for c in result.claims
            if len(c.supporting_evidence_ids) > 1
        ]
        assert len(chain_claims) == 1
        assert ev1.evidence_id in chain_claims[0].supporting_evidence_ids
        assert ev2.evidence_id in chain_claims[0].supporting_evidence_ids

    def test_rule_based_client_single_evidence_fallback(self):
        """Entries with unique cluster_ids produce individual single-evidence claims."""
        ev1 = _timeline_entry(cluster_ids=["unique-a"], ev_type=EvidenceType.file)
        ev2 = _timeline_entry(cluster_ids=["unique-b"], ev_type=EvidenceType.registry)
        timeline = _timeline([ev1, ev2])
        result = self.client.generate(timeline)
        # Each entry is alone in its cluster, so each gets its own claim
        assert len(result.claims) == 2
        for claim in result.claims:
            assert len(claim.supporting_evidence_ids) == 1

    def test_rule_based_client_empty_timeline(self):
        with pytest.raises(ValueError):
            self.client.generate(_timeline([]))


# ---------------------------------------------------------------------------
# StoryPersister — unit tests (mock session)
# ---------------------------------------------------------------------------


class TestStoryPersisterUnit:
    def setup_method(self):
        self.persister = StoryPersister()

    def _mock_session(self) -> MagicMock:
        session = MagicMock()
        added: list = []

        def fake_add(instance):
            if hasattr(instance, "id") and instance.id is None:
                instance.id = uuid.uuid4()
            added.append(instance)

        session.add.side_effect = fake_add
        return session

    def test_story_persister_creates_draft_status(self):
        ev_id = uuid.uuid4()
        timeline = _timeline([_timeline_entry(evidence_id=ev_id)])
        result = _narrative_result(claims=[_claim(supporting_evidence_ids=[ev_id])])
        session = self._mock_session()
        story = self.persister.persist(result, timeline, session)
        assert story.status == StoryStatus.draft

    def test_story_persister_duplicate_evidence_guard(self):
        ev_id = uuid.uuid4()
        timeline = _timeline([
            _timeline_entry(evidence_id=ev_id),
            _timeline_entry(evidence_id=ev_id),
        ])
        result = _narrative_result(claims=[_claim(supporting_evidence_ids=[ev_id])])
        session = self._mock_session()
        with pytest.raises(ValueError, match="Duplicate evidence_id"):
            self.persister.persist(result, timeline, session)
        session.add.assert_not_called()

    def test_story_persister_story_evidence_sequence_order(self):
        ev_id = uuid.uuid4()
        timeline = _timeline([_timeline_entry(evidence_id=ev_id, sequence_order=5)])
        result = _narrative_result(claims=[_claim(supporting_evidence_ids=[ev_id])])
        session = self._mock_session()
        self.persister.persist(result, timeline, session)
        added = session.add.call_args_list
        story_ev_found = False
        for call_args in added:
            obj = call_args[0][0]
            if isinstance(obj, StoryEvidence):
                assert obj.sequence_order == 5
                assert obj.evidence_id == ev_id
                story_ev_found = True
        assert story_ev_found

    def test_story_persister_reasoning_evidence_ids_subset_of_timeline(self):
        ev_id = uuid.uuid4()
        timeline = _timeline([_timeline_entry(evidence_id=ev_id)])
        result = _narrative_result(claims=[_claim(supporting_evidence_ids=[ev_id])])
        session = self._mock_session()
        self.persister.persist(result, timeline, session)
        added = session.add.call_args_list
        reasoning_found = False
        for call_args in added:
            obj = call_args[0][0]
            if isinstance(obj, StoryReasoning):
                assert ev_id in obj.supporting_evidence_ids
                reasoning_found = True
        assert reasoning_found

    def test_story_persister_does_not_write_mitre_mappings(self):
        ev_id = uuid.uuid4()
        timeline = _timeline([_timeline_entry(evidence_id=ev_id)])
        result = _narrative_result(claims=[_claim(supporting_evidence_ids=[ev_id])])
        session = self._mock_session()
        self.persister.persist(result, timeline, session)
        added = session.add.call_args_list
        for call_args in added:
            obj = call_args[0][0]
            assert type(obj).__name__ != "StoryMitreMapping"


# ---------------------------------------------------------------------------
# NarrativeEngine — unit tests (mock dependencies)
# ---------------------------------------------------------------------------


class TestNarrativeEngineUnit:
    def setup_method(self):
        self.mock_client = MagicMock()
        self.mock_validator = MagicMock()
        self.mock_persister = MagicMock()
        self.engine = NarrativeEngine(
            ai_client=self.mock_client,
            validator=self.mock_validator,
            persister=self.mock_persister,
        )

    def test_narrative_engine_two_phase_order(self):
        """generate() → validate() → persist() in strict sequence."""
        timeline = _timeline([_timeline_entry()])
        session = MagicMock()
        result_mock = MagicMock()
        story_mock = MagicMock()

        self.mock_client.generate.return_value = result_mock
        self.mock_persister.persist.return_value = story_mock

        manager = MagicMock()
        manager.attach_mock(self.mock_client.generate, "generate")
        manager.attach_mock(self.mock_validator.validate, "validate")
        manager.attach_mock(self.mock_persister.persist, "persist")

        self.engine.build(timeline, session)

        expected_calls = [
            call.generate(timeline),
            call.validate(result_mock, timeline),
            call.persist(result_mock, timeline, session),
        ]
        assert manager.mock_calls == expected_calls

    def test_narrative_engine_propagates_client_error(self):
        self.mock_client.generate.side_effect = ValueError("Client error")
        with pytest.raises(ValueError, match="Client error"):
            self.engine.build(_timeline([_timeline_entry()]), MagicMock())
        self.mock_validator.validate.assert_not_called()
        self.mock_persister.persist.assert_not_called()

    def test_narrative_engine_propagates_validator_error(self):
        self.mock_validator.validate.side_effect = ValueError("Validator error")
        with pytest.raises(ValueError, match="Validator error"):
            self.engine.build(_timeline([_timeline_entry()]), MagicMock())
        self.mock_persister.persist.assert_not_called()

    def test_narrative_engine_returns_story(self):
        story_mock = MagicMock()
        self.mock_persister.persist.return_value = story_mock
        res = self.engine.build(_timeline([_timeline_entry()]), MagicMock())
        assert res == story_mock

    def test_narrative_engine_raises_on_empty_timeline(self):
        self.mock_client.generate.side_effect = ValueError("empty timeline")
        with pytest.raises(ValueError):
            self.engine.build(_timeline([]), MagicMock())


# ---------------------------------------------------------------------------
# Integration tests — PostgreSQL required
# ---------------------------------------------------------------------------


@pytest.mark.integration
class TestNarrativeEngineIntegration:
    """These tests require a live PostgreSQL instance.

    Run with: pytest -m integration
    They are skipped in standard CI unless the integration marker is selected.
    """

    @pytest.fixture(autouse=True)
    def db_session(self):
        """Provide a real SQLAlchemy session, rolled back after each test."""
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        TEST_DATABASE_URL = "postgresql://localhost/test_db"
        engine = create_engine(TEST_DATABASE_URL)
        SessionLocal = sessionmaker(bind=engine)
        session = SessionLocal()
        yield session
        session.rollback()
        session.close()

    def _setup_evidence(self, db_session) -> InvestigationTimelineSchema:
        """Insert a single evidence row and return a matching timeline."""
        from app.engine.investigation.timeline.persister import EvidencePersister
        from app.schemas.correlation import CorrelationType, EvidenceCluster, EvidenceItem

        alert_id = uuid.uuid4()
        ev_dict = {
            "source_alert_id": alert_id,
            "type": EvidenceType.process,
            "timestamp": NOW,
            "host_id": "host-1",
            "user_id": "user-1",
            "process_name": "cmd.exe",
            "ip_address": None,
            "file_path": None,
            "hash": None,
            "data": {},
        }
        cluster = EvidenceCluster.create(CorrelationType.HOST, "host-1", [EvidenceItem(**ev_dict)])
        persister = EvidencePersister()
        results = persister.persist([cluster], db_session)
        db_session.flush()

        entry = TimelineEntrySchema(
            sequence_order=1,
            evidence_id=results[0].evidence_id,
            source_alert_id=alert_id,
            timestamp=NOW,
            type=EvidenceType.process,
            host_id="host-1",
            user_id="user-1",
            cluster_ids=[cluster.cluster_id],
            data={},
        )
        return InvestigationTimelineSchema(entry_count=1, entries=[entry])

    def test_attack_story_persisted_with_correct_fields(self, db_session):
        timeline = self._setup_evidence(db_session)
        engine = NarrativeEngine()
        story = engine.build(timeline, db_session)
        db_session.commit()

        assert story.id is not None
        assert story.status == StoryStatus.draft
        assert story.severity is not None
        assert story.confidence is not None

    def test_story_evidence_rows_match_timeline_entries(self, db_session):
        timeline = self._setup_evidence(db_session)
        engine = NarrativeEngine()
        story = engine.build(timeline, db_session)
        db_session.commit()

        ev_rows = db_session.query(StoryEvidence).filter_by(story_id=story.id).all()
        assert len(ev_rows) == 1
        assert ev_rows[0].evidence_id == timeline.entries[0].evidence_id
        assert ev_rows[0].sequence_order == timeline.entries[0].sequence_order

    def test_story_reasoning_rows_created(self, db_session):
        timeline = self._setup_evidence(db_session)
        engine = NarrativeEngine()
        story = engine.build(timeline, db_session)
        db_session.commit()

        reasoning_rows = db_session.query(StoryReasoning).filter_by(story_id=story.id).all()
        assert len(reasoning_rows) >= 1
        assert len(reasoning_rows[0].supporting_evidence_ids) > 0

    def test_no_mitre_mappings_created(self, db_session):
        from app.models.attack_story import StoryMitreMapping

        timeline = self._setup_evidence(db_session)
        engine = NarrativeEngine()
        story = engine.build(timeline, db_session)
        db_session.commit()

        mitre_rows = db_session.query(StoryMitreMapping).filter_by(story_id=story.id).all()
        assert len(mitre_rows) == 0

    def test_rollback_on_validator_failure(self, db_session):
        timeline = self._setup_evidence(db_session)
        engine = NarrativeEngine()
        engine._validator = MagicMock()
        engine._validator.validate.side_effect = ValueError("Mock validation fail")

        with pytest.raises(ValueError):
            engine.build(timeline, db_session)

        db_session.rollback()

        stories = db_session.query(AttackStory).count()
        assert stories == 0

    def test_full_rollback_single_transaction(self, db_session):
        """After BOTH evidence and story rows are flushed,
        an exception before commit causes atomic rollback of everything.

        Uses FailingStoryPersister: runs the real StoryPersister.persist()
        to completion (both flushes), then raises RuntimeError. This verifies
        the ADR-007 single-transaction atomicity guarantee.
        """
        # Step 1: Set up evidence (FLUSH 1 by EvidencePersister)
        timeline = self._setup_evidence(db_session)
        evidence_id = timeline.entries[0].evidence_id
        assert db_session.get(Evidence, evidence_id) is not None

        # Step 2: Define FailingStoryPersister — calls real persist, then raises
        class FailingStoryPersister(StoryPersister):
            @staticmethod
            def persist(result, timeline, session):
                story = StoryPersister.persist(result, timeline, session)
                # Both StoryPersister flushes completed. Raise to simulate
                # failure before the caller commits.
                raise RuntimeError("Simulated post-flush failure")

        narr_engine = NarrativeEngine(persister=FailingStoryPersister())

        # Step 3: Pipeline fails after both flushes
        with pytest.raises(RuntimeError, match="post-flush failure"):
            narr_engine.build(timeline, db_session)

        # Step 4: Prove story rows were flushed before the exception
        assert db_session.query(AttackStory).count() == 1
        assert db_session.query(StoryEvidence).count() >= 1
        assert db_session.query(StoryReasoning).count() >= 1

        # Step 5: Roll back — must remove BOTH evidence AND story rows atomically
        db_session.rollback()

        # Step 6: Assert all four row types are gone
        assert db_session.get(Evidence, evidence_id) is None
        assert db_session.query(AttackStory).count() == 0
        assert db_session.query(StoryEvidence).count() == 0
        assert db_session.query(StoryReasoning).count() == 0

    def test_full_pipeline_extractor_to_story(self, db_session):
        from app.engine.investigation.extractor import EvidenceExtractorFactory
        from app.engine.investigation.correlator import CorrelationEngine
        from app.engine.investigation.timeline.engine import TimelineEngine

        alert_id = uuid.uuid4()
        process_alert = {
            "rule": {"id": "61603"},
            "agent": {"id": "001", "name": "WIN-1"},
            "timestamp": NOW.isoformat(),
            "data": {
                "win": {
                    "eventdata": {
                        "user": "SYSTEM",
                        "image": "cmd.exe",
                    }
                }
            },
        }

        factory = EvidenceExtractorFactory()
        correlator = CorrelationEngine()
        tl_engine = TimelineEngine()
        narr_engine = NarrativeEngine()

        ev_list = factory.process_alert(process_alert, str(alert_id))
        clusters = correlator.run(ev_list)
        timeline = tl_engine.build(clusters, db_session)
        story = narr_engine.build(timeline, db_session)
        db_session.commit()

        assert story is not None
        assert story.id is not None
        assert db_session.query(StoryEvidence).filter_by(story_id=story.id).count() == 1

    def test_provenance_chain_intact(self, db_session):
        timeline = self._setup_evidence(db_session)
        engine = NarrativeEngine()
        story = engine.build(timeline, db_session)
        db_session.commit()

        reasoning = db_session.query(StoryReasoning).filter_by(story_id=story.id).first()
        ev_id = reasoning.supporting_evidence_ids[0]

        evidence = db_session.query(Evidence).filter_by(id=ev_id).first()
        assert evidence is not None
        assert evidence.source_alert_id is not None

def test_rule_based_client_auth_success():
    client = RuleBasedAIClient()
    entry = TimelineEntrySchema(
        sequence_order=1,
        evidence_id=uuid.uuid4(),
        source_alert_id=uuid.uuid4(),
        timestamp=datetime.utcnow(),
        type=EvidenceType.auth,
        user_id="jsmith",
        cluster_ids=[],
        ip_address="192.168.1.100",
        data={"status": "success"}
    )
    timeline = InvestigationTimelineSchema(entry_count=1, entries=[entry])
    result = client.generate(timeline)
    
    assert result.severity == IncidentSeverity.low
    assert "Successful authentication by user 'jsmith' from 192.168.1.100" in result.claims[0].claim

def test_rule_based_client_auth_failed():
    client = RuleBasedAIClient()
    entry = TimelineEntrySchema(
        sequence_order=1,
        evidence_id=uuid.uuid4(),
        source_alert_id=uuid.uuid4(),
        timestamp=datetime.utcnow(),
        type=EvidenceType.auth,
        user_id="admin",
        cluster_ids=[],
        ip_address="10.0.0.5",
        data={"status": "failed"}
    )
    timeline = InvestigationTimelineSchema(entry_count=1, entries=[entry])
    result = client.generate(timeline)
    
    assert result.severity == IncidentSeverity.low
    assert "Failed authentication attempt by user 'admin' from 10.0.0.5" in result.claims[0].claim

def test_rule_based_client_auth_multiple_failed_medium_severity():
    client = RuleBasedAIClient()
    entry1 = TimelineEntrySchema(
        sequence_order=1,
        evidence_id=uuid.uuid4(),
        source_alert_id=uuid.uuid4(),
        timestamp=datetime.utcnow(),
        type=EvidenceType.auth,
        cluster_ids=[],
        data={"status": "failed"}
    )
    entry2 = TimelineEntrySchema(
        sequence_order=2,
        evidence_id=uuid.uuid4(),
        source_alert_id=uuid.uuid4(),
        timestamp=datetime.utcnow(),
        type=EvidenceType.auth,
        cluster_ids=[],
        data={"status": "failed"}
    )
    timeline = InvestigationTimelineSchema(entry_count=2, entries=[entry1, entry2])
    result = client.generate(timeline)
    
    assert result.severity == IncidentSeverity.medium

def test_rule_based_client_dns_lookup():
    client = RuleBasedAIClient()
    entry = TimelineEntrySchema(
        sequence_order=1,
        evidence_id=uuid.uuid4(),
        source_alert_id=uuid.uuid4(),
        timestamp=datetime.utcnow(),
        type=EvidenceType.dns,
        cluster_ids=[],
        data={"query": "evil.com", "query_results": "1.2.3.4"}
    )
    timeline = InvestigationTimelineSchema(entry_count=1, entries=[entry])
    result = client.generate(timeline)
    
    assert result.severity == IncidentSeverity.low
    assert "DNS lookup for 'evil.com' resolving to 1.2.3.4" in result.claims[0].claim

def test_rule_based_client_auth_process_chain_severity():
    client = RuleBasedAIClient()
    cluster_id = str(uuid.uuid4())
    entry1 = TimelineEntrySchema(
        sequence_order=1,
        evidence_id=uuid.uuid4(),
        source_alert_id=uuid.uuid4(),
        timestamp=datetime.utcnow(),
        type=EvidenceType.auth,
        cluster_ids=[cluster_id],
        data={"status": "success"}
    )
    entry2 = TimelineEntrySchema(
        sequence_order=2,
        evidence_id=uuid.uuid4(),
        source_alert_id=uuid.uuid4(),
        timestamp=datetime.utcnow(),
        type=EvidenceType.process,
        cluster_ids=[cluster_id],
        process_name="cmd.exe",
        data={}
    )
    timeline = InvestigationTimelineSchema(entry_count=2, entries=[entry1, entry2])
    result = client.generate(timeline)
    
    # Must not escalate to high severity. A process is present, so it becomes medium.
    assert result.severity == IncidentSeverity.medium

def test_rule_based_client_process_process_chain_high():
    client = RuleBasedAIClient()
    cluster_id = str(uuid.uuid4())
    entry1 = TimelineEntrySchema(
        sequence_order=1,
        evidence_id=uuid.uuid4(),
        source_alert_id=uuid.uuid4(),
        timestamp=datetime.utcnow(),
        type=EvidenceType.process,
        cluster_ids=[cluster_id],
        process_name="cmd.exe",
        data={}
    )
    entry2 = TimelineEntrySchema(
        sequence_order=2,
        evidence_id=uuid.uuid4(),
        source_alert_id=uuid.uuid4(),
        timestamp=datetime.utcnow(),
        type=EvidenceType.process,
        cluster_ids=[cluster_id],
        process_name="powershell.exe",
        data={}
    )
    timeline = InvestigationTimelineSchema(entry_count=2, entries=[entry1, entry2])
    result = client.generate(timeline)
    
    assert result.severity == IncidentSeverity.high

def test_rule_based_client_process_network_chain_high():
    client = RuleBasedAIClient()
    cluster_id = str(uuid.uuid4())
    entry1 = TimelineEntrySchema(
        sequence_order=1,
        evidence_id=uuid.uuid4(),
        source_alert_id=uuid.uuid4(),
        timestamp=datetime.utcnow(),
        type=EvidenceType.process,
        cluster_ids=[cluster_id],
        process_name="curl.exe",
        data={}
    )
    entry2 = TimelineEntrySchema(
        sequence_order=2,
        evidence_id=uuid.uuid4(),
        source_alert_id=uuid.uuid4(),
        timestamp=datetime.utcnow(),
        type=EvidenceType.network,
        cluster_ids=[cluster_id],
        ip_address="8.8.8.8",
        data={}
    )
    timeline = InvestigationTimelineSchema(entry_count=2, entries=[entry1, entry2])
    result = client.generate(timeline)
    
    assert result.severity == IncidentSeverity.high
