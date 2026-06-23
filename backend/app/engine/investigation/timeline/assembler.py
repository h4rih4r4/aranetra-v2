from __future__ import annotations

from typing import List

from app.schemas.timeline import (
    InvestigationTimelineSchema,
    PersistedEvidence,
    TimelineEntrySchema,
)


class TimelineAssembler:
    """Pure in-memory component.

    Accepts a flat list of PersistedEvidence named tuples (produced by
    EvidencePersister) and returns a single, ordered, annotated
    InvestigationTimelineSchema.

    No database access. No side effects. Fully unit-testable without a DB fixture.
    """

    def assemble(self, persisted: List[PersistedEvidence]) -> InvestigationTimelineSchema:
        """Build an InvestigationTimelineSchema from persisted evidence.

        Steps:
        1. Sort by timestamp ascending.
        2. Assign 1-indexed sequence_order.
        3. Build a TimelineEntrySchema per item, carrying evidence_id,
           source_alert_id, and the union of cluster_ids.

        Args:
            persisted: List of PersistedEvidence named tuples. May be empty.

        Returns:
            InvestigationTimelineSchema with entries sorted chronologically.

        Raises:
            KeyError: If a required field (timestamp, source_alert_id) is absent
                from an evidence dict. EvidencePersister validates source_alert_id
                before insert; this is a defensive secondary check.
        """
        sorted_items = sorted(persisted, key=lambda p: (p.original_dict["timestamp"], p.evidence_id))

        entries: List[TimelineEntrySchema] = []
        for position, item in enumerate(sorted_items, start=1):
            d = item.original_dict
            entries.append(
                TimelineEntrySchema(
                    sequence_order=position,
                    evidence_id=item.evidence_id,
                    source_alert_id=d["source_alert_id"],
                    timestamp=d["timestamp"],
                    type=d["type"],
                    host_id=d.get("host_id"),
                    user_id=d.get("user_id"),
                    ip_address=d.get("ip_address"),
                    process_name=d.get("process_name"),
                    file_path=d.get("file_path"),
                    hash=d.get("hash"),
                    cluster_ids=item.cluster_ids,
                    data=d.get("data", {}),
                )
            )

        return InvestigationTimelineSchema(
            entry_count=len(entries),
            entries=entries,
        )
