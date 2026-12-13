import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.core.security import CurrentPrincipal, assert_session_access
from app.db.session import DbSession
from app.schemas.common import AwareUTCDatetime, LimbSide, PaginatedResponse, SensorSegment
from app.schemas.sensor import (
    SensorBatchIngestionResult,
    SensorSampleBatchIn,
    SensorSampleRead,
)
from app.services.sensor_ingestion_service import SensorIngestionService

router = APIRouter(prefix="/sessions/{session_id}/samples", tags=["sensor-samples"])


@router.post("/batch", response_model=SensorBatchIngestionResult, status_code=status.HTTP_201_CREATED)
def ingest_sample_batch(
    session_id: uuid.UUID,
    payload: SensorSampleBatchIn,
    db: DbSession,
    principal: CurrentPrincipal,
) -> SensorBatchIngestionResult:
    assert_session_access(db, principal, session_id)
    return SensorIngestionService(db).ingest_batch(session_id, payload)


@router.get("", response_model=PaginatedResponse[SensorSampleRead])
def list_session_samples(
    session_id: uuid.UUID,
    db: DbSession,
    principal: CurrentPrincipal,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    sensor_segment: SensorSegment | None = None,
    limb_side: LimbSide | None = None,
    seq_from: Annotated[int | None, Query(ge=0)] = None,
    seq_to: Annotated[int | None, Query(ge=0)] = None,
    captured_from: AwareUTCDatetime | None = None,
    captured_to: AwareUTCDatetime | None = None,
) -> PaginatedResponse[SensorSampleRead]:
    assert_session_access(db, principal, session_id)
    items, total = SensorIngestionService(db).list_session_samples(
        session_id=session_id,
        limit=limit,
        offset=offset,
        sensor_segment=sensor_segment,
        limb_side=limb_side,
        seq_from=seq_from,
        seq_to=seq_to,
        captured_from=captured_from,
        captured_to=captured_to,
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)
