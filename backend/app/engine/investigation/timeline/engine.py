from __future__ import annotations

from typing import List
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.attack_story import StoryEvidence
from app.models.evidence import Evidence
from app.schemas.correlation import EvidenceCluster
from app.schemas.timeline import InvestigationTimelineSchema, PersistedEvidence

from .assembler import TimelineAssembler
from .persister import EvidencePersister


class TimelineEngine:
    """Orchestrates the two-phase Timeline Engine pipeline.

    Phase 1 — Persistence (EvidencePersister):
        Inserts evidence dicts into the evidence table and returns DB-assigned PKs.
        This resolves TD-03.

    Phase 2 — Assembly (TimelineAssembler):
        Merges, de-duplicates, sorts, and annotates the persisted evidence into
        an in-memory InvestigationTimelineSchema.

    Session contract (ADR-006):
        The db_session is injected. TimelineEngine does not create, commit, or
        close it. The caller owns the full transaction lifecycle:

            session = Session()
            try:
                timeline = engine.build(clusters, session)
                session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()
    """

    def __init__(
        self,
        persister: EvidencePersister | None = None,
        assembler: TimelineAssembler | None = None,
    ) -> None:
        self._persister = persister or EvidencePersister()
        self._assembler = assembler or TimelineAssembler()

    def build(
        self,
        clusters: List[EvidenceCluster],
        db_session: Session,
    ) -> InvestigationTimelineSchema:
        """Build an InvestigationTimelineSchema from correlation output.

        Args:
            clusters:   Output of CorrelationEngine.run(). May be empty.
            db_session: Active SQLAlchemy Session. Caller owns lifecycle.

        Returns:
            InvestigationTimelineSchema — ordered, de-duplicated, annotated.
            Every entry carries a valid evidence_id (DB PK) and source_alert_id.

        Raises:
            ValueError: Propagated from EvidencePersister if any evidence dict
                        is missing source_alert_id.
            Any exception from TimelineAssembler is propagated to the caller,
            who must roll back the session.
        """
        persisted = self._persister.persist(clusters, db_session)
        return self._assembler.assemble(persisted)

    def persist_evidence(
        self,
        clusters: List[EvidenceCluster],
        db_session: Session,
    ) -> List[PersistedEvidence]:
        """Persist evidence from correlation clusters without assembling a timeline.

        Used by the appended-investigation branch of WazuhIngestionService, where
        persistence must happen separately from timeline reconstruction.

        Args:
            clusters:   Output of CorrelationEngine.run().
            db_session: Active SQLAlchemy Session. Caller owns lifecycle.

        Returns:
            List of PersistedEvidence with DB-assigned PKs populated.
        """
        return self._persister.persist(clusters, db_session)


    def rebuild_story_timeline(
        self,
        story_id: UUID,
        new_persisted_evidence: List[PersistedEvidence],
        db_session: Session,
    ) -> InvestigationTimelineSchema:
        """Reconstruct the timeline for an existing story when new evidence is appended.

        Loads historical evidence, merges it with newly persisted evidence,
        re-sorts and re-indexes sequence_order chronologically, and updates
        the StoryEvidence mapping table in-place.
        """
        # 1. Load existing StoryEvidence rows for story_id
        story_evidence_rows = (
            db_session.query(StoryEvidence)
            .filter(StoryEvidence.story_id == story_id)
            .all()
        )

        # 2. Load corresponding Evidence rows
        existing_evidence_ids = [se.evidence_id for se in story_evidence_rows]
        if existing_evidence_ids:
            existing_evidence = (
                db_session.query(Evidence)
                .filter(Evidence.id.in_(existing_evidence_ids))
                .all()
            )
        else:
            existing_evidence = []

        # 3. Convert existing rows into PersistedEvidence objects
        existing_persisted: List[PersistedEvidence] = []
        for ev in existing_evidence:
            original_dict = {
                "source_alert_id": ev.source_alert_id,
                "type": ev.type,
                "timestamp": ev.timestamp,
                "host_id": ev.host_id,
                "user_id": ev.user_id,
                "ip_address": ev.ip_address,
                "process_name": ev.process_name,
                "file_path": ev.file_path,
                "hash": ev.hash,
                "data": ev.data or {},
            }
            existing_persisted.append(
                PersistedEvidence(
                    original_dict=original_dict,
                    evidence_id=ev.id,
                    cluster_ids=[],  # Historical evidence does not retain active cluster IDs
                )
            )

        # 4. Merge existing and new evidence (guard against duplicates)
        seen_ids = set()
        merged: List[PersistedEvidence] = []

        for pe in existing_persisted:
            if pe.evidence_id not in seen_ids:
                seen_ids.add(pe.evidence_id)
                merged.append(pe)

        for pe in new_persisted_evidence:
            if pe.evidence_id not in seen_ids:
                seen_ids.add(pe.evidence_id)
                merged.append(pe)

        # 5. Reuse TimelineAssembler to build the complete chronological timeline
        timeline = self._assembler.assemble(merged)

        # 6. Delete existing StoryEvidence mappings
        db_session.query(StoryEvidence).filter(StoryEvidence.story_id == story_id).delete(synchronize_session="fetch")

        # 7. Recreate StoryEvidence mappings
        for entry in timeline.entries:
            new_se = StoryEvidence(
                story_id=story_id,
                evidence_id=entry.evidence_id,
                sequence_order=entry.sequence_order,
            )
            db_session.add(new_se)

        # 8. Flush the session to apply changes without committing
        db_session.flush()

        return timeline
