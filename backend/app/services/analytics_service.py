"""Read-only analytics & ML record retrieval service (no ML/processing logic in Phase 2)."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.db.models import AnomalyEvent, PredictionResult, ProcessedSessionMetric
from app.repositories.analytics_repo import AnalyticsRepository
from app.repositories.patient_repo import PatientRepository
from app.repositories.session_repo import SessionRepository


class AnalyticsService:
    def __init__(self, db: Session) -> None:
        self.repo = AnalyticsRepository(db)
        self.patient_repo = PatientRepository(db)
        self.session_repo = SessionRepository(db)

    def list_session_metrics(self, session_id: uuid.UUID) -> list[ProcessedSessionMetric]:
        if self.session_repo.get_by_id(session_id) is None:
            raise NotFoundError(f"Rehabilitation session '{session_id}' not found.")
        return self.repo.list_session_metrics(session_id)

    def list_patient_anomalies(
        self,
        *,
        patient_id: uuid.UUID,
        limit: int,
        offset: int,
        session_id: uuid.UUID | None = None,
        severity: str | None = None,
        review_status: str | None = None,
    ) -> tuple[list[AnomalyEvent], int]:
        if self.patient_repo.get_by_id(patient_id) is None:
            raise NotFoundError(f"Patient '{patient_id}' not found.")
        return self.repo.list_patient_anomalies(
            patient_id=patient_id,
            limit=limit,
            offset=offset,
            session_id=session_id,
            severity=severity,
            review_status=review_status,
        )

    def list_patient_predictions(
        self,
        *,
        patient_id: uuid.UUID,
        limit: int,
        offset: int,
        session_id: uuid.UUID | None = None,
    ) -> tuple[list[PredictionResult], int]:
        if self.patient_repo.get_by_id(patient_id) is None:
            raise NotFoundError(f"Patient '{patient_id}' not found.")
        return self.repo.list_patient_predictions(
            patient_id=patient_id,
            limit=limit,
            offset=offset,
            session_id=session_id,
        )
