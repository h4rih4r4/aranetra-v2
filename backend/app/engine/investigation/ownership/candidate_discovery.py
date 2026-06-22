from __future__ import annotations

from datetime import datetime, timedelta
from typing import List

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.attack_story import (
    AttackStory,
    InvestigationState,
)
from app.models.evidence import Evidence


class CandidateDiscovery:
    """
    ADR-012 Stage 1

    Find candidate investigations eligible to receive
    incoming evidence.
    """

    def __init__(self, correlation_window_hours: int = 2):
        self.correlation_window_hours = correlation_window_hours

    def discover(
        self,
        evidence: Evidence,
        session: Session,
    ) -> List[AttackStory]:
        """
        Returns candidate stories that:

        - are active/investigating
        - fall inside correlation window
        - share at least one dimension
        """

        cutoff = datetime.utcnow() - timedelta(
            hours=self.correlation_window_hours
        )

        candidates = (
            session.query(AttackStory)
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

        results: List[AttackStory] = []

        for story in candidates:
            if self._shares_dimension(
                story,
                evidence,
            ):
                results.append(story)

        return results

    def _shares_dimension(
        self,
        story: AttackStory,
        evidence: Evidence,
    ) -> bool:
        """
        Temporary implementation.

        ADR-012 requires:
        host_id
        user_id
        IP IOC
        hash IOC

        Real joins against StoryEvidence/Evidence
        arrive in the next iteration.
        """

        return True