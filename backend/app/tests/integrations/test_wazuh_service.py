"""Unit tests for WazuhIngestionService."""

import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, call, patch

import pytest

from app.integrations.wazuh.exceptions import WazuhValidationError
from app.integrations.wazuh.normalizer import WazuhAlertNormalizer
from app.integrations.wazuh.service import WazuhIngestionService
from app.models.evidence import EvidenceType
from app.models.stubs import Alert
from app.models.investigation_audit import InvestigationOwnershipAssignment
from app.schemas.correlation import CorrelationType, EvidenceCluster, EvidenceItem
from app.schemas.timeline import PersistedEvidence


# ---------------------------------------------------------------------------
# Helpers & Fixtures
# ---------------------------------------------------------------------------

def _make_evidence_item(alert_id: str) -> EvidenceItem:
    return EvidenceItem(
        source_alert_id=uuid.uuid5(uuid.NAMESPACE_DNS, alert_id),
        type=EvidenceType.process,
        timestamp=datetime(2026, 6, 27, 14, 0, 0, tzinfo=timezone.utc),
        host_id="test-agent",
        data={"rule_id": "61603", "raw_alert_id": alert_id, "raw_payload": {"id": alert_id}},
    )


@pytest.fixture
def mock_db_session():
    session = MagicMock()
    # By default, queries return None (no existing Alert)
    session.query.return_value.filter.return_value.first.return_value = None
    return session


@pytest.fixture
def mock_session_factory(mock_db_session):
    factory = MagicMock()
    factory.return_value = mock_db_session
    return factory


@pytest.fixture
def mock_normalizer():
    return MagicMock(spec=WazuhAlertNormalizer)


@pytest.fixture
def service(mock_session_factory):
    return WazuhIngestionService(
        db_session_factory=mock_session_factory,
    )


# ---------------------------------------------------------------------------
# Happy Path Tests
# ---------------------------------------------------------------------------

