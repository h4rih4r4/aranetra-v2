from pydantic import BaseModel, Field


class StatusResponse(BaseModel):
    status: str = Field(..., description="Service status string.")


class HealthResponse(StatusResponse):
    pass


class ReadinessResponse(StatusResponse):
    pass
