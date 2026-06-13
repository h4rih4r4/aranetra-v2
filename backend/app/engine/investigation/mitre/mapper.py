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