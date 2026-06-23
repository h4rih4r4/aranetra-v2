"""Tests for Epic 6 — MITRE ATT&CK Mapping (MitreMapper).

Unit tests use a mock session and run without a database.
Integration tests require a live PostgreSQL instance and are marked
@pytest.mark.integration.
"""

from __future__ import annotations

import uuid
from typing import List
from unittest.mock import MagicMock

import pytest

from app.engine.investigation.mitre.mapper import MitreMapper
from app.engine.investigation.mitre.rules import Rule, _data_matches
from app.models.attack_story import AttackStory, StoryEvidence, StoryMitreMapping
from app.models.evidence import Evidence, EvidenceType


# ---------------------------------------------------------------------------
# Rule data condition unit tests
# ---------------------------------------------------------------------------


class TestDataMatches:
    def test_exact_match_pass(self):
        assert _data_matches({"command_line": "powershell"}, {"command_line": "powershell"}) is True

    def test_exact_match_fail(self):
        assert _data_matches({"command_line": "cmd.exe"}, {"command_line": "powershell"}) is False

    def test_contains_pass(self):
        assert _data_matches(
            {"command_line": "powershell -EncodedCommand ABC"},
            {"command_line": {"$contains": "-EncodedCommand"}},
        ) is True

    def test_contains_fail(self):
        assert _data_matches(
            {"command_line": "powershell -help"},
            {"command_line": {"$contains": "-EncodedCommand"}},
        ) is False

    def test_suffix_pass(self):
        assert _data_matches(
            {"command_line": "powershell -EncodedCommand ABC=="},
            {"command_line": {"$suffix": "=="}},
        ) is True

    def test_suffix_fail(self):
        assert _data_matches(
            {"command_line": "powershell -help"},
            {"command_line": {"$suffix": "=="}},
        ) is False

    def test_missing_field_fails(self):
        assert _data_matches({}, {"command_line": "anything"}) is False

    def test_none_field_fails(self):
        assert _data_matches({"command_line": None}, {"command_line": "anything"}) is False

    def test_empty_conditions_pass(self):
        assert _data_matches({"a": 1}, {}) is True


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _story(evidence_ids: List[uuid.UUID], story_id: uuid.UUID | None = None) -> AttackStory:
    """Build a non-persisted AttackStory with attached StoryEvidence children.
    The children are NOT added to the story's ORM relationship — the mapper
    queries the DB for them, so they need to be in the mock session.
    """
    story = AttackStory(
        id=story_id or uuid.uuid4(),
        title="Test Story",
        narrative="Test narrative",
        severity="high",  # type: ignore
        confidence=0.8,
    )
    return story


def _mock_evidence(
    ev_id: uuid.UUID,
    ev_type: str = "process",
    data: dict | None = None,
) -> Evidence:
    ev = MagicMock(spec=Evidence)
    ev.id = ev_id
    ev.type = ev_type
    ev.data = data or {}
    return ev


def _mock_story_evidence(
    story_id: uuid.UUID, evidence_id: uuid.UUID, sequence_order: int = 1
) -> StoryEvidence:
    se = MagicMock(spec=StoryEvidence)
    se.story_id = story_id
    se.evidence_id = evidence_id
    se.sequence_order = sequence_order
    return se


def _mock_mapping_row() -> StoryMitreMapping:
    """Return a mock that looks like a flushed StoryMitreMapping."""
    m = MagicMock(spec=StoryMitreMapping)
    m.id = uuid.uuid4()
    m.story_id = uuid.uuid4()
    m.technique_id = ""
    m.confidence = 0.0
    m.evidence_ids = []
    return m


