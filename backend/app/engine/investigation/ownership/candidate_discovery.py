from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.attack_story import (
    AttackStory,
    InvestigationState,
    StoryEvidence,
)
from app.models.evidence import Evidence
from app.schemas.correlation import EvidenceCluster


class CandidateDiscovery:
    """
    ADR-012 Stage 1

    Find candidate investigations eligible to receive
    incoming evidence cluster.
    """

    def __init__(self, correlation_window_hours: int = 2):
        self.correlation_window_hours = correlation_window_hours

    def discover(
        self,
        cluster: EvidenceCluster,
        session: Session,
    ) -> List[AttackStory]:
        """
        Returns candidate stories that:

        - are active/investigating
        - fall inside correlation window (updated_at >= UTC cutoff)
        - share at least one dimension (host_id, user_id, ip_address, hash)
          with any evidence item in the cluster.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(
            hours=self.correlation_window_hours
        )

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
            return []

        candidates = (
            session.query(AttackStory)
            .join(StoryEvidence, AttackStory.id == StoryEvidence.story_id)
            .join(Evidence, StoryEvidence.evidence_id == Evidence.id)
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
            .filter(
                or_(*conditions)
            )
            .distinct()
            .all()
        )

        return candidates