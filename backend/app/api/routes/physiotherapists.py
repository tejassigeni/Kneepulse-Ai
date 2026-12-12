import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.db.session import DbSession
from app.schemas.common import PaginatedResponse
from app.schemas.physiotherapist import PhysiotherapistCreate, PhysiotherapistRead
from app.services.physiotherapist_service import PhysiotherapistService

router = APIRouter(prefix="/physiotherapists", tags=["physiotherapists"])


@router.post("", response_model=PhysiotherapistRead, status_code=status.HTTP_201_CREATED)
def create_physiotherapist(payload: PhysiotherapistCreate, db: DbSession) -> PhysiotherapistRead:
    return PhysiotherapistService(db).create_physiotherapist(payload)


@router.get("", response_model=PaginatedResponse[PhysiotherapistRead])
def list_physiotherapists(
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[PhysiotherapistRead]:
    items, total = PhysiotherapistService(db).list_physiotherapists(limit=limit, offset=offset)
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{physiotherapist_id}", response_model=PhysiotherapistRead)
def get_physiotherapist(physiotherapist_id: uuid.UUID, db: DbSession) -> PhysiotherapistRead:
    return PhysiotherapistService(db).get_physiotherapist(physiotherapist_id)
