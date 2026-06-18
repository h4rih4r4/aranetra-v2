from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Security
from fastapi.security.api_key import APIKeyHeader
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.services.investigation_service import (
    create_investigation,
    get_investigation_by_id,
    get_investigation_story_by_id,
    get_investigation_mitre_by_id,
    get_investigation_evidence_by_id,
    get_investigation_timeline_by_id,
    get_investigations_list,
)
from app.api.schemas import (
    InvestigationCreateResponse,
    InvestigationSummaryResponse,
    InvestigationStoryResponse,
    InvestigationMitreResponse,
    EvidenceResponse,
    InvestigationTimelineReadResponse,
    InvestigationListResponse,
)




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


@router.get(
    "/",
    response_model=list[InvestigationListResponse],
)
def list_investigations_endpoint(
    limit: int = 50,
    db_session: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    investigations = get_investigations_list(db_session, limit)
    return investigations


@router.get(
    "/{investigation_id}",
    response_model=InvestigationSummaryResponse,
)
def get_investigation_endpoint(
    investigation_id: UUID,
    db_session: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    story = get_investigation_by_id(investigation_id, db_session)
    return story


@router.get(
    "/{investigation_id}/story",
    response_model=InvestigationStoryResponse,
)
def get_investigation_story_endpoint(
    investigation_id: UUID,
    db_session: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    story = get_investigation_story_by_id(investigation_id, db_session)
    return story


@router.get(
    "/{investigation_id}/story/mitre",
    response_model=InvestigationMitreResponse,
)
def get_investigation_mitre_endpoint(
    investigation_id: UUID,
    db_session: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    story = get_investigation_mitre_by_id(investigation_id, db_session)
    return story


@router.get(
    "/{investigation_id}/evidence",
    response_model=list[EvidenceResponse],
)
def get_investigation_evidence_endpoint(
    investigation_id: UUID,
    db_session: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    evidence = get_investigation_evidence_by_id(investigation_id, db_session)
    return evidence


@router.get(
    "/{investigation_id}/timeline",
    response_model=InvestigationTimelineReadResponse,
)
def get_investigation_timeline_endpoint(
    investigation_id: UUID,
    db_session: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    timeline = get_investigation_timeline_by_id(investigation_id, db_session)
    return timeline