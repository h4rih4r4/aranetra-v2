"""Wazuh Ingestion Service connecting the poller to core Aranetra engines."""

import logging
import uuid
from typing import Dict, List

from sqlalchemy.orm import Session, sessionmaker

from app.db.session import SessionLocal
from app.engine.investigation.correlator import CorrelationEngine
from app.engine.investigation.mitre.mapper import MitreMapper
from app.engine.investigation.narrative.engine import NarrativeEngine
from app.engine.investigation.ownership.engine import OwnershipEngine
from app.engine.investigation.timeline.engine import TimelineEngine
from app.models.investigation_audit import InvestigationOwnershipAssignment
from app.models.stubs import Alert
from app.schemas.correlation import EvidenceItem

logger = logging.getLogger(__name__)


class WazuhIngestionService:
    """Orchestrates database ingestion, transaction boundaries, and the core pipeline."""

    def __init__(
        self,
        db_session_factory: sessionmaker = SessionLocal,
    ) -> None:
        """Initialize service dependencies.

        Args:
            db_session_factory: Callable yielding SQLAlchemy Session instances.
        """
        self.db_session_factory = db_session_factory

    def __call__(self, items: List[EvidenceItem]) -> None:
        """Callable wrapper to align with IngestionHook signature."""
        self.ingest(items)

    def ingest(self, items: List[EvidenceItem]) -> None:
        """Ingest a list of normalized EvidenceItem objects.

        Performs duplicate checking, transaction management, and execution
        of the core investigation pipeline.

        Args:
            items: A list of normalized EvidenceItem objects from a page of alerts.

        Raises:
            Exception: Propagates database or execution engine errors to halt checkpoint.
        """
        if not items:
            return

        db_session: Session = self.db_session_factory()
        try:
            # Group EvidenceItems by source_alert_id
            items_by_alert: Dict[uuid.UUID, List[EvidenceItem]] = {}
            for item in items:
                items_by_alert.setdefault(item.source_alert_id, []).append(item)

            for source_alert_id, alert_items in items_by_alert.items():
                # 1. Idempotency Check
                existing_alert = (
                    db_session.query(Alert).filter(Alert.id == source_alert_id).first()
                )
                if existing_alert:
                    logger.info(
                        "WazuhIngestionService: Alert %s already exists in database; skipping.",
                        source_alert_id,
                    )
                    continue

                # 2. Extract raw payload from metadata
                raw_payload = alert_items[0].data.get("raw_payload")
                if not raw_payload:
                    # Fallback payload to ensure Alert stub is valid
                    raw_payload = {
                        "id": str(source_alert_id),
                        "timestamp": alert_items[0].timestamp.isoformat(),
                        "rule": {"id": alert_items[0].data.get("rule_id", "unknown")},
                    }

                # 3. Create Alert record and flush to generate constraint references
                alert_stub = Alert(id=source_alert_id, raw_data=raw_payload)
                db_session.add(alert_stub)
                db_session.flush()

                # 4. Run Correlation Engine
                # The CorrelationEngine expects dictionaries in the list
                evidence_dicts = [item.model_dump(mode="python") for item in alert_items]
                correlator = CorrelationEngine()
                clusters = correlator.run(evidence_dicts)

                if not clusters:
                    raise ValueError(
                        f"No correlation clusters could be created from alert evidence "
                        f"for alert ID {source_alert_id}."
                    )

                # 5. Evaluate Ownership Engine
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
                    # Appended Investigation branch
                    # Select the decision with the highest winning_score
                    winning_decision = max(appended_decisions, key=lambda d: d.winning_score)
                    winning_story_id = winning_decision.winning_story_id

                    # A. Persist new evidence using public API
                    new_persisted_evidence = timeline_engine.persist_evidence(
                        clusters, db_session
                    )

                    # B. Rebuild timeline
                    timeline = timeline_engine.rebuild_story_timeline(
                        winning_story_id, new_persisted_evidence, db_session
                    )

                    # C. Regenerate narrative
                    story = narrative_engine.regenerate_story(
                        winning_story_id, timeline, db_session
                    )

                    # D. Refresh MITRE mappings
                    mitre_mapper.refresh_mappings(winning_story_id, db_session)

                    target_story_id = winning_story_id
                    persisted_list = new_persisted_evidence
                    final_decision = winning_decision
                else:
                    # New Investigation branch
                    winning_decision = all_decisions[0]

                    timeline = timeline_engine.build(clusters, db_session)
                    story = narrative_engine.build(timeline, db_session)
                    mitre_mapper.map_story(story)

                    target_story_id = story.id
                    persisted_list = timeline.entries
                    final_decision = winning_decision

                # 6. Write Ownership Audit Logs
                for pe in persisted_list:
                    ev_id = pe.evidence_id
                    if not ev_id:
                        raise ValueError(
                            "Cannot log ownership assignment: evidence_id is not populated."
                        )

                    assignment = InvestigationOwnershipAssignment(
                        evidence_id=ev_id,
                        story_id=target_story_id,
                        assignment_outcome=final_decision.outcome,
                        actor_type="system",
                        candidate_story_ids=final_decision.candidate_story_ids,
                        hard_match_rules_fired=final_decision.hard_match_rules_fired,
                        winning_score=final_decision.winning_score,
                        correlation_window_seconds=int(
                            ownership_engine.correlation_window_hours * 3600
                        ),
                        rejection_reason=final_decision.rejection_reason,
                    )
                    db_session.add(assignment)

            db_session.commit()

        except Exception as exc:
            db_session.rollback()
            logger.error(
                "WazuhIngestionService: database transaction failed. Transaction rolled back. error=%s",
                exc,
            )
            raise
        finally:
            db_session.close()

