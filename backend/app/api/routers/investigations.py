from fastapi import APIRouter, Depends, HTTPException, status, Security
from fastapi.security.api_key import APIKeyHeader
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.services.investigation_service import create_investigation
from app.api.schemas import InvestigationCreateResponse

# Security
API_KEY = "SECRET_API_KEY"  # In production, use environment variable
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def get_api_key(api_key_header: str = Security(api_key_header)):
    if api_key_header == API_KEY:
        return api_key_header
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate API key",
        )


router = APIRouter(prefix="/investigations", tags=["investigations"])


@router.post(
    "/",
    response_model=InvestigationCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_investigation_endpoint(
    raw_alert: dict,
    db_session: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    investigation_id = create_investigation(raw_alert, db_session)
    return {"investigation_id": investigation_id}