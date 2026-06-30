from fastapi import APIRouter, Request

from app.api.schemas import HealthResponse, ReadinessResponse, WazuhHealthResponse

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/ready", response_model=ReadinessResponse)
def ready() -> ReadinessResponse:
    return ReadinessResponse(status="ready")


@router.get("/health/wazuh", response_model=WazuhHealthResponse)
def wazuh_health(request: Request) -> WazuhHealthResponse:
    scheduler = getattr(request.app.state, "wazuh_scheduler", None)
    
    if scheduler is None:
        return WazuhHealthResponse(
            status="disabled",
            scheduler_running=False,
            last_poll_result=None
        )
        
    running = scheduler.is_running()
    result = scheduler.last_result()
    
    return WazuhHealthResponse(
        status="ok" if running else "stopped",
        scheduler_running=running,
        last_poll_result=result
    )
