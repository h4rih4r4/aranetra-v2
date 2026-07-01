"""Investigation router — Epic 9 REST API, updated in Epic 12 for JWT RBAC.

Changes from Epic 12:
- Replaced static X-API-Key dependency with JWT role guards (ADR-013).
- POST /investigations/ — requires 'system' role.
- GET  /investigations/* — requires 'analyst' or above.
- PATCH /investigations/{id}/state — new endpoint, requires 'analyst' or 'manager'.
  Writes an InvestigationStateTransition audit record per ADR-013 Phase 3.
"""

from __future__ import annotations

import uuid
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_analyst, require_system, require_manager, _require_role
from app.api.rate_limit import rate_limit_investigations_post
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
from app.models.attack_story import AttackStory, InvestigationState
from app.models.investigation_audit import InvestigationStateTransition
from app.models.user import User, UserRole


# ---------------------------------------------------------------------------
# State transition request schema (inline — no separate schema file change needed)
# ---------------------------------------------------------------------------

class StateTransitionRequest(BaseModel):
    """Payload for PATCH /investigations/{id}/state."""

    state: InvestigationState = Field(..., description="The target investigation state.")
    reason: str | None = Field(None, description="Optional reason for the state change.")


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

router = APIRouter(prefix="/investigations", tags=["investigations"])

# Analyst-or-manager guard (read + triage + lifecycle)
_analyst_or_manager = _require_role([UserRole.analyst, UserRole.manager])


@router.post(
    "/",
    response_model=InvestigationCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_investigation_endpoint(
    raw_alert: dict,
    db_session: Session = Depends(get_db),
    _current_user: User = Depends(require_system),
    _rl: None = Depends(rate_limit_investigations_post),
):
    """Create an investigation from a raw alert.  Requires 'system' role."""
    investigation_id = create_investigation(raw_alert, db_session)
    return {"investigation_id": investigation_id}


@router.get(
    "/",
    response_model=list[InvestigationListResponse],
)
def list_investigations_endpoint(
    limit: int = 50,
    db_session: Session = Depends(get_db),
    _current_user: User = Depends(require_analyst),
):
    """List investigations.  Requires 'analyst' or above."""
    investigations = get_investigations_list(db_session, limit)
    return investigations


@router.get(
    "/{investigation_id}",
    response_model=InvestigationSummaryResponse,
)
def get_investigation_endpoint(
    investigation_id: UUID,
    db_session: Session = Depends(get_db),
    _current_user: User = Depends(require_analyst),
):
    """Get investigation summary.  Requires 'analyst' or above."""
    story = get_investigation_by_id(investigation_id, db_session)
    return story


@router.patch(
    "/{investigation_id}/state",
    status_code=status.HTTP_200_OK,
    summary="Transition investigation state (analyst/manager)",
)
def update_investigation_state(
    investigation_id: UUID,
    payload: StateTransitionRequest,
    db_session: Session = Depends(get_db),
    current_user: User = Depends(_analyst_or_manager),
):
    """Transition the lifecycle state of an investigation.

    Requires 'analyst' or 'manager' role.  Writes an audit row to
    investigation_state_transitions per ADR-013 Phase 3.
    """
    story = db_session.query(AttackStory).filter(AttackStory.id == investigation_id).first()
    if not story:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation {investigation_id} not found.",
        )

    from_state = story.investigation_state
    to_state = payload.state

    # Record audit row
    transition = InvestigationStateTransition(
        id=uuid.uuid4(),
        story_id=investigation_id,
        from_state=from_state,
        to_state=to_state,
        actor_type=current_user.role.value,
        actor_id=str(current_user.id),
        reason=payload.reason,
    )
    db_session.add(transition)

    # Apply the state change
    story.investigation_state = to_state

    db_session.commit()

    return {
        "investigation_id": str(investigation_id),
        "from_state": from_state.value if from_state else None,
        "to_state": to_state.value,
    }


@router.get(
    "/{investigation_id}/story",
    response_model=InvestigationStoryResponse,
)
def get_investigation_story_endpoint(
    investigation_id: UUID,
    db_session: Session = Depends(get_db),
    _current_user: User = Depends(require_analyst),
):
    """Get investigation story.  Requires 'analyst' or above."""
    story = get_investigation_story_by_id(investigation_id, db_session)
    return story


@router.get(
    "/{investigation_id}/story/mitre",
    response_model=InvestigationMitreResponse,
)
def get_investigation_mitre_endpoint(
    investigation_id: UUID,
    db_session: Session = Depends(get_db),
    _current_user: User = Depends(require_analyst),
):
    """Get MITRE mappings.  Requires 'analyst' or above."""
    story = get_investigation_mitre_by_id(investigation_id, db_session)
    return story


@router.get(
    "/{investigation_id}/evidence",
    response_model=list[EvidenceResponse],
)
def get_investigation_evidence_endpoint(
    investigation_id: UUID,
    db_session: Session = Depends(get_db),
    _current_user: User = Depends(require_analyst),
):
    """Get evidence list.  Requires 'analyst' or above."""
    evidence = get_investigation_evidence_by_id(investigation_id, db_session)
    return evidence


@router.get(
    "/{investigation_id}/timeline",
    response_model=InvestigationTimelineReadResponse,
)
def get_investigation_timeline_endpoint(
    investigation_id: UUID,
    db_session: Session = Depends(get_db),
    _current_user: User = Depends(require_analyst),
):
    """Get investigation timeline.  Requires 'analyst' or above."""
    timeline = get_investigation_timeline_by_id(investigation_id, db_session)
    return timeline