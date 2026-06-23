from typing import Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.engine.investigation.narrative.client import BaseAIClient, RuleBasedAIClient
from app.engine.investigation.narrative.validator import NarrativeValidator
from app.engine.investigation.narrative.persister import StoryPersister
from app.models.attack_story import AttackStory
from app.schemas.timeline import InvestigationTimelineSchema


class NarrativeEngine:
    """Orchestrates the narrative generation pipeline: Generation, Validation, and Persistence."""

    def __init__(
        self,
        ai_client: Optional[BaseAIClient] = None,
        validator: Optional[NarrativeValidator] = None,
        persister: Optional[StoryPersister] = None,
    ):
        """Initializes the NarrativeEngine with dependencies.

        Args:
            ai_client: An instance of BaseAIClient interface (defaults to RuleBasedAIClient).
            validator: An instance of NarrativeValidator.
            persister: An instance of StoryPersister.
        """
        self._ai_client = ai_client or RuleBasedAIClient()
        self._validator = validator or NarrativeValidator()
        self._persister = persister or StoryPersister()

    def build(self, timeline: InvestigationTimelineSchema, db_session: Session) -> AttackStory:
        """Runs the three-phase narrative engine pipeline.

        Args:
            timeline: The InvestigationTimelineSchema to process.
            db_session: The active SQLAlchemy Session to use for flushing DB records.

        Returns:
            The flushed (but not committed) AttackStory ORM instance.
        """
        # Step 1: Generation
        result = self._ai_client.generate(timeline)

        # Step 2: Validation
        self._validator.validate(result, timeline)

        # Step 3: Persistence
        story = self._persister.persist(result, timeline, db_session)

        # Step 4: Return
        return story

    def regenerate_story(
        self,
        story_id: UUID,
        timeline: InvestigationTimelineSchema,
        db_session: Session,
    ) -> AttackStory:
        """Regenerates the narrative and claims for an existing AttackStory.

        Workflow:
        1. Generate narrative.
        2. Validate narrative.
        3. Call StoryPersister.update_story().
        4. Return updated AttackStory.
        """
        # Step 1: Generation
        result = self._ai_client.generate(timeline)

        # Step 2: Validation
        self._validator.validate(result, timeline)

        # Step 3: Persistence update
        story = self._persister.update_story(story_id, result, db_session)

        # Step 4: Return
        return story
