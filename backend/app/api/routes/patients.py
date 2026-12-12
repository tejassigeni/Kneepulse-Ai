import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.db.session import DbSession
from app.schemas.assignment import PatientPhysiotherapistRead
from app.schemas.common import PaginatedResponse
from app.schemas.patient import PatientCreate, PatientRead, PatientUpdate
from app.schemas.session import SessionRead
from app.services.assignment_service import AssignmentService
from app.services.patient_service import PatientService
from app.services.session_service import SessionService

router = APIRouter(prefix="/patients", tags=["patients"])


@router.post("", response_model=PatientRead, status_code=status.HTTP_201_CREATED)
def create_patient(payload: PatientCreate, db: DbSession) -> PatientRead:
    return PatientService(db).create_patient(payload)


@router.get("", response_model=PaginatedResponse[PatientRead])
def list_patients(
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[PatientRead]:
    items, total = PatientService(db).list_patients(limit=limit, offset=offset)
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{patient_id}", response_model=PatientRead)
def get_patient(patient_id: uuid.UUID, db: DbSession) -> PatientRead:
    return PatientService(db).get_patient(patient_id)


@router.patch("/{patient_id}", response_model=PatientRead)
def update_patient(patient_id: uuid.UUID, payload: PatientUpdate, db: DbSession) -> PatientRead:
    return PatientService(db).update_patient(patient_id, payload)


@router.get("/{patient_id}/physiotherapists", response_model=list[PatientPhysiotherapistRead])
def list_patient_physiotherapists(
    patient_id: uuid.UUID, db: DbSession
) -> list[PatientPhysiotherapistRead]:
    rows = AssignmentService(db).list_patient_physiotherapists(patient_id)
    return [
        PatientPhysiotherapistRead(
            assignment_id=row.id,
            assignment_status=row.status,
            assigned_at=row.assigned_at,
            physiotherapist=row.physiotherapist,
        )
        for row in rows
    ]


@router.get("/{patient_id}/sessions", response_model=PaginatedResponse[SessionRead])
def list_patient_sessions(
    patient_id: uuid.UUID,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[SessionRead]:
    items, total = SessionService(db).list_patient_sessions(
        patient_id=patient_id, limit=limit, offset=offset
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)
