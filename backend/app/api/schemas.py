from pydantic import BaseModel, Field
from uuid import UUID
from datetime import datetime
from typing import Any
from app.models.evidence import EvidenceType




class StatusResponse(BaseModel):
    status: str = Field(..., description="Service status string.")


class HealthResponse(StatusResponse):
    pass


class ReadinessResponse(StatusResponse):
    pass


class InvestigationCreateResponse(BaseModel):
    investigation_id: UUID = Field(..., description="The unique identifier of the investigation.")


class InvestigationListResponse(BaseModel):
    id: UUID = Field(..., description="The unique identifier of the investigation.")
    title: str = Field(..., description="Title of the investigation.")
    severity: str = Field(..., description="Severity level of the investigation.")
    confidence: float = Field(..., description="Confidence score (0.0 to 1.0).")
    status: str = Field(..., description="Current status of the investigation.")
    created_at: datetime | None = Field(None, description="Timestamp when the story was created.")

    model_config = {"from_attributes": True}


class InvestigationSummaryResponse(BaseModel):
    id: UUID = Field(..., description="The unique identifier of the investigation.")
    title: str = Field(..., description="Title of the investigation.")
    narrative: str = Field(..., description="Narrative text of the investigation.")
    severity: str = Field(..., description="Severity level of the investigation.")
    confidence: float = Field(..., description="Confidence score (0.0 to 1.0).")
    status: str = Field(..., description="Current status of the investigation.")
    incident_id: UUID | None = Field(None, description="Associated incident ID, if any.")

    model_config = {"from_attributes": True}


class StoryReasoningResponse(BaseModel):
    id: UUID = Field(..., description="Unique reasoning entry ID.")
    claim: str = Field(..., description="The AI claim or assertion.")
    confidence: float = Field(..., description="Confidence score for this claim (0.0 to 1.0).")
    supporting_evidence_ids: list[UUID] = Field(..., description="Evidence IDs supporting this claim.")

    model_config = {"from_attributes": True}


class InvestigationStoryResponse(BaseModel):
    id: UUID = Field(..., description="The unique identifier of the investigation.")
    title: str = Field(..., description="Title of the investigation.")
    narrative: str = Field(..., description="Narrative text of the investigation.")
    severity: str = Field(..., description="Severity level of the investigation.")
    confidence: float = Field(..., description="Confidence score (0.0 to 1.0).")
    status: str = Field(..., description="Current status of the investigation.")
    incident_id: UUID | None = Field(None, description="Associated incident ID, if any.")
    created_at: datetime | None = Field(None, description="Timestamp when the story was created.")
    reasonings: list[StoryReasoningResponse] = Field(
        default_factory=list,
        description="AI reasoning entries explaining the narrative claims.",
    )

    model_config = {"from_attributes": True}


class StoryMitreMappingResponse(BaseModel):
    id: UUID = Field(..., description="Unique mapping ID.")
    story_id: UUID = Field(..., description="The unique identifier of the investigation story.")
    technique_id: str = Field(..., description="MITRE ATT&CK technique ID (e.g. T1059.001).")
    confidence: float = Field(..., description="Confidence score for the mapping (0.0 to 1.0).")
    evidence_ids: list[UUID] = Field(..., description="Evidence IDs mapped to this technique (provenance).")

    model_config = {"from_attributes": True}


class InvestigationMitreResponse(BaseModel):
    id: UUID = Field(..., description="The unique identifier of the investigation.")
    mitre_mappings: list[StoryMitreMappingResponse] = Field(
        default_factory=list,
        description="MITRE ATT&CK mappings associated with this investigation story.",
    )

    model_config = {"from_attributes": True}


class EvidenceResponse(BaseModel):
    id: UUID = Field(..., description="Unique evidence ID.")
    source_alert_id: UUID = Field(..., description="The unique identifier of the source alert.")
    type: EvidenceType = Field(..., description="Type of evidence.")
    timestamp: datetime = Field(..., description="Timestamp of the event.")
    host_id: str | None = Field(None, description="Host ID associated with the evidence.")
    user_id: str | None = Field(None, description="User ID associated with the evidence.")
    process_name: str | None = Field(None, description="Process name associated with the evidence.")
    ip_address: str | None = Field(None, description="IP address associated with the evidence.")
    file_path: str | None = Field(None, description="File path associated with the evidence.")
    hash: str | None = Field(None, description="Hash associated with the evidence.")
    data: dict[str, Any] = Field(default_factory=dict, description="Additional evidence data.")
    created_at: datetime | None = Field(None, description="Timestamp when the evidence was created.")

    model_config = {"from_attributes": True}


class TimelineEntryReadResponse(BaseModel):
    sequence_order: int = Field(..., ge=1, description="1-indexed position in the timeline.")
    evidence_id: UUID = Field(..., description="PK of the persisted Evidence row.")
    source_alert_id: UUID = Field(..., description="FK to the originating Alert row.")
    timestamp: datetime = Field(..., description="Timestamp of the event.")
    type: EvidenceType = Field(..., description="Type of evidence.")
    host_id: str | None = Field(None, description="Host ID associated with the evidence.")
    user_id: str | None = Field(None, description="User ID associated with the evidence.")
    process_name: str | None = Field(None, description="Process name associated with the evidence.")
    ip_address: str | None = Field(None, description="IP address associated with the evidence.")
    file_path: str | None = Field(None, description="File path associated with the evidence.")
    hash: str | None = Field(None, description="Hash associated with the evidence.")
    data: dict[str, Any] = Field(default_factory=dict, description="Additional evidence data.")

    model_config = {"from_attributes": True}


class InvestigationTimelineReadResponse(BaseModel):
    timeline_id: str = Field(..., description="Stable timeline identifier based on the investigation ID.")
    created_at: datetime | None = Field(None, description="Timestamp when the timeline was created.")
    entry_count: int = Field(..., ge=0, description="Total number of entries in the timeline.")
    entries: list[TimelineEntryReadResponse] = Field(default_factory=list, description="Ordered timeline entries.")

    model_config = {"from_attributes": True}