import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.db.session import DbSession
from app.schemas.analytics import (
    AnomalyEventRead,
    PredictionResultRead,
    ProcessedMetricRead,
    SessionProcessRequest,
    SessionProcessResponse,
)
from app.schemas.common import AnomalySeverity, PaginatedResponse, ReviewStatus
from app.services.analytics_service import AnalyticsService
from app.services.processing_service import ProcessingService

router = APIRouter(tags=["analytics"])


@router.get("/sessions/{session_id}/metrics", response_model=list[ProcessedMetricRead])
def list_session_metrics(session_id: uuid.UUID, db: DbSession) -> list[ProcessedMetricRead]:
    return AnalyticsService(db).list_session_metrics(session_id)


@router.post("/sessions/{session_id}/process", response_model=SessionProcessResponse)
def process_session_samples(
    session_id: uuid.UUID,
    db: DbSession,
    payload: SessionProcessRequest | None = None,
) -> SessionProcessResponse:
    return ProcessingService(db).process_session(session_id, payload)


@router.get("/patients/{patient_id}/anomalies", response_model=PaginatedResponse[AnomalyEventRead])
def list_patient_anomalies(
    patient_id: uuid.UUID,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    session_id: uuid.UUID | None = None,
    severity: AnomalySeverity | None = None,
    review_status: ReviewStatus | None = None,
) -> PaginatedResponse[AnomalyEventRead]:
    items, total = AnalyticsService(db).list_patient_anomalies(
        patient_id=patient_id,
        limit=limit,
        offset=offset,
        session_id=session_id,
        severity=severity,
        review_status=review_status,
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/patients/{patient_id}/predictions",
    response_model=PaginatedResponse[PredictionResultRead],
)
def list_patient_predictions(
    patient_id: uuid.UUID,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    session_id: uuid.UUID | None = None,
) -> PaginatedResponse[PredictionResultRead]:
    items, total = AnalyticsService(db).list_patient_predictions(
        patient_id=patient_id,
        limit=limit,
        offset=offset,
        session_id=session_id,
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)