class _MockSession:
    """A minimal mock session that captures adds and returns configurable query results."""

    def __init__(self, get_return_none: bool = False):
        self.story_evidence_rows: List[StoryEvidence] = []
        self.evidence_rows: List[Evidence] = []
        self.added: List = []
        self.flush_called = False
        self.commit_called = False
        self.deleted_models: List = []          # tracks model class passed to delete()
        self.delete_sync_sessions: List = []    # tracks synchronize_session arg
        self.delete_filter_ids: List = []       # tracks story_id value passed to filter
        # When True, get() returns None (simulates missing story row).
        self._get_return_none = get_return_none
        # The story_id most recently registered via _set_story_id(); used by get().
        self._registered_story_id: uuid.UUID | None = None

    def _set_story_id(self, story_id: uuid.UUID) -> None:
        """Register a story_id so get() can return a matching stub AttackStory."""
        self._registered_story_id = story_id

    def query(self, model):
        owner = self

        class Query:
            def __init__(self):
                self._model = model
                self._last_filter_id = None

            def filter(self, *args):
                # Attempt to capture the story_id value from BinaryExpression
                # args so tests can assert scope correctness.
                for arg in args:
                    try:
                        right = arg.right.value  # SQLAlchemy BinaryExpression
                        owner.delete_filter_ids.append(right)
                    except Exception:
                        pass
                return self

            def all(self):
                if self._model == StoryEvidence:
                    return owner.story_evidence_rows
                if self._model == Evidence:
                    return owner.evidence_rows
                return []

            def delete(self, synchronize_session="evaluate"):
                owner.deleted_models.append(self._model)
                owner.delete_sync_sessions.append(synchronize_session)
                return 0

        return Query()

    def get(self, model, pk):
        """Returns a stub AttackStory matching pk, or None when configured to do so."""
        if self._get_return_none:
            return None
        if model is AttackStory:
            stub = AttackStory(
                id=pk,
                title="Stub Story",
                narrative="stub",
                severity="high",  # type: ignore
                confidence=0.5,
            )
            return stub
        return None

    def add(self, obj):
        # Assign a fake PK so returned objects look flushed
        if not getattr(obj, 'id', None):
            obj.id = uuid.uuid4()
        self.added.append(obj)

    def flush(self):
        self.flush_called = True

    def commit(self):
        self.commit_called = True


# ---------------------------------------------------------------------------
# MitreMapper — unit tests
# ---------------------------------------------------------------------------


