"""Tests for the Epic 4 Timeline Engine.

Unit tests (no DB required) run unconditionally.
Integration tests require a live PostgreSQL instance and are marked
@pytest.mark.integration — they are skipped in standard CI unless
the integration marker is explicitly selected.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List
from unittest.mock import MagicMock, call, patch

import pytest

from app.engine.investigation.timeline.assembler import TimelineAssembler
from app.engine.investigation.timeline.engine import TimelineEngine
from app.engine.investigation.timeline.persister import EvidencePersister
from app.models.evidence import Evidence, EvidenceType
from app.models.attack_story import StoryEvidence
from app.schemas.correlation import CorrelationType, EvidenceCluster
from app.schemas.timeline import (
    InvestigationTimelineSchema,
    PersistedEvidence,
    TimelineEntrySchema,
)


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

NOW = datetime.now(timezone.utc)
ALERT_A = uuid.uuid4()
ALERT_B = uuid.uuid4()
ALERT_C = uuid.uuid4()


def _ev(
    source_alert_id: uuid.UUID = ALERT_A,
    ev_type: EvidenceType = EvidenceType.process,
    offset_seconds: int = 0,
    host_id: str = "host-1",
    user_id: str = "jsmith",
    data: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """Build a minimal evidence dict matching the BaseExtractor contract."""
    return {
        "source_alert_id": source_alert_id,
        "type": ev_type,
        "timestamp": NOW + timedelta(seconds=offset_seconds),
        "host_id": host_id,
        "user_id": user_id,
        "process_name": None,
        "ip_address": None,
        "file_path": None,
        "hash": None,
        "data": data or {},
    }


def _cluster(
    items: List[Dict[str, Any]],
    correlation_type: CorrelationType = CorrelationType.HOST,
    key: str = "host-1",
) -> EvidenceCluster:
    from app.schemas.correlation import EvidenceItem
    ev_items = [EvidenceItem(**item) for item in items]
    return EvidenceCluster.create(correlation_type, key, ev_items)


def _persisted(
    ev_dict: Dict[str, Any],
    cluster_ids: List[str] | None = None,
) -> PersistedEvidence:
    return PersistedEvidence(
        original_dict=ev_dict,
        evidence_id=uuid.uuid4(),
        cluster_ids=cluster_ids or ["cluster-x"],
    )


# ---------------------------------------------------------------------------
# TimelineAssembler — unit tests
# ---------------------------------------------------------------------------


class TestTimelineAssembler:
    def setup_method(self):
        self.assembler = TimelineAssembler()

    def test_assembler_sorts_chronologically(self):
        ev1 = _ev(offset_seconds=10)
        ev2 = _ev(offset_seconds=0)
        ev3 = _ev(offset_seconds=5)
        items = [
            _persisted(ev1),
            _persisted(ev2),
            _persisted(ev3),
        ]
        result = self.assembler.assemble(items)
        timestamps = [e.timestamp for e in result.entries]
        assert timestamps == sorted(timestamps)

    def test_assembler_assigns_sequence_order(self):
        items = [_persisted(_ev(offset_seconds=i)) for i in range(5)]
        result = self.assembler.assemble(items)
        orders = [e.sequence_order for e in result.entries]
        assert orders == list(range(1, 6))

    def test_assembler_deduplicates_across_clusters(self):
        """An item appearing in two clusters must produce one entry with both cluster_ids."""
        ev = _ev()
        # Simulate the same item appearing in two clusters by giving it two cluster_ids
        item = PersistedEvidence(
            original_dict=ev,
            evidence_id=uuid.uuid4(),
            cluster_ids=["cluster-host", "cluster-user"],
        )
        result = self.assembler.assemble([item])
        assert result.entry_count == 1
        assert set(result.entries[0].cluster_ids) == {"cluster-host", "cluster-user"}

    def test_assembler_preserves_source_alert_id(self):
        alert_id = uuid.uuid4()
        ev = _ev(source_alert_id=alert_id)
        result = self.assembler.assemble([_persisted(ev)])
        assert result.entries[0].source_alert_id == alert_id

    def test_assembler_empty_input(self):
        result = self.assembler.assemble([])
        assert isinstance(result, InvestigationTimelineSchema)
        assert result.entry_count == 0
        assert result.entries == []

    def test_assembler_single_item(self):
        result = self.assembler.assemble([_persisted(_ev())])
        assert result.entry_count == 1
        assert result.entries[0].sequence_order == 1

    def test_assembler_entry_count_matches_entries_length(self):
        items = [_persisted(_ev(offset_seconds=i)) for i in range(3)]
        result = self.assembler.assemble(items)
        assert result.entry_count == len(result.entries)

    def test_assembler_returns_investigation_timeline_schema(self):
        result = self.assembler.assemble([_persisted(_ev())])
        assert isinstance(result, InvestigationTimelineSchema)


# ---------------------------------------------------------------------------
# EvidencePersister — unit tests (mock session)
# ---------------------------------------------------------------------------


class TestEvidencePersisterUnit:
    def setup_method(self):
        self.persister = EvidencePersister()

    def _mock_session(self) -> MagicMock:
        """Return a mock Session whose flush() assigns a uuid to each added instance."""
        session = MagicMock()

        added: list = []

        def fake_add(instance):
            instance.id = uuid.uuid4()
            added.append(instance)

        def fake_flush():
            # ids already assigned in fake_add
            pass

        session.add.side_effect = fake_add
        session.flush.side_effect = fake_flush
        return session

    def test_persister_raises_on_missing_source_alert_id(self):
        from app.schemas.correlation import EvidenceItem
        bad_ev = _ev()
        bad_ev["source_alert_id"] = None
        # Bypass pydantic validation to test the persister's safeguard
        item = EvidenceItem.model_construct(**bad_ev)
        cluster = EvidenceCluster.model_construct(
            cluster_id="c1", correlation_type=CorrelationType.HOST, correlation_key="h1", evidence_items=[item]
        )
        with pytest.raises(ValueError, match="source_alert_id"):
            self.persister.persist([cluster], self._mock_session())

    def test_persister_raises_before_any_insert(self):
        """Validation must happen before session.add() is called."""
        from app.schemas.correlation import EvidenceItem
        bad_ev = _ev()
        bad_ev["source_alert_id"] = None
        item = EvidenceItem.model_construct(**bad_ev)
        cluster = EvidenceCluster.model_construct(
            cluster_id="c1", correlation_type=CorrelationType.HOST, correlation_key="h1", evidence_items=[item]
        )
        session = self._mock_session()
        with pytest.raises(ValueError):
            self.persister.persist([cluster], session)
        session.add.assert_not_called()

    def test_persister_deduplication_key(self):
        """Two dicts with identical (source_alert_id, type, timestamp, host_id)
        must produce exactly one Evidence insert."""
        ev = _ev(source_alert_id=ALERT_A)
        cluster1 = _cluster([ev], key="host-1")
        cluster2 = _cluster([ev], key="host-1")  # same item, different cluster
        session = self._mock_session()
        results = self.persister.persist([cluster1, cluster2], session)
        assert len(results) == 1
        assert session.add.call_count == 1

    def test_persister_does_not_mutate_input_dicts(self):
        from app.schemas.correlation import EvidenceItem
        ev_dict = _ev()
        ev_item = EvidenceItem(**ev_dict)
        original_dump = ev_item.model_dump()
        cluster = EvidenceCluster.create(CorrelationType.HOST, "h1", [ev_item])
        self.persister.persist([cluster], self._mock_session())
        assert ev_item.model_dump() == original_dump

    def test_persister_empty_clusters(self):
        results = self.persister.persist([], self._mock_session())
        assert results == []

    def test_unknown_extractor_fields_survive_round_trip(self):
        """Epic 8 — ADR-009 extra='allow' contract verification.

        Fields injected by a BaseExtractor that are not declared on EvidenceItem
        (e.g. a future extractor-specific payload) must survive:
          EvidenceItem(**dict) → EvidenceCluster → EvidencePersister
          → PersistedEvidence.original_dict

        Regression guard: if model_config extra='allow' is ever removed, this
        test will fail, surfacing the data-loss immediately.
        """
        from app.schemas.correlation import EvidenceItem
        ev_dict = _ev()
        ev_dict["extractor_specific_payload"] = {"rule_name": "custom-rule", "score": 99}
        ev_dict["future_field"] = "future_value"

        ev_item = EvidenceItem(**ev_dict)
        # Confirm extra fields are retained on the model itself
        assert ev_item.model_extra["extractor_specific_payload"] == {"rule_name": "custom-rule", "score": 99}
        assert ev_item.model_extra["future_field"] == "future_value"

        cluster = EvidenceCluster.create(CorrelationType.HOST, "h1", [ev_item])
        results = self.persister.persist([cluster], self._mock_session())

        assert len(results) == 1
        original = results[0].original_dict
        assert original["extractor_specific_payload"] == {"rule_name": "custom-rule", "score": 99}
        assert original["future_field"] == "future_value"
        # Core fields must also survive
        assert "source_alert_id" in original
        assert "type" in original
        assert "timestamp" in original

    def test_persister_cluster_ids_union_across_clusters(self):
        """Same evidence item in two clusters: cluster_ids must contain both cluster_ids."""
        ev = _ev(source_alert_id=ALERT_A)
        cluster1 = _cluster([ev], key="host-1")
        cluster2 = _cluster([ev], key="host-1")
        session = self._mock_session()
        results = self.persister.persist([cluster1, cluster2], session)
        assert len(results) == 1
        assert cluster1.cluster_id in results[0].cluster_ids
        assert cluster2.cluster_id in results[0].cluster_ids

    def test_persister_returns_persisted_evidence_type(self):
        cluster = _cluster([_ev()])
        results = self.persister.persist([cluster], self._mock_session())
        assert all(isinstance(r, PersistedEvidence) for r in results)

    def test_persister_evidence_id_is_uuid(self):
        cluster = _cluster([_ev()])
        results = self.persister.persist([cluster], self._mock_session())
        assert isinstance(results[0].evidence_id, uuid.UUID)


# ---------------------------------------------------------------------------
# TimelineEngine — unit tests (mock dependencies)
# ---------------------------------------------------------------------------


class TestTimelineEngineUnit:
    def setup_method(self):
        self.mock_persister = MagicMock(spec=EvidencePersister)
        self.mock_assembler = MagicMock(spec=TimelineAssembler)
        self.engine = TimelineEngine(
            persister=self.mock_persister,
            assembler=self.mock_assembler,
        )

    def test_timeline_engine_two_phase_order(self):
        """EvidencePersister.persist() must be called before TimelineAssembler.assemble()."""
        call_order = []
        persisted_stub = [_persisted(_ev())]
        timeline_stub = InvestigationTimelineSchema(entry_count=1, entries=[])

        def fake_persist(clusters, session):
            call_order.append("persist")
            return persisted_stub

        def fake_assemble(persisted):
            call_order.append("assemble")
            return timeline_stub

        self.mock_persister.persist.side_effect = fake_persist
        self.mock_assembler.assemble.side_effect = fake_assemble

        session = MagicMock()
        clusters = [_cluster([_ev()])]
        self.engine.build(clusters, session)

        assert call_order == ["persist", "assemble"]

    def test_timeline_engine_passes_persisted_to_assembler(self):
        persisted_stub = [_persisted(_ev())]
        self.mock_persister.persist.return_value = persisted_stub
        self.mock_assembler.assemble.return_value = InvestigationTimelineSchema(
            entry_count=0, entries=[]
        )
        session = MagicMock()
        self.engine.build([_cluster([_ev()])], session)
        self.mock_assembler.assemble.assert_called_once_with(persisted_stub)

    def test_timeline_engine_returns_schema_type(self):
        self.mock_persister.persist.return_value = []
        expected = InvestigationTimelineSchema(entry_count=0, entries=[])
        self.mock_assembler.assemble.return_value = expected
        result = self.engine.build([], MagicMock())
        assert isinstance(result, InvestigationTimelineSchema)

    def test_timeline_engine_propagates_persister_error(self):
        self.mock_persister.persist.side_effect = ValueError("missing source_alert_id")
        with pytest.raises(ValueError, match="source_alert_id"):
            self.engine.build([_cluster([_ev()])], MagicMock())
        self.mock_assembler.assemble.assert_not_called()

    def test_timeline_engine_propagates_assembler_error(self):
        self.mock_persister.persist.return_value = []
        self.mock_assembler.assemble.side_effect = RuntimeError("assembly failed")
        with pytest.raises(RuntimeError, match="assembly failed"):
            self.engine.build([], MagicMock())

    def test_timeline_reconstruction(self):
        """Test rebuilding timeline for an existing story when new evidence is appended."""
        engine = TimelineEngine()
        
        story_id = uuid.uuid4()
        existing_evidence_id = uuid.uuid4()
        new_evidence_id = uuid.uuid4()
        
        # Mock database session query results
        db_session = MagicMock()
        
        # 1. Existing StoryEvidence row
        story_ev = StoryEvidence(story_id=story_id, evidence_id=existing_evidence_id, sequence_order=1)
        
        # 2. Existing Evidence row
        ev = Evidence(
            id=existing_evidence_id,
            source_alert_id=uuid.uuid4(),
            type=EvidenceType.process,
            timestamp=NOW - timedelta(minutes=5),
            host_id="host-1",
            user_id="user-1",
            data={},
        )
        
        # Mock SQLAlchemy query chain
        query_mock_1 = MagicMock()
        query_mock_1.filter.return_value.all.return_value = [story_ev]
        
        query_mock_2 = MagicMock()
        query_mock_2.filter.return_value.all.return_value = [ev]
        
        def fake_query(model):
            if model == StoryEvidence:
                return query_mock_1
            elif model == Evidence:
                return query_mock_2
            return MagicMock()
            
        db_session.query.side_effect = fake_query
        
        # 3. New PersistedEvidence item
        new_pe = PersistedEvidence(
            original_dict={
                "source_alert_id": uuid.uuid4(),
                "type": EvidenceType.network,
                "timestamp": NOW,
                "host_id": "host-1",
                "user_id": "user-1",
                "data": {},
            },
            evidence_id=new_evidence_id,
            cluster_ids=["cluster-new"],
        )
        
        # Execute reconstruction
        timeline = engine.rebuild_story_timeline(
            story_id=story_id,
            new_persisted_evidence=[new_pe],
            db_session=db_session,
        )
        
        # Assertions
        assert timeline.entry_count == 2
        # Check chronological sorting
        assert timeline.entries[0].evidence_id == existing_evidence_id
        assert timeline.entries[1].evidence_id == new_evidence_id
        assert timeline.entries[0].sequence_order == 1
        assert timeline.entries[1].sequence_order == 2
        
        # Check database deletion and recreate mappings
        db_session.query.assert_any_call(StoryEvidence)
        db_session.query.assert_any_call(Evidence)
        
        # Verify specific attributes of the recreated StoryEvidence rows
        added_calls = db_session.add.call_args_list
        assert len(added_calls) == 2
        
        added_objs = [call_args[0][0] for call_args in added_calls]
        assert all(isinstance(obj, StoryEvidence) for obj in added_objs)
        assert all(obj.story_id == story_id for obj in added_objs)
        
        # Check that they are ordered chronologically
        assert added_objs[0].evidence_id == existing_evidence_id
        assert added_objs[0].sequence_order == 1
        assert added_objs[1].evidence_id == new_evidence_id
        assert added_objs[1].sequence_order == 2
        
        db_session.flush.assert_called_once()


# ---------------------------------------------------------------------------
# Integration tests — PostgreSQL required
# ---------------------------------------------------------------------------


@pytest.mark.integration
class TestTimelineEngineIntegration:
    """These tests require a live PostgreSQL instance.

    Run with: pytest -m integration
    They are skipped in standard CI unless the integration marker is selected.
    """

    @pytest.fixture(autouse=True)
    def db_session(self):
        """Provide a real SQLAlchemy session, rolled back after each test."""
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        TEST_DATABASE_URL = "postgresql://postgres:postgres@localhost/test_db"
        engine = create_engine(TEST_DATABASE_URL)
        SessionLocal = sessionmaker(bind=engine)
        session = SessionLocal()
        yield session
        session.rollback()
        session.close()

    def test_evidence_persisted_with_correct_ids(self, db_session):
        """After persist() + flush(), all Evidence rows have non-null id and source_alert_id."""
        from app.models.stubs import Alert

        alert_id = uuid.uuid4()
        alert = Alert(id=alert_id, raw_data={})
        db_session.add(alert)
        db_session.flush()

        cluster = _cluster([_ev(source_alert_id=alert_id)])
        persister = EvidencePersister()
        results = persister.persist([cluster], db_session)
        assert len(results) == 1
        assert results[0].evidence_id is not None
        assert isinstance(results[0].evidence_id, uuid.UUID)

    def test_timeline_entries_reference_valid_evidence_ids(self, db_session):
        """Every TimelineEntry.evidence_id must exist as a PK in the evidence table."""
        from app.models.evidence import Evidence
        from app.models.stubs import Alert

        alert_id = uuid.uuid4()
        alert = Alert(id=alert_id, raw_data={})
        db_session.add(alert)
        db_session.flush()

        cluster = _cluster([_ev(source_alert_id=alert_id)])
        engine = TimelineEngine()
        timeline = engine.build([cluster], db_session)
        db_session.commit()

        for entry in timeline.entries:
            row = db_session.get(Evidence, entry.evidence_id)
            assert row is not None
            assert str(row.source_alert_id) == str(alert_id)

    def test_rollback_on_assembly_failure(self, db_session):
        """If TimelineAssembler raises after flush, rolling back leaves zero new rows."""
        from app.models.evidence import Evidence
        from app.models.stubs import Alert

        alert_id = uuid.uuid4()
        alert = Alert(id=alert_id, raw_data={})
        db_session.add(alert)
        db_session.flush()

        cluster = _cluster([_ev(source_alert_id=alert_id)])

        mock_assembler = MagicMock(spec=TimelineAssembler)
        mock_assembler.assemble.side_effect = RuntimeError("simulated assembly failure")

        engine = TimelineEngine(assembler=mock_assembler)
        with pytest.raises(RuntimeError):
            engine.build([cluster], db_session)

        db_session.rollback()

        count = db_session.query(Evidence).filter(
            Evidence.source_alert_id == alert_id
        ).count()
        assert count == 0

    def test_full_pipeline_process_to_network(self, db_session):
        """End-to-end: extractor -> correlator -> timeline engine.

        Two alerts (process then network) on the same host must produce a
        timeline with entry_count=2, correct sequence_order, and
        source_alert_id present on both entries.
        """
        from app.engine.investigation.correlator import CorrelationEngine
        from app.engine.investigation.extractor import EvidenceExtractorFactory
        from app.models.stubs import Alert

        factory = EvidenceExtractorFactory()
        correlator = CorrelationEngine()
        tl_engine = TimelineEngine()

        alert_id_1 = uuid.uuid4()
        alert_id_2 = uuid.uuid4()

        alert1 = Alert(id=alert_id_1, raw_data={})
        alert2 = Alert(id=alert_id_2, raw_data={})
        db_session.add(alert1)
        db_session.add(alert2)
        db_session.flush()

        process_alert = {
            "rule": {"id": "61603"},
            "agent": {"id": "001", "name": "WIN-SRV-01"},
            "timestamp": NOW.isoformat(),
            "data": {
                "win": {
                    "eventdata": {
                        "user": "SYSTEM",
                        "image": "C:\\Windows\\powershell.exe",
                        "commandLine": "powershell.exe -enc abc",
                        "processId": "100",
                        "parentImage": "C:\\Windows\\explorer.exe",
                        "parentProcessId": "50",
                        "hashes": "SHA256=abc123",
                    }
                }
            },
        }
        network_alert = {
            "rule": {"id": "61605"},
            "agent": {"id": "001", "name": "WIN-SRV-01"},
            "timestamp": (NOW + timedelta(seconds=30)).isoformat(),
            "data": {
                "win": {
                    "eventdata": {
                        "user": "SYSTEM",
                        "image": "C:\\Windows\\powershell.exe",
                        "destinationIp": "8.8.8.8",
                        "sourceIp": "192.168.1.1",
                        "destinationPort": "443",
                        "sourcePort": "54321",
                        "protocol": "tcp",
                        "processId": "100",
                    }
                }
            },
        }

        ev_list = (
            factory.process_alert(process_alert, str(alert_id_1))
            + factory.process_alert(network_alert, str(alert_id_2))
        )
        clusters = correlator.run(ev_list)
        timeline = tl_engine.build(clusters, db_session)
        db_session.commit()

        assert timeline.entry_count == 2
        assert timeline.entries[0].sequence_order == 1
        assert timeline.entries[1].sequence_order == 2
        assert timeline.entries[0].timestamp < timeline.entries[1].timestamp
        for entry in timeline.entries:
            assert entry.source_alert_id is not None
            assert entry.evidence_id is not None
