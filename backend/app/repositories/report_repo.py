"""Data access repository for immutable PerformanceReport snapshots."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import PerformanceReport


class PerformanceReportRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, report: PerformanceReport) -> PerformanceReport:
        self.db.add(report)
        self.db.flush()
        return report

    def get_by_id(self, report_id: uuid.UUID) -> PerformanceReport | None:
        return self.db.get(PerformanceReport, report_id)

    def get_latest_for_session(self, session_id: uuid.UUID) -> PerformanceReport | None:
        stmt = (
            select(PerformanceReport)
            .where(PerformanceReport.session_id == session_id)
            .order_by(PerformanceReport.generated_at.desc(), PerformanceReport.created_at.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def list_for_patient(
        self,
        *,
        patient_id: uuid.UUID,
        limit: int = 50,
        offset: int = 0,
        session_id: uuid.UUID | None = None,
    ) -> tuple[list[PerformanceReport], int]:
        stmt = select(PerformanceReport).where(PerformanceReport.patient_id == patient_id)
        cnt_stmt = (
            select(func.count())
            .select_from(PerformanceReport)
            .where(PerformanceReport.patient_id == patient_id)
        )
        if session_id is not None:
            stmt = stmt.where(PerformanceReport.session_id == session_id)
            cnt_stmt = cnt_stmt.where(PerformanceReport.session_id == session_id)

        stmt = stmt.order_by(
            PerformanceReport.generated_at.desc(), PerformanceReport.created_at.desc()
        ).limit(limit).offset(offset)
        items = list(self.db.scalars(stmt).all())
        total = int(self.db.scalar(cnt_stmt) or 0)
        return items, total