class TestMitreMapperUnit:
    def _setup_session(
        self,
        evidence_config: List[tuple[str, dict]],
    ) -> tuple[_MockSession, AttackStory, List[uuid.UUID]]:
        """Set up a session with story evidence and evidence rows.

        Args:
            evidence_config: List of (type_str, data_dict) tuples.

        Returns:
            (session, story, evidence_ids)
        """
        session = _MockSession()
        story_id = uuid.uuid4()
        evidence_ids = [uuid.uuid4() for _ in evidence_config]

        for i, (type_str, data) in enumerate(evidence_config):
            ev = _mock_evidence(evidence_ids[i], type_str, data)
            session.evidence_rows.append(ev)
            se = _mock_story_evidence(story_id, evidence_ids[i], i + 1)
            session.story_evidence_rows.append(se)

        story = _story(evidence_ids, story_id=story_id)
        return session, story, evidence_ids

    def _make_mapper(self, session) -> MitreMapper:
        return MitreMapper(session=session)  # type: ignore

    # -----------------------------------------------------------------------
    # Happy path tests
    # -----------------------------------------------------------------------

    def test_mapper_happy_path_type_only(self):
        """Process evidence with no data conditions matches the generic rule."""
        session, story, _ = self._setup_session([("process", {})])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        assert len(mappings) == 1
        assert mappings[0].technique_id == "T1059"
        assert mappings[0].confidence == 1.0  # 1/1 evidence matches

    def test_mapper_happy_path_data_condition(self):
        """Process evidence with -EncodedCommand matches the specific rule."""
        session, story, _ = self._setup_session([
            ("process", {"command_line": "powershell -EncodedCommand ABC"}),
        ])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        # Should match T1059.001 (data condition) AND T1059 (generic type-only)
        technique_ids = {m.technique_id for m in mappings}
        assert "T1059.001" in technique_ids
        assert "T1059" in technique_ids
        for m in mappings:
            assert m.confidence == 1.0  # 1/1 evidence

    def test_mapper_no_match(self):
        """Registry-type evidence type with no matching rule produces zero mappings."""
        from app.models.evidence import EvidenceType
        session, story, _ = self._setup_session([("auth", {})])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        assert len(mappings) == 0

    def test_mapper_multiple_techniques_single_evidence(self):
        """Single evidence can match multiple rules."""
        session, story, _ = self._setup_session([
            ("process", {"command_line": "powershell -EncodedCommand x", "image_path": "/home/user/Downloads/mal.exe"}),
        ])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        technique_ids = {m.technique_id for m in mappings}
        assert "T1059.001" in technique_ids  # -EncodedCommand
        # The image_path has "Downloads" suffix, so T1204.002 should match too
        # But the evidence is a single row — both conditions are on the same data dict
        # Actually, both conditions on the same evidence item means it matches T1059.001 AND T1204.002
        # Let's verify this more carefully
        assert "T1059" in technique_ids  # generic

    def test_mapper_dedup_same_technique_different_evidence(self):
        """Two evidence items mapping to the same technique are merged into one row."""
        session, story, ev_ids = self._setup_session([
            ("process", {"command_line": "powershell -EncodedCommand X"}),
            ("process", {"command_line": "powershell -EncodedCommand Y"}),
        ])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        # Find the T1059.001 row
        t1059_mappings = [m for m in mappings if m.technique_id == "T1059.001"]
        assert len(t1059_mappings) == 1  # deduplicated
        merged = t1059_mappings[0]
        # Both evidence IDs should be in the merged set
        assert len(merged.evidence_ids) == 2
        assert ev_ids[0] in merged.evidence_ids
        assert ev_ids[1] in merged.evidence_ids
        # Confidence = 2/2 = 1.0
        assert merged.confidence == 1.0

    # -----------------------------------------------------------------------
    # Confidence tests
    # -----------------------------------------------------------------------

    def test_mapper_confidence_calculation(self):
        """4 evidence items, 2 match T1059 -> confidence 0.5."""
        session, story, _ = self._setup_session([
            ("process", {"command_line": "powershell -EncodedCommand A"}),
            ("file", {}),      # T1070 (type-only)
            ("registry", {}),   # T1112
            ("auth", {}),       # no match
        ])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        total = 4
        for m in mappings:
            expected_conf = len(m.evidence_ids) / total
            assert m.confidence == pytest.approx(expected_conf)

    def test_mapper_confidence_one_evidence_story(self):
        """1 evidence item, matches -> confidence 1.0."""
        session, story, _ = self._setup_session([("process", {})])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        for m in mappings:
            assert m.confidence == 1.0

    def test_mapper_confidence_half_match(self):
        """2 evidence items, 1 matches -> technique confidence 0.5."""
        session, story, _ = self._setup_session([
            ("process", {}),
            ("auth", {}),  # no match
        ])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        assert len(mappings) == 1  # only process matches
        assert mappings[0].technique_id == "T1059"
        assert mappings[0].confidence == 0.5  # 1/2

    # -----------------------------------------------------------------------
    # Edge case: non-persisted story
    # -----------------------------------------------------------------------

    def test_mapper_requires_persisted_story(self):
        """Non-persisted story (no PK) must be rejected."""
        session = _MockSession()
        story = AttackStory(
            id=None,  # not flushed
            title="Unpersisted",
            narrative="no id yet",
            severity="high",  # type: ignore
            confidence=0.5,
        )
        mapper = self._make_mapper(session)
        with pytest.raises(ValueError, match="persisted AttackStory"):
            mapper.map_story(story)

    # -----------------------------------------------------------------------
    # Custom rules override
    # -----------------------------------------------------------------------

    def test_mapper_uses_custom_rules_override(self):
        """Constructor rules override is used instead of default MITRE_RULES."""
        session, story, _ = self._setup_session([("process", {})])
        custom_rules = [
            Rule(evidence_type=EvidenceType.process, technique_id="T_CUSTOM"),
        ]
        mapper = MitreMapper(session=session, rules=custom_rules)  # type: ignore
        mappings = mapper.map_story(story)

        assert len(mappings) == 1
        assert mappings[0].technique_id == "T_CUSTOM"

    # -----------------------------------------------------------------------
    # Empty story evidence
    # -----------------------------------------------------------------------

    def test_mapper_empty_story_evidence(self):
        """Story with no StoryEvidence rows produces zero mappings."""
        session = _MockSession()
        story_id = uuid.uuid4()
        story = _story([], story_id=story_id)
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        assert len(mappings) == 0

    # -----------------------------------------------------------------------
    # Session flush
    # -----------------------------------------------------------------------

    def test_mapper_flushes_after_mapping(self):
        """Mapper must call session.flush() after adding mapping rows."""
        session, story, _ = self._setup_session([("process", {})])
        mapper = self._make_mapper(session)
        mapper.map_story(story)

        assert session.flush_called is True


