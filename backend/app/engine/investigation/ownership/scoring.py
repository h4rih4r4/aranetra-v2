from __future__ import annotations

from typing import List

from sqlalchemy.orm import Session

from app.models.attack_story import AttackStory, StoryEvidence
from app.models.evidence import Evidence
from app.engine.investigation.ownership.types import CandidateStory
from app.schemas.correlation import EvidenceCluster


class ScoringEngine:
    """
    ADR-012 Stage 3 & 4

    Scores candidate stories based on hard match rules and dimensional similarity
    (same user_id, same host_id). Applies deterministic tie-break rules:
    1. Most recent updated_at timestamp wins.
    2. Lexicographically smaller UUID wins.
    """

    def score_candidates(
        self,
        candidates: List[CandidateStory],
        incoming: EvidenceCluster,
        session: Session,
    ) -> CandidateStory | None:
        """
        Calculates scores for all candidates and returns the winning candidate.
        If candidates list is empty, returns None.
        """
        if not candidates:
            return None

        # Step 1: Compute scores for each candidate
        for candidate in candidates:
            score = 0

            # Hard Match points
            if "HM-01:hash" in candidate.hard_match_rules:
                score += 50
            if "HM-01:ip" in candidate.hard_match_rules:
                score += 40
            if "HM-02" in candidate.hard_match_rules:
                score += 30
            if "HM-03" in candidate.hard_match_rules:
                score += 50

            # Query the story's evidence to check dimensional matches (user_id and host_id)
            story_evidence = (
                session.query(Evidence)
                .join(StoryEvidence, Evidence.id == StoryEvidence.evidence_id)
                .filter(StoryEvidence.story_id == candidate.story.id)
                .all()
            )

            # Same user_id (+10)
            cluster_users = {item.user_id for item in incoming.evidence_items if item.user_id}
            if cluster_users:
                if any(e.user_id in cluster_users for e in story_evidence):
                    score += 10

            # Same host_id (+10)
            cluster_hosts = {item.host_id for item in incoming.evidence_items if item.host_id}
            if cluster_hosts:
                if any(e.host_id in cluster_hosts for e in story_evidence):
                    score += 10

            candidate.score = score

        # Step 2: Sort candidates deterministically to find the winner
        # Sort keys:
        # 1. Score (descending) -> negated candidate.score
        # 2. updated_at (descending) -> negated timestamp
        # 3. UUID (ascending) -> string representation of story.id
        def get_sort_key(c: CandidateStory):
            ts = c.story.updated_at.timestamp() if c.story.updated_at else 0.0
            return (-c.score, -ts, str(c.story.id))

        sorted_candidates = sorted(candidates, key=get_sort_key)
        return sorted_candidates[0]