class TestWazuhIngestionServiceSuccess:

    @patch("app.integrations.wazuh.service.CorrelationEngine")
    @patch("app.integrations.wazuh.service.OwnershipEngine")
    @patch("app.integrations.wazuh.service.TimelineEngine")
    @patch("app.integrations.wazuh.service.NarrativeEngine")
    @patch("app.integrations.wazuh.service.MitreMapper")
    def test_ingest_happy_path_new_investigation(
        self,
        mock_mitre_mapper_class,
        mock_narrative_engine_class,
        mock_timeline_engine_class,
        mock_ownership_engine_class,
        mock_correlation_engine_class,
        service,
        mock_db_session,
    ):
        """Happy path: ingest a new alert.

        Verifies that:
        - Alert is queried for idempotency check.
        - Alert is created and flushed.
        - CorrelationEngine, OwnershipEngine, TimelineEngine, NarrativeEngine,
          and MitreMapper are executed in order.
        - InvestigationOwnershipAssignment is created and added.
        - Session is committed and closed.
        """
        # --- Arrange mocks ---
        item = _make_evidence_item("alert-123")
        source_alert_id = item.source_alert_id

        # Correlation Engine
        mock_correlator = mock_correlation_engine_class.return_value
        cluster = EvidenceCluster(
            cluster_id="cluster-999",
            correlation_type=CorrelationType.HOST,
            correlation_key="test-agent",
            evidence_items=[item],
        )
        mock_correlator.run.return_value = [cluster]

        # Ownership Engine
        mock_ownership = mock_ownership_engine_class.return_value
        decision = MagicMock()
        decision.outcome = "new_investigation"
        decision.candidate_story_ids = []
        decision.hard_match_rules_fired = []
        decision.winning_score = 0.0
        decision.rejection_reason = "No candidate stories"
        mock_ownership.determine_ownership.return_value = decision

        # Timeline Engine
        mock_timeline_engine = mock_timeline_engine_class.return_value
        timeline = MagicMock()
        pe = PersistedEvidence(
            original_dict=item.model_dump(mode="python"),
            evidence_id=42,
            cluster_ids=["cluster-999"],
        )
        timeline.entries = [pe]
        mock_timeline_engine.build.return_value = timeline

        # Narrative Engine
        mock_narrative_engine = mock_narrative_engine_class.return_value
        story = MagicMock()
        story.id = uuid.uuid4()
        mock_narrative_engine.build.return_value = story

        # MITRE Mapper
        mock_mitre_mapper = mock_mitre_mapper_class.return_value

        # --- Act ---
        service.ingest([item])

        # --- Assert ---
        # 1. Idempotency Check
        mock_db_session.query.assert_called_once()
        
        # 2. Alert record creation
        added_objects = [call[0][0] for call in mock_db_session.add.call_args_list]
        alerts_added = [obj for obj in added_objects if isinstance(obj, Alert)]
        assert len(alerts_added) == 1
        assert alerts_added[0].id == source_alert_id
        assert alerts_added[0].raw_data == {"id": "alert-123"}
        
        # 3. Flushed and Committed
        assert mock_db_session.flush.call_count >= 1
        mock_db_session.commit.assert_called_once()
        mock_db_session.close.assert_called_once()
        mock_db_session.rollback.assert_not_called()

        # 4. Engine Invocations
        mock_correlator.run.assert_called_once_with([item.model_dump(mode="python")])
        mock_ownership.determine_ownership.assert_called_once_with(cluster, mock_db_session)
        mock_timeline_engine.build.assert_called_once_with([cluster], mock_db_session)
        mock_narrative_engine.build.assert_called_once_with(timeline, mock_db_session)
        mock_mitre_mapper.map_story.assert_called_once_with(story)

        # 5. Ownership audit assignment logged
        assignments_added = [
            obj for obj in added_objects if isinstance(obj, InvestigationOwnershipAssignment)
        ]
        assert len(assignments_added) == 1
        assert assignments_added[0].evidence_id == 42
        assert assignments_added[0].story_id == story.id
        assert assignments_added[0].assignment_outcome == "new_investigation"

    @patch("app.integrations.wazuh.service.CorrelationEngine")
    @patch("app.integrations.wazuh.service.OwnershipEngine")
    @patch("app.integrations.wazuh.service.TimelineEngine")
    @patch("app.integrations.wazuh.service.NarrativeEngine")
    @patch("app.integrations.wazuh.service.MitreMapper")
    def test_ingest_happy_path_appended_investigation(
        self,
        mock_mitre_mapper_class,
        mock_narrative_engine_class,
        mock_timeline_engine_class,
        mock_ownership_engine_class,
        mock_correlation_engine_class,
        service,
        mock_db_session,
    ):
        """Happy path: ingest an alert that appends to an existing story."""
        # --- Arrange mocks ---
        item = _make_evidence_item("alert-456")
        story_id = uuid.uuid4()

        # Correlation Engine
        mock_correlator = mock_correlation_engine_class.return_value
        cluster = EvidenceCluster(
            cluster_id="cluster-999",
            correlation_type=CorrelationType.HOST,
            correlation_key="test-agent",
            evidence_items=[item],
        )
        mock_correlator.run.return_value = [cluster]

        # Ownership Engine
        mock_ownership = mock_ownership_engine_class.return_value
        decision = MagicMock()
        decision.outcome = "appended"
        decision.winning_story_id = story_id
        decision.winning_score = 95.0
        decision.candidate_story_ids = [story_id]
        decision.hard_match_rules_fired = ["host_match"]
        decision.rejection_reason = None
        mock_ownership.determine_ownership.return_value = decision

        # Timeline Engine
        mock_timeline_engine = mock_timeline_engine_class.return_value
        pe = PersistedEvidence(
            original_dict=item.model_dump(mode="python"),
            evidence_id=101,
            cluster_ids=["cluster-999"],
        )
        mock_timeline_engine.persist_evidence.return_value = [pe]

        timeline = MagicMock()
        mock_timeline_engine.rebuild_story_timeline.return_value = timeline

        # Narrative Engine
        mock_narrative_engine = mock_narrative_engine_class.return_value
        story = MagicMock()
        story.id = story_id
        mock_narrative_engine.regenerate_story.return_value = story

        # MITRE Mapper
        mock_mitre_mapper = mock_mitre_mapper_class.return_value

        # --- Act ---
        service.ingest([item])

        # --- Assert ---
        # 1. Pipeline calls
        mock_timeline_engine.persist_evidence.assert_called_once_with(
            [cluster], mock_db_session
        )
        mock_timeline_engine.rebuild_story_timeline.assert_called_once_with(
            story_id, [pe], mock_db_session
        )
        mock_narrative_engine.regenerate_story.assert_called_once_with(
            story_id, timeline, mock_db_session
        )
        mock_mitre_mapper.refresh_mappings.assert_called_once_with(story_id, mock_db_session)

        # 2. Database Commit
        mock_db_session.commit.assert_called_once()
        mock_db_session.close.assert_called_once()

        # 3. Ownership assignment audit log
        added_objects = [call[0][0] for call in mock_db_session.add.call_args_list]
        assignments_added = [
            obj for obj in added_objects if isinstance(obj, InvestigationOwnershipAssignment)
        ]
        assert len(assignments_added) == 1
        assert assignments_added[0].evidence_id == 101
        assert assignments_added[0].story_id == story_id
        assert assignments_added[0].assignment_outcome == "appended"
        assert assignments_added[0].winning_score == 95.0


