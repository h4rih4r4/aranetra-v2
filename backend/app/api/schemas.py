from pydantic import BaseModel, Field
from uuid import UUID


class StatusResponse(BaseModel):
    status: str = Field(..., description="Service status string.")


class HealthResponse(StatusResponse):
    pass


class ReadinessResponse(StatusResponse):
    pass


class InvestigationCreateResponse(BaseModel):
    investigation_id: UUID = Field(..., description="The unique identifier of the investigation.")