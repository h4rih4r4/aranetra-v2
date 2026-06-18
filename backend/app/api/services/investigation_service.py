from uuid import UUID
from typing import Any
from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.models.attack_story import AttackStory, StoryEvidence
from app.models.evidence import Evidence
from app.api.schemas import InvestigationTimelineReadResponse, TimelineEntryReadResponse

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


def get_investigations_list(db_session: Session, limit: int = 50) -> list[AttackStory]:
    limit = min(max(limit, 1), 100)
    return (
        db_session.query(
            AttackStory.id,
            AttackStory.title,
            AttackStory.severity,
            AttackStory.confidence,
            AttackStory.status,
            AttackStory.created_at,
        )
        .order_by(AttackStory.created_at.desc())
        .limit(limit)
        .all()
    )


def get_investigation_by_id(investigation_id: UUID, db_session: Session) -> AttackStory:
    story = db_session.query(AttackStory).filter(AttackStory.id == investigation_id).first()
    if not story:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Investigation not found",
        )
    return story


def get_investigation_story_by_id(investigation_id: UUID, db_session: Session) -> AttackStory:
    story = (
        db_session.query(AttackStory)
        .options(joinedload(AttackStory.reasonings))
        .filter(AttackStory.id == investigation_id)
        .first()
    )
    if not story:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Investigation not found",
        )
    return story


def get_investigation_mitre_by_id(investigation_id: UUID, db_session: Session) -> AttackStory:
    story = (
        db_session.query(AttackStory)
        .options(joinedload(AttackStory.mitre_mappings))
        .filter(AttackStory.id == investigation_id)
        .first()
    )
    if not story:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Investigation not found",
        )
    return story


def get_investigation_evidence_by_id(investigation_id: UUID, db_session: Session) -> list[Evidence]:
    story_exists = db_session.query(AttackStory.id).filter(AttackStory.id == investigation_id).first()
    if not story_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Investigation not found",
        )

    evidence_list = (
        db_session.query(Evidence)
        .join(StoryEvidence, StoryEvidence.evidence_id == Evidence.id)
        .filter(StoryEvidence.story_id == investigation_id)
        .order_by(StoryEvidence.sequence_order)
        .all()
    )
    return evidence_list


def get_investigation_timeline_by_id(investigation_id: UUID, db_session: Session) -> InvestigationTimelineReadResponse:
    story = db_session.query(AttackStory).filter(AttackStory.id == investigation_id).first()
    if not story:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Investigation not found",
        )

    evidence_rows = (
        db_session.query(Evidence, StoryEvidence.sequence_order)
        .join(StoryEvidence, StoryEvidence.evidence_id == Evidence.id)
        .filter(StoryEvidence.story_id == investigation_id)
        .order_by(StoryEvidence.sequence_order.asc())
        .all()
    )

    entries = []
    for ev, seq in evidence_rows:
        entries.append(
            TimelineEntryReadResponse(
                sequence_order=seq,
                evidence_id=ev.id,
                source_alert_id=ev.source_alert_id,
                timestamp=ev.timestamp,
                type=ev.type,
                host_id=ev.host_id,
                user_id=ev.user_id,
                ip_address=ev.ip_address,
                process_name=ev.process_name,
                file_path=ev.file_path,
                hash=ev.hash,
                data=ev.data or {},
            )
        )

    return InvestigationTimelineReadResponse(
        timeline_id=str(investigation_id),
        created_at=story.created_at,
        entry_count=len(entries),
        entries=entries,
    )