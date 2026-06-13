from app.models.attack_story import IncidentSeverity
from app.schemas.narrative import NarrativeResult
from app.schemas.timeline import InvestigationTimelineSchema


class NarrativeValidator:
    """Pre-persistence contract enforcement for AI Narrative Engine."""

    @staticmethod
    def validate(result: NarrativeResult, timeline: InvestigationTimelineSchema) -> None:
        """Validates that a NarrativeResult is well-formed and perfectly backed by the timeline.

        Args:
            result: The NarrativeResult produced by an AIClient.
            timeline: The originating InvestigationTimelineSchema.

        Raises:
            ValueError: Immediately on the first contract violation.
        """
        # h. narrative length must not exceed 50,000 characters
        if len(result.narrative) > 50000:
            raise ValueError(f"Narrative length ({len(result.narrative)}) exceeds 50,000 characters.")

        # g. severity must be a valid IncidentSeverity
        if not isinstance(result.severity, IncidentSeverity):
            raise ValueError(f"Severity '{result.severity}' is not a valid IncidentSeverity.")

        # e. overall confidence must be within [0.0, 1.0]
        if not (0.0 <= result.confidence <= 1.0):
            raise ValueError(f"Overall confidence ({result.confidence}) must be within [0.0, 1.0].")

        # a. claims list must not be empty
        if not result.claims:
            raise ValueError("The claims list must not be empty.")

        # Pre-compute timeline evidence IDs for O(1) lookup
        timeline_evidence_ids = {entry.evidence_id for entry in timeline.entries}

        for i, claim in enumerate(result.claims):
            # b. every claim text must be non-empty
            if not claim.claim:
                raise ValueError(f"Claim text at index {i} must be non-empty.")

            # f. every claim confidence must be within [0.0, 1.0]
            if not (0.0 <= claim.confidence <= 1.0):
                raise ValueError(f"Claim confidence ({claim.confidence}) at index {i} must be within [0.0, 1.0].")

            # c. every supporting_evidence_ids list must be non-empty
            if not claim.supporting_evidence_ids:
                raise ValueError(f"supporting_evidence_ids at index {i} must not be empty.")

            # d. every supporting_evidence_id must exist in timeline.entries.evidence_id
            for ev_id in claim.supporting_evidence_ids:
                if ev_id not in timeline_evidence_ids:
                    raise ValueError(
                        f"supporting_evidence_id '{ev_id}' at index {i} does not exist in the timeline entries."
                    )
