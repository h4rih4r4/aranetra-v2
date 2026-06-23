from uuid import UUID
from typing import Any
from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.models.attack_story import AttackStory, StoryEvidence
from app.models.evidence import Evidence
from app.models.investigation_audit import InvestigationOwnershipAssignment
from app.api.schemas import InvestigationTimelineReadResponse, TimelineEntryReadResponse

from app.models.stubs import Alert
from app.engine.investigation.extractor import EvidenceExtractorFactory
from app.engine.investigation.correlator import CorrelationEngine
from app.engine.investigation.timeline.engine import TimelineEngine
from app.engine.investigation.narrative.engine import NarrativeEngine
from app.engine.investigation.mitre.mapper import MitreMapper
from app.engine.investigation.ownership.engine import OwnershipEngine
from app.engine.investigation.ownership.types import OwnershipDecision


def create_investigation(raw_alert: dict, db_session: Session) -> UUID:
    """
    Create a new investigation or append to an existing one from a raw alert payload.

    Steps:
    1. Create Alert row with raw_alert data.
    2. Extract evidence using EvidenceExtractorFactory.
    3. Run CorrelationEngine.run() to generate clusters.
    4. Evaluate OwnershipEngine.determine_ownership() for all clusters.
    5. Choose the branch:
       - Appended Branch: if any cluster matches an active AttackStory, pick the one with highest winning_score.
       - New Investigation Branch: otherwise, build a new AttackStory.
    6. Write InvestigationOwnershipAssignment audit logs.
    7. Commit transaction and return AttackStory.id.
    """
    # Create Alert row first.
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

        if not clusters:
            raise ValueError("No correlation clusters could be created from alert evidence.")

        # Step 4: Evaluate Ownership Engine
        ownership_engine = OwnershipEngine()
        appended_decisions = []
        all_decisions = []
        for cluster in clusters:
            decision = ownership_engine.determine_ownership(cluster, db_session)
            all_decisions.append(decision)
            if decision.outcome == "appended":
                appended_decisions.append(decision)

        timeline_engine = TimelineEngine()
        narrative_engine = NarrativeEngine()
        mitre_mapper = MitreMapper(db_session)

        if appended_decisions:
            # Appended path
            # Select the decision with the highest winning_score
            winning_decision = max(appended_decisions, key=lambda d: d.winning_score)
            winning_story_id = winning_decision.winning_story_id

            # A. Persist new evidence
            new_persisted_evidence = timeline_engine._persister.persist(clusters, db_session)

            # B. Rebuild timeline
            timeline = timeline_engine.rebuild_story_timeline(
                winning_story_id, new_persisted_evidence, db_session
            )

            # C. Regenerate narrative
            story = narrative_engine.regenerate_story(winning_story_id, timeline, db_session)

            # D. Refresh MITRE mappings
            mitre_mapper.refresh_mappings(winning_story_id, db_session)

            target_story_id = winning_story_id
            persisted_list = new_persisted_evidence
            final_decision = winning_decision
        else:
            # New Investigation path
            # Select decision from first cluster as canonical for new_investigation metadata
            winning_decision = all_decisions[0]

            timeline = timeline_engine.build(clusters, db_session)
            story = narrative_engine.build(timeline, db_session)
            mitre_mapper.map_story(story)

            target_story_id = story.id
            persisted_list = timeline.entries
            final_decision = winning_decision

        # Step 5: Write InvestigationOwnershipAssignment Audit Logs
        for pe in persisted_list:
            ev_id = pe.evidence_id
            if not ev_id:
                raise ValueError("Cannot log ownership assignment: evidence_id is not populated.")

            assignment = InvestigationOwnershipAssignment(
                evidence_id=ev_id,
                story_id=target_story_id,
                assignment_outcome=final_decision.outcome,
                actor_type="system",
                candidate_story_ids=final_decision.candidate_story_ids,
                hard_match_rules_fired=final_decision.hard_match_rules_fired,
                winning_score=final_decision.winning_score,
                correlation_window_seconds=int(ownership_engine.correlation_window_hours * 3600),
                rejection_reason=final_decision.rejection_reason,
            )
            db_session.add(assignment)

        # Step 6: Commit transaction.
        db_session.commit()

        return target_story_id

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