# ---------------------------------------------------------------------------
# Idempotency and Duplicates
# ---------------------------------------------------------------------------

class TestWazuhIngestionServiceIdempotency:

    @patch("app.integrations.wazuh.service.CorrelationEngine")
    def test_ingest_duplicate_alert_skipped(
        self,
        mock_correlation_engine_class,
        service,
        mock_db_session,
    ):
        """Idempotency check: if alert already exists, it is skipped."""
        # --- Arrange mocks ---
        item = _make_evidence_item("alert-duplicate")
        source_alert_id = item.source_alert_id

        # Mock Alert exists in the DB
        existing_alert = Alert(id=source_alert_id, raw_data={})
        mock_db_session.query.return_value.filter.return_value.first.return_value = existing_alert

        # --- Act ---
        service.ingest([item])

        # --- Assert ---
        # Alert is queried
        mock_db_session.query.assert_called_once()
        # No alert added or flushed since it exists
        assert mock_db_session.add.call_count == 0
        # CorrelationEngine never runs
        assert mock_correlation_engine_class.call_count == 0
        # Session committed and closed cleanly
        mock_db_session.commit.assert_called_once()
        mock_db_session.close.assert_called_once()


# ---------------------------------------------------------------------------
# Error Handling and Rollback
# ---------------------------------------------------------------------------

class TestWazuhIngestionServiceErrors:

    @patch("app.integrations.wazuh.service.CorrelationEngine")
    def test_ingest_failure_triggers_rollback_and_propagation(
        self,
        mock_correlation_engine_class,
        service,
        mock_db_session,
    ):
        """Verify that any database/engine exception triggers rollback and propagation."""
        # --- Arrange ---
        item = _make_evidence_item("alert-fail")
        
        # Make CorrelationEngine raise a database-like error
        mock_correlator = mock_correlation_engine_class.return_value
        mock_correlator.run.side_effect = RuntimeError("Database timeout during correlation")

        # --- Act & Assert ---
        with pytest.raises(RuntimeError, match="Database timeout during correlation"):
            service.ingest([item])

        # Session was rolled back and closed, NEVER committed
        mock_db_session.rollback.assert_called_once()
        mock_db_session.close.assert_called_once()
        mock_db_session.commit.assert_not_called()


# ---------------------------------------------------------------------------
# Removed: test_ingest_raw_skips_normalization_failures_and_continues
# The ingest_raw() method was removed during Phase D.1 cleanup.
# Normalization now happens in WazuhPoller, not in the ingestion service.
# ---------------------------------------------------------------------------
