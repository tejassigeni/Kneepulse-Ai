import uuid

from fastapi import APIRouter, status

from app.core.security import CurrentPrincipal, assert_session_access
from app.db.session import DbSession
from app.schemas.symptom import SymptomReportCreate, SymptomReportRead
from app.services.symptom_service import SymptomService

router = APIRouter(prefix="/sessions/{session_id}/symptoms", tags=["symptoms"])


@router.post("", response_model=SymptomReportRead, status_code=status.HTTP_201_CREATED)
def create_symptom_report(
    session_id: uuid.UUID,
    payload: SymptomReportCreate,
    db: DbSession,
    principal: CurrentPrincipal,
) -> SymptomReportRead:
    assert_session_access(db, principal, session_id)
    return SymptomService(db).create_report(session_id, payload)


@router.get("", response_model=list[SymptomReportRead])
def list_symptom_reports(
    session_id: uuid.UUID, db: DbSession, principal: CurrentPrincipal
) -> list[SymptomReportRead]:
    assert_session_access(db, principal, session_id)
    return SymptomService(db).list_reports(session_id)
