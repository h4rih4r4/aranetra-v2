from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.attack_story import AttackStory, InvestigationState, StoryEvidence
from app.models.evidence import Evidence
from app.engine.investigation.ownership.candidate_discovery import CandidateDiscovery
from app.engine.investigation.ownership.hard_match import HardMatchEvaluator
from app.engine.investigation.ownership.scoring import ScoringEngine
from app.engine.investigation.ownership.types import CandidateStory, OwnershipDecision
from app.schemas.correlation import EvidenceCluster


class OwnershipEngine:
    """
    ADR-012 Ownership Engine

    Orchestrates candidate discovery, hard match evaluation, scoring,
    and final ownership determination for incoming evidence clusters.
    """

    def __init__(self, correlation_window_hours: int = 2):
        self.correlation_window_hours = correlation_window_hours
        self.discovery = CandidateDiscovery(correlation_window_hours)
        self.hard_matcher = HardMatchEvaluator()
        self.scorer = ScoringEngine()

    def determine_ownership(
        self,
        cluster: EvidenceCluster,
        session: Session,
    ) -> OwnershipDecision:
        """
        Determines the ownership of the incoming evidence cluster.
        Returns an OwnershipDecision structure indicating whether the cluster
        should be appended to an existing investigation or if a new one is required.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(hours=self.correlation_window_hours)

        # Stage 1: Candidate Discovery
        # Retrieve all active/investigating stories within the window to populate candidate_story_ids
        all_active_stories = (
            session.query(AttackStory.id)
            .filter(
                AttackStory.investigation_state.in_(
                    [
                        InvestigationState.active,
                        InvestigationState.investigating,
                    ]
                )
            )
            .filter(
                AttackStory.updated_at >= cutoff
            )
            .all()
        )
        candidate_story_ids = [row[0] for row in all_active_stories]

        # Get candidates sharing at least one dimension
        candidates = self.discovery.discover(cluster, session)

        if not candidates:
            # Reconstruct rejection reason
            rejection_reason = self._determine_rejection_reason(cluster, cutoff, session)
            return OwnershipDecision(
                cluster=cluster,
                candidate_story_ids=candidate_story_ids,
                winning_story_id=None,
                outcome="new_investigation",
                winning_score=0,
                hard_match_rules_fired=[],
                rejection_reason=rejection_reason,
            )

        # Stage 2: Hard Match Evaluation
        matched_candidates = self.hard_matcher.evaluate(candidates, cluster, session)

        if not matched_candidates:
            return OwnershipDecision(
                cluster=cluster,
                candidate_story_ids=candidate_story_ids,
                winning_story_id=None,
                outcome="new_investigation",
                winning_score=0,
                hard_match_rules_fired=[],
                rejection_reason="no_hard_match",
            )

        # Stage 3 & 4: Scoring and Tie-breaking
        winner = self.scorer.score_candidates(matched_candidates, cluster, session)

        if not winner:
            return OwnershipDecision(
                cluster=cluster,
                candidate_story_ids=candidate_story_ids,
                winning_story_id=None,
                outcome="new_investigation",
                winning_score=0,
                hard_match_rules_fired=[],
                rejection_reason="no_hard_match",
            )

        # Stage 5: Rejection Rules
        # Eligible state check
        if winner.story.investigation_state not in [
            InvestigationState.active,
            InvestigationState.investigating,
        ]:
            return OwnershipDecision(
                cluster=cluster,
                candidate_story_ids=candidate_story_ids,
                winning_story_id=None,
                outcome="new_investigation",
                winning_score=0,
                hard_match_rules_fired=[],
                rejection_reason="all_candidates_terminal",
            )

        # Correlation window check
        if winner.story.updated_at < cutoff:
            return OwnershipDecision(
                cluster=cluster,
                candidate_story_ids=candidate_story_ids,
                winning_story_id=None,
                outcome="new_investigation",
                winning_score=0,
                hard_match_rules_fired=[],
                rejection_reason="window_exceeded",
            )

        # Score zero check (configuration error safeguard)
        if winner.score == 0:
            return OwnershipDecision(
                cluster=cluster,
                candidate_story_ids=candidate_story_ids,
                winning_story_id=None,
                outcome="new_investigation",
                winning_score=0,
                hard_match_rules_fired=[],
                rejection_reason="score_zero",
            )

        # Map internal detailed match rule names to database rules (e.g. HM-01:hash -> HM-01)
        db_rules = sorted(list(set(r.split(":")[0] for r in winner.hard_match_rules)))

        return OwnershipDecision(
            cluster=cluster,
            candidate_story_ids=candidate_story_ids,
            winning_story_id=winner.story.id,
            outcome="appended",
            winning_score=winner.score,
            hard_match_rules_fired=db_rules,
            rejection_reason=None,
        )

    def _determine_rejection_reason(
        self,
        cluster: EvidenceCluster,
        cutoff: datetime,
        session: Session,
    ) -> str:
        """
        Determines the correct rejection reason when no candidates were discovered.
        """
        hosts = {item.host_id for item in cluster.evidence_items if item.host_id}
        users = {item.user_id for item in cluster.evidence_items if item.user_id}
        ips = {item.ip_address for item in cluster.evidence_items if item.ip_address}
        hashes = {item.hash for item in cluster.evidence_items if item.hash}

        conditions = []
        if hosts:
            conditions.append(Evidence.host_id.in_(hosts))
        if users:
            conditions.append(Evidence.user_id.in_(users))
        if ips:
            conditions.append(Evidence.ip_address.in_(ips))
        if hashes:
            conditions.append(Evidence.hash.in_(hashes))

        if not conditions:
            return "no_hard_match"

        any_matching_stories = (
            session.query(AttackStory)
            .join(StoryEvidence, AttackStory.id == StoryEvidence.story_id)
            .join(Evidence, StoryEvidence.evidence_id == Evidence.id)
            .filter(or_(*conditions))
            .distinct()
            .all()
        )

        if not any_matching_stories:
            return "no_hard_match"

        # Check if they are all in terminal states
        terminal_states = [
            InvestigationState.false_positive,
            InvestigationState.mitigated,
            InvestigationState.closed,
            InvestigationState.archived,
            InvestigationState.merged,
        ]
        if all(s.investigation_state in terminal_states for s in any_matching_stories):
            return "all_candidates_terminal"

        # Check if they are all outside the correlation window
        if all(s.updated_at < cutoff for s in any_matching_stories):
            return "window_exceeded"

        return "no_hard_match"
