"""Repository for processed session metrics, anomaly events, and prediction results."""

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db.models import AnomalyEvent, PredictionResult, ProcessedSessionMetric


class AnalyticsRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_session_metrics(self, session_id: uuid.UUID) -> list[ProcessedSessionMetric]:
        stmt = (
            select(ProcessedSessionMetric)
            .where(ProcessedSessionMetric.session_id == session_id)
            .order_by(
                ProcessedSessionMetric.calculated_at.asc(),
                ProcessedSessionMetric.metric_name.asc(),
            )
        )
        return list(self.db.scalars(stmt).all())

    def replace_session_metrics(
        self, session_id: uuid.UUID, metrics: list[ProcessedSessionMetric]
    ) -> list[ProcessedSessionMetric]:
        self.db.execute(
            delete(ProcessedSessionMetric).where(ProcessedSessionMetric.session_id == session_id)
        )
        self.db.add_all(metrics)
        return metrics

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
        base = select(AnomalyEvent).where(AnomalyEvent.patient_id == patient_id)
        count_stmt = (
            select(func.count())
            .select_from(AnomalyEvent)
            .where(AnomalyEvent.patient_id == patient_id)
        )

        filters = []
        if session_id is not None:
            filters.append(AnomalyEvent.session_id == session_id)
        if severity is not None:
            filters.append(AnomalyEvent.severity == severity)
        if review_status is not None:
            filters.append(AnomalyEvent.review_status == review_status)

        for cond in filters:
            base = base.where(cond)
            count_stmt = count_stmt.where(cond)

        total = self.db.scalar(count_stmt) or 0
        stmt = (
            base.order_by(AnomalyEvent.event_timestamp.desc(), AnomalyEvent.id.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all()), total

    def list_patient_predictions(
        self,
        *,
        patient_id: uuid.UUID,
        limit: int,
        offset: int,
        session_id: uuid.UUID | None = None,
    ) -> tuple[list[PredictionResult], int]:
        base = select(PredictionResult).where(PredictionResult.patient_id == patient_id)
        count_stmt = (
            select(func.count())
            .select_from(PredictionResult)
            .where(PredictionResult.patient_id == patient_id)
        )
        if session_id is not None:
            base = base.where(PredictionResult.session_id == session_id)
            count_stmt = count_stmt.where(PredictionResult.session_id == session_id)

        total = self.db.scalar(count_stmt) or 0
        stmt = (
            base.order_by(PredictionResult.generated_at.desc(), PredictionResult.id.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all()), total
