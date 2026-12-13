import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.core.security import CurrentPrincipal, require_roles
from app.db.session import DbSession
from app.schemas.common import DeviceStatus, PaginatedResponse
from app.schemas.device import DeviceCreate, DeviceRead
from app.services.device_service import DeviceService

router = APIRouter(prefix="/devices", tags=["devices"])


@router.post("", response_model=DeviceRead, status_code=status.HTTP_201_CREATED)
def register_device(
    payload: DeviceCreate, db: DbSession, principal: CurrentPrincipal
) -> DeviceRead:
    require_roles(principal, ("admin", "physiotherapist"))
    return DeviceService(db).register_device(payload)


@router.get("", response_model=PaginatedResponse[DeviceRead])
def list_devices(
    db: DbSession,
    principal: CurrentPrincipal,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    status_filter: Annotated[DeviceStatus | None, Query(alias="status")] = None,
) -> PaginatedResponse[DeviceRead]:
    items, total = DeviceService(db).list_devices(
        limit=limit, offset=offset, status=status_filter
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{device_id}", response_model=DeviceRead)
def get_device(
    device_id: uuid.UUID, db: DbSession, principal: CurrentPrincipal
) -> DeviceRead:
    return DeviceService(db).get_device(device_id)
