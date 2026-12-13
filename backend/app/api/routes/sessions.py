import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.core.security import CurrentPrincipal, assert_patient_access, assert_session_access
from app.db.session import DbSession
from app.repositories.assignment_repo import AssignmentRepository
from app.schemas.common import DataSource, PaginatedResponse, SessionStatus
from app.schemas.session import SessionCreate, SessionRead, SessionUpdate
from app.services.session_service import SessionService

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.post("", response_model=SessionRead, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: SessionCreate, db: DbSession, principal: CurrentPrincipal
) -> SessionRead:
    assert_patient_access(db, principal, payload.patient_id)
    return SessionService(db).create_session(payload)


@router.get("", response_model=PaginatedResponse[SessionRead])
def list_sessions(
    db: DbSession,
    principal: CurrentPrincipal,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    patient_id: uuid.UUID | None = None,
    status_filter: Annotated[SessionStatus | None, Query(alias="status")] = None,
    data_source: DataSource | None = None,
) -> PaginatedResponse[SessionRead]:
    allowed_ids: list[uuid.UUID] | None = None
    if principal.role == "patient":
        if patient_id is not None:
            assert_patient_access(db, principal, patient_id)
        allowed_ids = [principal.actor_id] if principal.actor_id else []
    elif principal.role == "physiotherapist":
        if patient_id is not None:
            assert_patient_access(db, principal, patient_id)
        else:
            allowed_ids = (
                AssignmentRepository(db).list_active_patient_ids(principal.actor_id)
                if principal.actor_id
                else []
            )

    items, total = SessionService(db).list_sessions(
        limit=limit,
        offset=offset,
        patient_id=patient_id,
        allowed_patient_ids=allowed_ids,
        status=status_filter,
        data_source=data_source,
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{session_id}", response_model=SessionRead)
def get_session(
    session_id: uuid.UUID, db: DbSession, principal: CurrentPrincipal
) -> SessionRead:
    assert_session_access(db, principal, session_id)
    return SessionService(db).get_session(session_id)


@router.patch("/{session_id}", response_model=SessionRead)
def update_session(
    session_id: uuid.UUID,
    payload: SessionUpdate,
    db: DbSession,
    principal: CurrentPrincipal,
) -> SessionRead:
    assert_session_access(db, principal, session_id)
    return SessionService(db).update_session(session_id, payload)
