from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Tuple

from sqlalchemy.orm import Session

from app.models.evidence import Evidence
from app.schemas.correlation import EvidenceCluster
from app.schemas.timeline import PersistedEvidence


# De-duplication key: a tuple that uniquely identifies one logical evidence event.
# host_id is included to guard against two different hosts producing evidence
# with the same (source_alert_id, type, timestamp) — see R-02 in the epic doc.
_DedupKey = Tuple[str, str, Any, str]  # (source_alert_id, type, timestamp, host_id)


class EvidencePersister:
    """Persists evidence dicts from EvidenceCluster objects into the evidence table.

    Resolves TD-03: evidence dicts carry no 'id' field before this step.
    After persist() returns, every PersistedEvidence carries the DB-assigned
    Evidence.id PK.

    Session contract (ADR-006 / Session Boundary Design):
    - Accepts an injected Session. Does not create or close it.
    - Calls session.flush() to obtain PKs. Does NOT call session.commit().
    - The caller owns the transaction and is responsible for commit/rollback.
    - Does not mutate the input dicts.
    """

    def persist(
        self, clusters: List[EvidenceCluster], session: Session
    ) -> List[PersistedEvidence]:
        """Extract, validate, de-duplicate, insert, and return persisted evidence.

        Args:
            clusters: Output of CorrelationEngine.run(). May be empty.
            session:  An active SQLAlchemy Session. Caller owns lifecycle.

        Returns:
            List of PersistedEvidence named tuples, one per unique evidence item.
            Each carries the original dict, the DB-assigned evidence_id, and the
            union of cluster_ids from every cluster that contained that item.

        Raises:
            ValueError: If any evidence item is missing 'source_alert_id'.
                        Raised before any insert is attempted.
        """
        # --- Phase 1: extract and validate ---
        # Map dedup_key -> (evidence_item, set_of_cluster_ids)
        dedup: Dict[_DedupKey, Tuple[Any, List[str]]] = {}

        for cluster in clusters:
            for ev in cluster.evidence_items:
                # Hard validation — ADR-004
                if not ev.source_alert_id:
                    raise ValueError(
                        f"Evidence item is missing 'source_alert_id'. "
                        f"Cluster '{cluster.cluster_id}' contains a malformed item: {ev}"
                    )

                key: _DedupKey = (
                    str(ev.source_alert_id),
                    str(ev.type),
                    ev.timestamp,
                    str(ev.host_id or ""),
                )

                if key not in dedup:
                    dedup[key] = (ev, [])

                # Accumulate cluster provenance regardless of whether this is
                # the first time we've seen this key
                dedup[key][1].append(cluster.cluster_id)

        if not dedup:
            return []

        # --- Phase 2: insert ---
        # Use individual session.add() + flush() so that SQLAlchemy populates
        # the 'id' attribute on each ORM instance after the flush.
        # bulk_insert_mappings does NOT populate instance attributes — OQ-02 resolved.
        evidence_instances: List[Evidence] = []
        for ev_item, _cluster_ids in dedup.values():
            instance = Evidence(
                source_alert_id=ev_item.source_alert_id,
                type=ev_item.type,
                timestamp=ev_item.timestamp,
                host_id=ev_item.host_id,
                user_id=ev_item.user_id,
                process_name=ev_item.process_name,
                ip_address=ev_item.ip_address,
                file_path=ev_item.file_path,
                hash=ev_item.hash,
                data=ev_item.data,
            )
            session.add(instance)
            evidence_instances.append(instance)

        # flush() assigns PKs without committing — OQ-03 resolved via session.add() pattern
        session.flush()

        # --- Phase 3: pair instances with their provenance ---
        results: List[PersistedEvidence] = []
        dedup_values = list(dedup.values())
        for instance, (ev_item, cluster_ids) in zip(evidence_instances, dedup_values):
            results.append(
                PersistedEvidence(
                    original_dict=ev_item.model_dump(mode='python'),
                    evidence_id=instance.id,
                    cluster_ids=cluster_ids,
                )
            )

        return results
