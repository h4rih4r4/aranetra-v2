from __future__ import annotations

import uuid
from typing import List

from pydantic import BaseModel, Field

from app.models.attack_story import IncidentSeverity


class ClaimResult(BaseModel):
    """A single AI-generated claim backed by one or more evidence items.

    Produced by BaseAIClient.generate() and consumed by NarrativeValidator
    and StoryPersister. Maps 1-to-1 to a StoryReasoning row.

    Contracts (enforced by NarrativeValidator before any DB write):
    - claim must be non-empty.
    - confidence must be in [0.0, 1.0].
    - supporting_evidence_ids must be non-empty and contain only UUIDs
      that exist in the originating InvestigationTimelineSchema.entries.
    """

    claim: str = Field(
        ...,
        min_length=1,
        description="Non-empty prose claim. Maps to StoryReasoning.claim.",
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Per-claim confidence score. Maps to StoryReasoning.confidence.",
    )
    supporting_evidence_ids: List[uuid.UUID] = Field(
        ...,
        min_length=1,
        description=(
            "Non-empty list of evidence_id values that justify this claim. "
            "Every UUID must exist in the originating timeline's entries. "
            "Maps to StoryReasoning.supporting_evidence_ids."
        ),
    )


class NarrativeResult(BaseModel):
    """Structured output produced by BaseAIClient.generate().

    Consumed by NarrativeValidator (validation) and StoryPersister
    (persistence). Not persisted directly — its fields are mapped to
    AttackStory, StoryEvidence, and StoryReasoning rows.

    Contracts (enforced by NarrativeValidator before any DB write):
    - title must be non-empty.
    - narrative must be non-empty and at most 50,000 characters.
    - severity must be a valid IncidentSeverity value.
    - confidence must be in [0.0, 1.0].
    - claims must be non-empty; each ClaimResult must satisfy its own contracts.
    """

    title: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Non-empty story title. Maps to AttackStory.title.",
    )
    narrative: str = Field(
        ...,
        min_length=1,
        description=(
            "Human-readable prose describing the attack sequence. "
            "Maps to AttackStory.narrative. "
            "Maximum 50,000 characters enforced by NarrativeValidator."
        ),
    )
    severity: IncidentSeverity = Field(
        ...,
        description="Attack severity classification. Maps to AttackStory.severity.",
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description=(
            "Overall story confidence, derived as the arithmetic mean of "
            "ClaimResult.confidence values. Maps to AttackStory.confidence."
        ),
    )
    claims: List[ClaimResult] = Field(
        ...,
        min_length=1,
        description=(
            "Non-empty list of AI-generated claims. Each maps to one "
            "StoryReasoning row. At least one claim is required."
        ),
    )
