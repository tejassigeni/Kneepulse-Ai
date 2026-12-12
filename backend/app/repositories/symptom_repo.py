"""Symptom report repository."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import SymptomReport


class SymptomRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, report: SymptomReport) -> SymptomReport:
        self.db.add(report)
        return report

    def list_for_session(self, session_id: uuid.UUID) -> list[SymptomReport]:
        stmt = (
            select(SymptomReport)
            .where(SymptomReport.session_id == session_id)
            .order_by(SymptomReport.submitted_at.desc(), SymptomReport.id.asc())
        )
        return list(self.db.scalars(stmt).all())