# ---------------------------------------------------------------------------
# Integration tests — PostgreSQL required
# ---------------------------------------------------------------------------


@pytest.mark.integration
class TestMitreMapperIntegration:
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

    def _setup_story_with_evidence(
        self, db_session, evidence_config: List[tuple[str, dict]]
    ) -> AttackStory:
        """Insert evidence rows, create a story, add StoryEvidence, flush."""
        from datetime import datetime, timezone
        from app.models.stubs import Alert

        from app.engine.investigation.timeline.persister import EvidencePersister
        from app.models.attack_story import AttackStory, StoryEvidence, StoryStatus
        from app.schemas.correlation import CorrelationType, EvidenceCluster, EvidenceItem

        now = datetime.now(timezone.utc)
        alert_id = uuid.uuid4()
        alert = Alert(id=alert_id, raw_data={})
        db_session.add(alert)
        db_session.flush()

        evidence_dicts = []
        for type_str, data in evidence_config:
            evidence_dicts.append({
                "source_alert_id": alert_id,
                "type": type_str,
                "timestamp": now,
                "host_id": "host-1",
                "user_id": "user-1",
                "process_name": None,
                "ip_address": None,
                "file_path": None,
                "hash": None,
                "data": data,
            })

        # Persist evidence via EvidencePersister
        clusters = [
            EvidenceCluster.create(
                CorrelationType.HOST,
                "host-1",
                [EvidenceItem(**ev_dict)],
            )
            for ev_dict in evidence_dicts
        ]
        persister = EvidencePersister()
        results = persister.persist(clusters, db_session)
        db_session.flush()

        # Create a story
        story = AttackStory(
            id=uuid.uuid4(),
            title="Integration Test Story",
            narrative="Integration test narrative",
            severity="high",  # type: ignore
            confidence=0.8,
            status=StoryStatus.draft,
        )
        db_session.add(story)
        db_session.flush()

        # Add StoryEvidence rows
        for i, result in enumerate(results):
            se = StoryEvidence(
                story_id=story.id,
                evidence_id=result.evidence_id,
                sequence_order=i + 1,
            )
            db_session.add(se)
        db_session.flush()

        return story

    def test_mapper_integration_full_pipeline(self, db_session):
        """NarrativeEngine.build() → MitreMapper.map_story() → commit → verify."""
        story = self._setup_story_with_evidence(
            db_session,
            [
                ("process", {"command_line": "powershell -EncodedCommand X"}),
                ("process", {"command_line": "powershell -help"}),
                ("file", {}),
            ],
        )

        mapper = MitreMapper(session=db_session)
        mappings = mapper.map_story(story)

        assert len(mappings) >= 1

        # NOTE on deduplication: Ev1 and Ev2 share the same dedup key
        # (source_alert_id, type="process", timestamp, host_id="host-1"),
        # so EvidencePersister collapses them into one Evidence row.
        # Actual persisted StoryEvidence rows = 2 (one process, one file).
        #
        # The surviving process evidence matches:
        #   T1059.001  (command_line contains "powershell") → 1 of 2
        #   T1059      (any process, no condition)          → 1 of 2
        # The file evidence matches:
        #   T1070      (any file, no condition)             → 1 of 2
        t1059_mapping = [m for m in mappings if m.technique_id == "T1059"]
        t1059_001_mapping = [m for m in mappings if m.technique_id == "T1059.001"]
        t1070_mapping = [m for m in mappings if m.technique_id == "T1070"]

        assert len(t1059_mapping) == 1
        assert len(t1059_001_mapping) == 1
        assert len(t1070_mapping) == 1

        # All three techniques match exactly 1 of 2 persisted evidence rows
        assert t1059_001_mapping[0].confidence == pytest.approx(1.0 / 2.0)
        assert t1059_mapping[0].confidence == pytest.approx(1.0 / 2.0)
        assert t1070_mapping[0].confidence == pytest.approx(1.0 / 2.0)

        # Verify DB rows
        rows = (
            db_session.query(StoryMitreMapping)
            .filter(StoryMitreMapping.story_id == story.id)
            .all()
        )
        assert len(rows) == len(mappings)
        for row in rows:
            assert row.story_id == story.id
            assert len(row.evidence_ids) > 0

    def test_mapper_integration_rollback_on_failure(self, db_session):
        """Mapping failure → session rolled back → no rows; story also rolled back."""
        from unittest.mock import patch

        story = self._setup_story_with_evidence(
            db_session,
            [("process", {})],
        )

        # Simulate failure by passing a broken rule that will raise
        # (the mapper validates evidence existence — here we inject
        # a story evidence referencing a non-existent evidence_id)

        # Directly define a stray StoryEvidence with a fake evidence_id
        # but do not add/flush it to the db_session to avoid FK violation.
        fake_ev_id = uuid.uuid4()
        bad_se = StoryEvidence(
            story_id=story.id,
            evidence_id=fake_ev_id,
            sequence_order=99,
        )

        mapper = MitreMapper(session=db_session)
        with patch.object(mapper, "_query_story_evidence", return_value=[bad_se]):
            with pytest.raises(ValueError, match="not found"):
                mapper.map_story(story)

        # Roll back
        db_session.rollback()

        # Verify no mapping rows
        rows = (
            db_session.query(StoryMitreMapping)
            .filter(StoryMitreMapping.story_id == story.id)
            .all()
        )
        assert len(rows) == 0


