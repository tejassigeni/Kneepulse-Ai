import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.core.security import CurrentPrincipal, assert_physiotherapist_access, require_roles
from app.db.session import DbSession
from app.schemas.assignment import PhysiotherapistPatientRead
from app.schemas.common import PaginatedResponse
from app.schemas.physiotherapist import PhysiotherapistCreate, PhysiotherapistRead
from app.services.assignment_service import AssignmentService
from app.services.physiotherapist_service import PhysiotherapistService

router = APIRouter(prefix="/physiotherapists", tags=["physiotherapists"])


@router.post("", response_model=PhysiotherapistRead, status_code=status.HTTP_201_CREATED)
def create_physiotherapist(
    payload: PhysiotherapistCreate, db: DbSession, principal: CurrentPrincipal
) -> PhysiotherapistRead:
    require_roles(principal, ("admin",))
    return PhysiotherapistService(db).create_physiotherapist(payload)


@router.get("", response_model=PaginatedResponse[PhysiotherapistRead])
def list_physiotherapists(
    db: DbSession,
    principal: CurrentPrincipal,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[PhysiotherapistRead]:
    items, total = PhysiotherapistService(db).list_physiotherapists(limit=limit, offset=offset)
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{physiotherapist_id}", response_model=PhysiotherapistRead)
def get_physiotherapist(
    physiotherapist_id: uuid.UUID,
    db: DbSession,
    principal: CurrentPrincipal,
) -> PhysiotherapistRead:
    return PhysiotherapistService(db).get_physiotherapist(physiotherapist_id)


@router.get("/{physiotherapist_id}/patients", response_model=list[PhysiotherapistPatientRead])
def list_physiotherapist_patients(
    physiotherapist_id: uuid.UUID, db: DbSession, principal: CurrentPrincipal
) -> list[PhysiotherapistPatientRead]:
    assert_physiotherapist_access(principal, physiotherapist_id)
    rows = AssignmentService(db).list_physiotherapist_patients(physiotherapist_id)
    return [
        PhysiotherapistPatientRead(
            assignment_id=row.id,
            assignment_status=row.status,
            assigned_at=row.assigned_at,
            patient=row.patient,
        )
        for row in rows
    ]
