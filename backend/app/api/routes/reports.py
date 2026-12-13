"""REST routes for Personalised Knee Performance Report snapshots and clinician review."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.core.security import (
    CurrentPrincipal,
    assert_patient_access,
    assert_session_access,
    require_roles,
)
from app.db.session import DbSession
from app.schemas.common import PaginatedResponse
from app.schemas.report import (
    PerformanceReportGenerateRequest,
    PerformanceReportListItem,
    PerformanceReportRead,
    PerformanceReportReviewUpdate,
)
from app.services.performance_report_service import PerformanceReportService

router = APIRouter(tags=["performance-reports"])


@router.get(
    "/sessions/{session_id}/performance-report",
    response_model=PerformanceReportRead,
    summary="Fetch latest stored Performance Report snapshot for a session (or generate one)",
)
def get_session_performance_report(
    session_id: uuid.UUID,
    db: DbSession,
    principal: CurrentPrincipal,
) -> PerformanceReportRead:
    assert_session_access(db, principal, session_id)
    return PerformanceReportService(db).get_or_generate_for_session(session_id, regenerate=False)


@router.post(
    "/sessions/{session_id}/performance-report/generate",
    response_model=PerformanceReportRead,
    status_code=status.HTTP_201_CREATED,
    summary="Generate and persist a new immutable Performance Report snapshot for a session",
)
def generate_session_performance_report(
    session_id: uuid.UUID,
    db: DbSession,
    principal: CurrentPrincipal,
    payload: PerformanceReportGenerateRequest | None = None,
) -> PerformanceReportRead:
    assert_session_access(db, principal, session_id)
    if payload is not None and (payload.weights is not None or payload.scoring_config_version is not None):
        require_roles(principal, ("physiotherapist", "admin"))
    return PerformanceReportService(db).get_or_generate_for_session(
        session_id,
        regenerate=True,
        config_request=payload,
    )


@router.get(
    "/patients/{patient_id}/performance-reports",
    response_model=PaginatedResponse[PerformanceReportListItem],
    summary="List stored historical Performance Report snapshots for a patient",
)
def list_patient_performance_reports(
    patient_id: uuid.UUID,
    db: DbSession,
    principal: CurrentPrincipal,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    session_id: uuid.UUID | None = None,
) -> PaginatedResponse[PerformanceReportListItem]:
    assert_patient_access(db, principal, patient_id)
    items, total = PerformanceReportService(db).list_for_patient(
        patient_id=patient_id, limit=limit, offset=offset, session_id=session_id
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/performance-reports/{report_id}",
    response_model=PerformanceReportRead,
    summary="Fetch a specific immutable Performance Report snapshot by ID",
)
def get_performance_report_by_id(
    report_id: uuid.UUID,
    db: DbSession,
    principal: CurrentPrincipal,
) -> PerformanceReportRead:
    svc = PerformanceReportService(db)
    report = svc.get_report(report_id)
    assert_patient_access(db, principal, report.patient_id)
    return report


@router.patch(
    "/performance-reports/{report_id}/review",
    response_model=PerformanceReportRead,
    summary="Save clinician review status and notes on a Performance Report",
)
def review_performance_report(
    report_id: uuid.UUID,
    payload: PerformanceReportReviewUpdate,
    db: DbSession,
    principal: CurrentPrincipal,
) -> PerformanceReportRead:
    require_roles(principal, ("physiotherapist", "admin"))
    svc = PerformanceReportService(db)
    report = svc.get_report(report_id)
    assert_patient_access(db, principal, report.patient_id)
    return svc.review_report(report_id, payload, principal=principal)