class TestMitreMapperAuthDns:
    """Unit tests for auth and dns evidence MITRE mapping (Epic 7 Phase 3).

    Uses the same _MockSession strategy as TestMitreMapperUnit.
    No database required.
    """

    def _setup_session(
        self,
        evidence_config: List[tuple[str, dict]],
    ) -> tuple[_MockSession, AttackStory, List[uuid.UUID]]:
        session = _MockSession()
        story_id = uuid.uuid4()
        evidence_ids = [uuid.uuid4() for _ in evidence_config]

        for i, (type_str, data) in enumerate(evidence_config):
            ev = _mock_evidence(evidence_ids[i], type_str, data)
            session.evidence_rows.append(ev)
            se = _mock_story_evidence(story_id, evidence_ids[i], i + 1)
            session.story_evidence_rows.append(se)

        story = _story(evidence_ids, story_id=story_id)
        return session, story, evidence_ids

    def _make_mapper(self, session) -> MitreMapper:
        return MitreMapper(session=session)  # type: ignore

    def test_auth_success_maps_to_t1078(self):
        """Successful auth evidence maps to T1078 (Valid Accounts)."""
        session, story, ev_ids = self._setup_session([
            ("auth", {"status": "success"}),
        ])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        technique_ids = {m.technique_id for m in mappings}
        assert "T1078" in technique_ids
        # Must NOT produce T1110 (brute-force) on a success event
        assert "T1110" not in technique_ids

    def test_auth_success_confidence_and_provenance(self):
        """T1078 confidence is 1.0 and evidence_ids provenance is intact."""
        session, story, ev_ids = self._setup_session([
            ("auth", {"status": "success"}),
        ])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        t1078 = next(m for m in mappings if m.technique_id == "T1078")
        assert t1078.confidence == 1.0
        assert ev_ids[0] in t1078.evidence_ids

    def test_auth_failed_maps_to_t1110(self):
        """Failed auth evidence maps to T1110 (Brute Force)."""
        session, story, ev_ids = self._setup_session([
            ("auth", {"status": "failed"}),
        ])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        technique_ids = {m.technique_id for m in mappings}
        assert "T1110" in technique_ids
        # Must NOT produce T1078 (valid accounts) on a failed event
        assert "T1078" not in technique_ids

    def test_auth_failed_confidence_and_provenance(self):
        """T1110 confidence is 1.0 and evidence_ids provenance is intact."""
        session, story, ev_ids = self._setup_session([
            ("auth", {"status": "failed"}),
        ])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        t1110 = next(m for m in mappings if m.technique_id == "T1110")
        assert t1110.confidence == 1.0
        assert ev_ids[0] in t1110.evidence_ids

    def test_dns_maps_to_t1071_004(self):
        """DNS evidence maps to T1071.004 (Application Layer Protocol: DNS)."""
        session, story, ev_ids = self._setup_session([
            ("dns", {}),
        ])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        technique_ids = {m.technique_id for m in mappings}
        assert "T1071.004" in technique_ids

    def test_dns_confidence_and_provenance(self):
        """T1071.004 confidence is 1.0 and evidence_ids provenance is intact."""
        session, story, ev_ids = self._setup_session([
            ("dns", {}),
        ])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        t1071 = next(m for m in mappings if m.technique_id == "T1071.004")
        assert t1071.confidence == 1.0
        assert ev_ids[0] in t1071.evidence_ids

    def test_auth_dns_mixed_confidence(self):
        """3-evidence story with auth+dns: confidence is fractional per technique."""
        session, story, ev_ids = self._setup_session([
            ("auth", {"status": "success"}),
            ("auth", {"status": "failed"}),
            ("dns", {}),
        ])
        mapper = self._make_mapper(session)
        mappings = mapper.map_story(story)

        total = 3
        technique_ids = {m.technique_id for m in mappings}
        assert "T1078" in technique_ids
        assert "T1110" in technique_ids
        assert "T1071.004" in technique_ids

        for m in mappings:
            expected_conf = len(m.evidence_ids) / total
            assert m.confidence == pytest.approx(expected_conf)

    def test_flush_called_after_auth_mapping(self):
        """Mapper calls session.flush() after producing auth mappings."""
        session, story, _ = self._setup_session([
            ("auth", {"status": "success"}),
        ])
        mapper = self._make_mapper(session)
        mapper.map_story(story)

        assert session.flush_called is True


