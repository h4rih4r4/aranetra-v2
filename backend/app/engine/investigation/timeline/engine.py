from __future__ import annotations

from typing import List

from sqlalchemy.orm import Session

from app.schemas.correlation import EvidenceCluster
from app.schemas.timeline import InvestigationTimelineSchema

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
