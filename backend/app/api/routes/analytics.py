import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.security import (
    CurrentPrincipal,
    assert_patient_access,
    assert_session_access,
    require_roles,
)
from app.db.session import DbSession
from app.schemas.analytics import (
    AnomalyEventRead,
    AnomalyReviewUpdate,
    PatientBaselineResponse,
    PredictionGenerationResponse,
    PredictionResultRead,
    ProcessedMetricRead,
    SessionAnomalyAnalysisResponse,
    SessionComparisonResponse,
    SessionProcessRequest,
    SessionProcessResponse,
    SessionSummaryResponse,
)
from app.schemas.common import AnomalySeverity, PaginatedResponse, ReviewStatus
from app.services.analytics_service import AnalyticsService
from app.services.ml_service import MLService
from app.services.processing_service import ProcessingService

router = APIRouter(tags=["analytics"])


@router.get("/sessions/{session_id}/metrics", response_model=list[ProcessedMetricRead])
def list_session_metrics(
    session_id: uuid.UUID, db: DbSession, principal: CurrentPrincipal
) -> list[ProcessedMetricRead]:
    assert_session_access(db, principal, session_id)
    return AnalyticsService(db).list_session_metrics(session_id)


@router.get("/sessions/{session_id}/summary", response_model=SessionSummaryResponse)
def get_session_summary(
    session_id: uuid.UUID, db: DbSession, principal: CurrentPrincipal
) -> SessionSummaryResponse:
    assert_session_access(db, principal, session_id)
    return AnalyticsService(db).build_session_summary(session_id)


@router.post("/sessions/{session_id}/process", response_model=SessionProcessResponse)
def process_session_samples(
    session_id: uuid.UUID,
    db: DbSession,
    principal: CurrentPrincipal,
    payload: SessionProcessRequest | None = None,
) -> SessionProcessResponse:
    assert_session_access(db, principal, session_id)
    return ProcessingService(db).process_session(session_id, payload)


@router.get("/patients/{patient_id}/anomalies", response_model=PaginatedResponse[AnomalyEventRead])
def list_patient_anomalies(
    patient_id: uuid.UUID,
    db: DbSession,
    principal: CurrentPrincipal,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    session_id: uuid.UUID | None = None,
    severity: AnomalySeverity | None = None,
    review_status: ReviewStatus | None = None,
) -> PaginatedResponse[AnomalyEventRead]:
    assert_patient_access(db, principal, patient_id)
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
    principal: CurrentPrincipal,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    session_id: uuid.UUID | None = None,
) -> PaginatedResponse[PredictionResultRead]:
    assert_patient_access(db, principal, patient_id)
    items, total = AnalyticsService(db).list_patient_predictions(
        patient_id=patient_id,
        limit=limit,
        offset=offset,
        session_id=session_id,
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/patients/{patient_id}/baseline", response_model=PatientBaselineResponse)
def get_patient_baseline(
    patient_id: uuid.UUID, db: DbSession, principal: CurrentPrincipal
) -> PatientBaselineResponse:
    assert_patient_access(db, principal, patient_id)
    return MLService(db).get_patient_baseline(patient_id)


@router.post(
    "/sessions/{session_id}/anomalies/detect",
    response_model=SessionAnomalyAnalysisResponse,
)
def detect_session_anomalies(
    session_id: uuid.UUID, db: DbSession, principal: CurrentPrincipal
) -> SessionAnomalyAnalysisResponse:
    assert_session_access(db, principal, session_id)
    return MLService(db).detect_session_anomalies(session_id)


@router.patch("/anomalies/{anomaly_id}/review", response_model=AnomalyEventRead)
def review_anomaly(
    anomaly_id: uuid.UUID,
    payload: AnomalyReviewUpdate,
    db: DbSession,
    principal: CurrentPrincipal,
) -> AnomalyEventRead:
    require_roles(principal, ("admin", "physiotherapist"))
    svc = MLService(db)
    anomaly = svc.get_anomaly(anomaly_id)
    assert_patient_access(db, principal, anomaly.patient_id)
    return svc.update_anomaly_review(anomaly_id, payload.review_status)


@router.get(
    "/sessions/{session_a_id}/compare/{session_b_id}",
    response_model=SessionComparisonResponse,
)
def compare_sessions(
    session_a_id: uuid.UUID,
    session_b_id: uuid.UUID,
    db: DbSession,
    principal: CurrentPrincipal,
) -> SessionComparisonResponse:
    assert_session_access(db, principal, session_a_id)
    assert_session_access(db, principal, session_b_id)
    return MLService(db).compare_two_sessions(session_a_id, session_b_id)


@router.post(
    "/patients/{patient_id}/predictions/generate",
    response_model=PredictionGenerationResponse,
)
def generate_patient_predictions(
    patient_id: uuid.UUID, db: DbSession, principal: CurrentPrincipal
) -> PredictionGenerationResponse:
    assert_patient_access(db, principal, patient_id)
    return MLService(db).generate_patient_predictions(patient_id)
