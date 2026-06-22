from dataclasses import dataclass, field
from typing import List
from uuid import UUID

from app.models.attack_story import AttackStory
from app.schemas.correlation import EvidenceCluster


@dataclass(slots=True)
class CandidateStory:
    story: AttackStory
    score: int = 0
    hard_match_rules: List[str] = field(default_factory=list)


@dataclass(slots=True)
class OwnershipDecision:
    cluster: EvidenceCluster

    candidate_story_ids: List[UUID]

    winning_story_id: UUID | None

    outcome: str

    winning_score: int

    hard_match_rules_fired: List[str]

    rejection_reason: str | None = None