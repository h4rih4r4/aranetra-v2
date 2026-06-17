from uuid import UUID
from sqlalchemy.orm import Session

from app.models.stubs import Alert
from app.engine.investigation.extractor import EvidenceExtractorFactory
from app.engine.investigation.correlator import CorrelationEngine
from app.engine.investigation.timeline.engine import TimelineEngine
from app.engine.investigation.narrative.engine import NarrativeEngine
from app.engine.investigation.mitre.mapper import MitreMapper


def create_investigation(raw_alert: dict, db_session: Session) -> UUID:
    """
    Create a new investigation from a raw alert payload.

    Steps:
    1. Create Alert row with raw_alert data (ignoring client-supplied source_alert_id).
    2. Generate server-owned provenance (Alert.id).
    3. Execute the investigation pipeline:
        - EvidenceExtractorFactory
        - CorrelationEngine.run()
        - TimelineEngine.build()
        - NarrativeEngine.build()
        - MitreMapper.map_story()
    4. Commit transaction.
    5. Return AttackStory.id.

    Args:
        raw_alert: The raw alert payload (as a dictionary).
        db_session: SQLAlchemy session (caller-provided, but we will commit here).

    Returns:
        The UUID of the created AttackStory.

    Raises:
        Any exception from the pipeline steps will be propagated after rolling back.
    """
    # Step 1: Create Alert row.
    # We ignore any client-supplied source_alert_id because the Alert model doesn't have it.
    # The Alert.id will serve as the source_alert_id for evidence.
    alert = Alert(raw_data=raw_alert)
    db_session.add(alert)
    # Flush to get the alert ID without committing.
    db_session.flush()
    source_alert_id = str(alert.id)

    try:
        # Step 2: Extract evidence.
        factory = EvidenceExtractorFactory()
        evidence_list = factory.process_alert(raw_alert, source_alert_id)

        # Step 3: Correlate evidence.
        correlator = CorrelationEngine()
        clusters = correlator.run(evidence_list)

        # Step 4: Build timeline.
        timeline_engine = TimelineEngine()
        timeline = timeline_engine.build(clusters, db_session)

        # Step 5: Build narrative (persisted AttackStory).
        narrative_engine = NarrativeEngine()
        story = narrative_engine.build(timeline, db_session)

        # Step 6: Map MITRE techniques.
        mitre_mapper = MitreMapper(db_session)
        mitre_mapper.map_story(story)

        # Step 7: Commit transaction.
        db_session.commit()

        return story.id
    except Exception:
        # Rollback on any error to clear partial writes.
        db_session.rollback()
        raise