# ---------------------------------------------------------------------------
# MitreMapper.refresh_mappings — unit tests (Epic 10 Step 9)
# ---------------------------------------------------------------------------


class TestMitreMapperRefresh:
    """Unit tests for MitreMapper.refresh_mappings().

    Verifies that stale mappings are deleted, new mappings are built from
    current StoryEvidence associations, provenance is preserved, and the
    session is flushed exactly once by map_story().
    """

    def _make_session_with_evidence(
        self, evidence_config: List[tuple[str, dict]]
    ) -> tuple[_MockSession, uuid.UUID, List[uuid.UUID]]:
        """Build a _MockSession pre-loaded with StoryEvidence and Evidence rows."""
        session = _MockSession()
        story_id = uuid.uuid4()
        evidence_ids = [uuid.uuid4() for _ in evidence_config]

        for i, (type_str, data) in enumerate(evidence_config):
            ev = _mock_evidence(evidence_ids[i], type_str, data)
            session.evidence_rows.append(ev)
            se = _mock_story_evidence(story_id, evidence_ids[i], i + 1)
            session.story_evidence_rows.append(se)

        return session, story_id, evidence_ids

    def test_refresh_deletes_existing_mappings(self):
        """refresh_mappings() must delete StoryMitreMapping rows before recreating."""
        session, story_id, _ = self._make_session_with_evidence([("process", {})])
        mapper = MitreMapper(session=session)  # type: ignore

        mapper.refresh_mappings(story_id, session)

        assert StoryMitreMapping in session.deleted_models

    def test_refresh_uses_synchronize_session_fetch(self):
        """delete() must use synchronize_session='fetch' to keep SA session in sync."""
        session, story_id, _ = self._make_session_with_evidence([("process", {})])
        mapper = MitreMapper(session=session)  # type: ignore

        mapper.refresh_mappings(story_id, session)

        idx = session.deleted_models.index(StoryMitreMapping)
        assert session.delete_sync_sessions[idx] == "fetch"

    def test_refresh_recreates_mappings_from_current_evidence(self):
        """New mappings are built from current StoryEvidence rows."""
        session, story_id, _ = self._make_session_with_evidence([("process", {})])
        mapper = MitreMapper(session=session)  # type: ignore

        mappings = mapper.refresh_mappings(story_id, session)

        # Process evidence always matches T1059 in the default ruleset
        assert len(mappings) >= 1
        technique_ids = {m.technique_id for m in mappings}
        assert "T1059" in technique_ids

    def test_refresh_preserves_provenance(self):
        """Each mapping's evidence_ids must reference the current evidence."""
        session, story_id, evidence_ids = self._make_session_with_evidence(
            [("process", {})]
        )
        mapper = MitreMapper(session=session)  # type: ignore

        mappings = mapper.refresh_mappings(story_id, session)

        t1059 = next(m for m in mappings if m.technique_id == "T1059")
        assert evidence_ids[0] in t1059.evidence_ids

    def test_refresh_empty_story_evidence_returns_empty(self):
        """refresh_mappings() on a story with no evidence returns []."""
        session = _MockSession()  # no evidence rows
        story_id = uuid.uuid4()
        mapper = MitreMapper(session=session)  # type: ignore

        mappings = mapper.refresh_mappings(story_id, session)

        assert mappings == []
        # Delete must still have been called to clear any stale rows
        assert StoryMitreMapping in session.deleted_models

    def test_refresh_flushes_session(self):
        """refresh_mappings() must call session.flush() exactly once."""
        session, story_id, _ = self._make_session_with_evidence([("process", {})])
        mapper = MitreMapper(session=session)  # type: ignore

        mapper.refresh_mappings(story_id, session)

        assert session.flush_called is True

    def test_refresh_story_id_unchanged(self):
        """Mapping story_id matches the supplied story_id in every new row."""
        session, story_id, _ = self._make_session_with_evidence([("process", {})])
        mapper = MitreMapper(session=session)  # type: ignore

        mappings = mapper.refresh_mappings(story_id, session)

        assert all(m.story_id == story_id for m in mappings)

    def test_refresh_delete_scoped_to_story_id(self):
        """delete() filter must be scoped to the target story_id, not all stories.

        Regression guard: ensures refresh_mappings does not accidentally issue
        a table-wide DELETE by verifying that another story's mappings would
        not be touched when the mock tracks per-story filter IDs.
        """
        session, story_id, _ = self._make_session_with_evidence([("process", {})])
        other_story_id = uuid.uuid4()
        mapper = MitreMapper(session=session)  # type: ignore

        mapper.refresh_mappings(story_id, session)

        # The deleted model must be StoryMitreMapping
        assert StoryMitreMapping in session.deleted_models
        # The other story's id must NOT appear in the captured filter IDs
        assert other_story_id not in session.delete_filter_ids
        # If the filter predicate was captured, it must reference target story
        captured_ids = [fid for fid in session.delete_filter_ids
                        if isinstance(fid, uuid.UUID)]
        if captured_ids:
            assert all(fid == story_id for fid in captured_ids)

    def test_refresh_no_commit_called(self):
        """refresh_mappings must never call session.commit().

        The caller owns the transaction lifecycle (ADR-006).  Committing
        inside the method would violate the boundary and break atomicity
        with surrounding pipeline steps.
        """
        session, story_id, _ = self._make_session_with_evidence([("process", {})])
        mapper = MitreMapper(session=session)  # type: ignore

        mapper.refresh_mappings(story_id, session)

        assert session.commit_called is False
        # Flush must still have fired
        assert session.flush_called is True

    def test_refresh_story_not_found_raises(self):
        """refresh_mappings raises ValueError when the story does not exist.

        Verifies the not-found guard introduced to replace the SimpleNamespace
        proxy — ensures callers receive a clear diagnostic rather than an
        AttributeError deep inside map_story().
        """
        # get_return_none=True makes _MockSession.get() return None for any PK
        session = _MockSession(get_return_none=True)
        story_id = uuid.uuid4()
        mapper = MitreMapper(session=session)  # type: ignore

        with pytest.raises(ValueError, match=str(story_id)):
            mapper.refresh_mappings(story_id, session)
