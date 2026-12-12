import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.db.session import DbSession
from app.schemas.common import DataSource, PaginatedResponse, SessionStatus
from app.schemas.session import SessionCreate, SessionRead, SessionUpdate
from app.services.session_service import SessionService

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.post("", response_model=SessionRead, status_code=status.HTTP_201_CREATED)
def create_session(payload: SessionCreate, db: DbSession) -> SessionRead:
    return SessionService(db).create_session(payload)


@router.get("", response_model=PaginatedResponse[SessionRead])
def list_sessions(
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    patient_id: uuid.UUID | None = None,
    status_filter: Annotated[SessionStatus | None, Query(alias="status")] = None,
    data_source: DataSource | None = None,
) -> PaginatedResponse[SessionRead]:
    items, total = SessionService(db).list_sessions(
        limit=limit,
        offset=offset,
        patient_id=patient_id,
        status=status_filter,
        data_source=data_source,
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{session_id}", response_model=SessionRead)
def get_session(session_id: uuid.UUID, db: DbSession) -> SessionRead:
    return SessionService(db).get_session(session_id)


@router.patch("/{session_id}", response_model=SessionRead)
def update_session(
    session_id: uuid.UUID, payload: SessionUpdate, db: DbSession
) -> SessionRead:
    return SessionService(db).update_session(session_id, payload)
