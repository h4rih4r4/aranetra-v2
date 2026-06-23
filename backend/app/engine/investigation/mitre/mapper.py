"""MITRE ATT&CK mapping component for the investigation pipeline.

ADR-008: Maps evidence to MITRE ATT&CK techniques using a static rule
registry (rules.py) with optional data JSONB field conditions.
Confidence is computed after deduplication from the merged evidence set.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional, Set
from uuid import UUID

from sqlalchemy.orm import Session

from app.engine.investigation.mitre.rules import MITRE_RULES, Rule, _data_matches
from app.models.attack_story import AttackStory, StoryEvidence, StoryMitreMapping
from app.models.evidence import Evidence


class MitreMapper:
    """Maps a persisted AttackStory to MITRE ATT&CK techniques.

    Loads StoryEvidence rows from the database, joins to Evidence for
    type and data JSONB, runs the static rule registry, deduplicates by
    technique_id, and computes confidence from the merged evidence set.

    The mapped story must already be flushed (have a PK assigned).
    The mapper flushes but does NOT commit — the caller owns the
    transaction boundary.
    """

    def __init__(self, session: Session, rules: Optional[List[Rule]] = None):
        """Initializes the MitreMapper.

        Args:
            session: An active SQLAlchemy Session.
            rules: Optional rule override for testing. Defaults to MITRE_RULES.
        """
        self._session = session
        self._rules = rules if rules is not None else MITRE_RULES

    def _query_story_evidence(self, story: AttackStory) -> List[StoryEvidence]:
        """Load StoryEvidence rows for a story."""
        return (
            self._session.query(StoryEvidence)
            .filter(StoryEvidence.story_id == story.id)
            .all()
        )

    def _resolve_evidence(
        self, evidence_ids: Set[UUID]
    ) -> Dict[UUID, Evidence]:
        """Load Evidence rows for a set of evidence IDs.

        Returns a dict mapping evidence_id to Evidence object.
        """
        rows = (
            self._session.query(Evidence)
            .filter(Evidence.id.in_(evidence_ids))
            .all()
        )
        return {row.id: row for row in rows}

    def _evaluate_rules(
        self, ev_type_str: str, ev_data: Dict
    ) -> Set[str]:
        """Run all rules against a single evidence item.

        Returns a set of technique_id values that matched.
        """
        from app.models.evidence import EvidenceType

        try:
            ev_type = EvidenceType(ev_type_str)
        except ValueError:
            return set()

        matching: Set[str] = set()
        for rule in self._rules:
            if rule.evidence_type != ev_type:
                continue
            if rule.data_conditions is not None:
                if not _data_matches(ev_data, rule.data_conditions):
                    continue
            matching.add(rule.technique_id)
        return matching

    def map_story(self, story: AttackStory) -> List[StoryMitreMapping]:
        """Run MITRE mapping rules against a persisted AttackStory.

        Args:
            story: A flushed AttackStory with a valid PK.

        Returns:
            A list of flushed StoryMitreMapping ORM instances.

        Raises:
            ValueError: If the story has not been persisted (no PK),
                or if evidence IDs cannot be resolved.
        """
        # Guard: story must be persisted
        if story.id is None:
            raise ValueError(
                "MitreMapper requires a persisted AttackStory with a valid "
                "primary key. The story must be flushed before mapping."
            )

        # Step 1: Load StoryEvidence rows
        story_evidence_rows = self._query_story_evidence(story)
        if not story_evidence_rows:
            return []

        total_evidence_count = len(story_evidence_rows)

        # Step 2: Resolve Evidence rows
        evidence_ids = {row.evidence_id for row in story_evidence_rows}
        evidence_map = self._resolve_evidence(evidence_ids)

        # Step 3: Run rules — collect technique_id -> set of evidence_id
        # Using defaultdict(set) so each evidence_id is counted once per technique
        technique_evidence: Dict[str, Set[UUID]] = defaultdict(set)

        for se_row in story_evidence_rows:
            ev = evidence_map.get(se_row.evidence_id)
            if ev is None:
                raise ValueError(
                    f"Evidence ID '{se_row.evidence_id}' referenced by "
                    f"StoryEvidence (story_id={story.id}) was not found in "
                    "the evidence table."
                )
            matching_techniques = self._evaluate_rules(ev.type, ev.data)
            for tech_id in matching_techniques:
                technique_evidence[tech_id].add(se_row.evidence_id)

        # Step 4: Deduplicate by technique_id and compute confidence
        # Confidence = len(merged_evidence_ids) / total_story_evidence_count
        mappings: List[StoryMitreMapping] = []
        for technique_id, evidence_id_set in technique_evidence.items():
            merged_ids = list(evidence_id_set)
            confidence = len(merged_ids) / total_evidence_count
            mapping = StoryMitreMapping(
                story_id=story.id,
                technique_id=technique_id,
                confidence=confidence,
                evidence_ids=merged_ids,
            )
            self._session.add(mapping)
            mappings.append(mapping)

        # Step 5: Flush so PKs are assigned
        self._session.flush()

        return mappings

    def refresh_mappings(
        self,
        story_id: UUID,
        db_session: Session,
    ) -> List[StoryMitreMapping]:
        """Delete and recreate MITRE mappings for a story after evidence has been appended.

        Intended for the Epic 10 APPENDED ownership path.  The caller has already
        rebuilt StoryEvidence rows via TimelineEngine.rebuild_story_timeline().
        This method re-evaluates all current StoryEvidence associations and
        replaces every StoryMitreMapping row in-place.

        Session contract (ADR-006):
            Does NOT commit.  Flushes once after all new rows are added.
            The caller owns the full transaction lifecycle.

        Args:
            story_id:   PK of the AttackStory whose mappings are to be refreshed.
            db_session: Active SQLAlchemy Session.  Injected explicitly because
                        MitreMapper may be constructed with a different session
                        than the one carrying the current transaction.

        Returns:
            List of newly flushed StoryMitreMapping ORM instances.
            Empty list when the story has no StoryEvidence rows.
        """
        # Step 1: Delete all existing mappings scoped strictly to this story.
        db_session.query(StoryMitreMapping).filter(
            StoryMitreMapping.story_id == story_id
        ).delete(synchronize_session="fetch")

        # Step 2: Load the real AttackStory so map_story() receives a correctly
        # typed argument.  Eliminates the previous SimpleNamespace proxy and
        # restores full type safety — if map_story() ever reads attributes
        # beyond .id the real ORM object will supply them correctly.
        story = db_session.get(AttackStory, story_id)
        if story is None:
            raise ValueError(
                f"AttackStory {story_id} not found. "
                "Cannot refresh MITRE mappings for a non-existent story."
            )

        # Step 3: Bind self._session to db_session for the duration of this
        # call so map_story() issues all queries and inserts through the same
        # transaction.  The finally block restores the original value
        # unconditionally — both on success and on any exception.
        original_session = self._session
        self._session = db_session
        try:
            mappings = self.map_story(story)
        finally:
            self._session = original_session

        return mappings