from pydantic import BaseModel, Field
from uuid import UUID
from datetime import datetime



class StatusResponse(BaseModel):
    status: str = Field(..., description="Service status string.")


class HealthResponse(StatusResponse):
    pass


class ReadinessResponse(StatusResponse):
    pass


class InvestigationCreateResponse(BaseModel):
    investigation_id: UUID = Field(..., description="The unique identifier of the investigation.")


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