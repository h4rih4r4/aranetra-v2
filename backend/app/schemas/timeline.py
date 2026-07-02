from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, NamedTuple, Optional

from pydantic import BaseModel, Field

from app.models.evidence import EvidenceType


class TimelineEntrySchema(BaseModel):
    """A single, ordered, de-duplicated evidence event within a timeline."""

    sequence_order: int = Field(..., ge=1, description="1-indexed position in the timeline.")
    evidence_id: uuid.UUID = Field(..., description="PK of the persisted Evidence row. Never None.")
    source_alert_id: uuid.UUID = Field(
        ..., description="FK to the originating Alert row. Required by ADR-004."
    )
    timestamp: datetime
    type: EvidenceType
    host_id: Optional[str] = None
    user_id: Optional[str] = None
    ip_address: Optional[str] = None
    process_name: Optional[str] = None
    file_path: Optional[str] = None
    hash: Optional[str] = None
    cluster_ids: List[str] = Field(
        ...,
        description="Union of cluster_id values from every EvidenceCluster that contained this item.",
    )
    data: Dict[str, Any] = Field(default_factory=dict)


class InvestigationTimelineSchema(BaseModel):
    """Ordered, de-duplicated sequence of evidence events produced by the Timeline Engine.

    This is an in-memory object. Persistence is the responsibility of Epic 5.
    """

    timeline_id: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="UUID generated at assembly time.",
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    entry_count: int = Field(..., ge=0)
    entries: List[TimelineEntrySchema]


class PersistedEvidence(NamedTuple):
    """Pairs an original evidence dict with the DB-assigned Evidence PK and its cluster provenance.

    Returned by EvidencePersister.persist() and consumed by TimelineAssembler.assemble().
    """

    original_dict: Dict[str, Any]
    evidence_id: uuid.UUID
    cluster_ids: List[str]
