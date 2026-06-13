from sqlalchemy.orm import Session

from app.models.attack_story import AttackStory, StoryEvidence, StoryStatus
from app.models.explainability import StoryReasoning
from app.schemas.narrative import NarrativeResult
from app.schemas.timeline import InvestigationTimelineSchema


class StoryPersister:
    """Durably anchors generated narratives to the database."""

    @staticmethod
    def persist(result: NarrativeResult, timeline: InvestigationTimelineSchema, session: Session) -> AttackStory:
        """Persists a NarrativeResult as an AttackStory with its provenance mappings.

        Args:
            result: The validated NarrativeResult to persist.
            timeline: The originating InvestigationTimelineSchema.
            session: An active SQLAlchemy Session.

        Returns:
            The flushed (but not committed) AttackStory ORM instance.

        Raises:
            ValueError: If duplicate evidence_id values are found in the timeline.
        """
        # Guard against composite PK violation on StoryEvidence (R-05)
        seen_evidence_ids = set()
        for entry in timeline.entries:
            if entry.evidence_id in seen_evidence_ids:
                raise ValueError(
                    f"Duplicate evidence_id '{entry.evidence_id}' detected in timeline entries. "
                    "Cannot persist to StoryEvidence without violating composite primary key."
                )
            seen_evidence_ids.add(entry.evidence_id)

        # Create the AttackStory
        story = AttackStory(
            title=result.title,
            narrative=result.narrative,
            severity=result.severity,
            confidence=result.confidence,
            status=StoryStatus.draft,
            incident_id=None
        )

        session.add(story)
        session.flush()  # Obtain the generated story.id PK

        # Create StoryEvidence rows (1:1 mapping with timeline entries)
        for entry in timeline.entries:
            story_evidence = StoryEvidence(
                story_id=story.id,
                evidence_id=entry.evidence_id,
                sequence_order=entry.sequence_order
            )
            session.add(story_evidence)

        # Create StoryReasoning rows (1:1 mapping with claims)
        for claim in result.claims:
            story_reasoning = StoryReasoning(
                story_id=story.id,
                claim=claim.claim,
                confidence=claim.confidence,
                # Explicitly cast to list to ensure compatibility with SQLAlchemy ARRAY
                supporting_evidence_ids=list(claim.supporting_evidence_ids)
            )
            session.add(story_reasoning)

        # Flush all related rows to the database within the current transaction
        session.flush()

        return story
