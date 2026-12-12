"""Symptom report business logic (patient-reported, non-diagnostic)."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.db.models import SymptomReport, utc_now
from app.repositories.session_repo import SessionRepository
from app.repositories.symptom_repo import SymptomRepository
from app.schemas.symptom import SymptomReportCreate


class SymptomService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = SymptomRepository(db)
        self.session_repo = SessionRepository(db)

    def create_report(
        self, session_id: uuid.UUID, payload: SymptomReportCreate
    ) -> SymptomReport:
        if self.session_repo.get_by_id(session_id) is None:
            raise NotFoundError(f"Rehabilitation session '{session_id}' not found.")
        report = SymptomReport(
            session_id=session_id,
            pain_score=payload.pain_score,
            stiffness_score=payload.stiffness_score,
            swelling_reported=payload.swelling_reported,
            notes=payload.notes,
            submitted_at=payload.submitted_at or utc_now(),
        )
        self.repo.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report

    def list_reports(self, session_id: uuid.UUID) -> list[SymptomReport]:
        if self.session_repo.get_by_id(session_id) is None:
            raise NotFoundError(f"Rehabilitation session '{session_id}' not found.")
        return self.repo.list_for_session(session_id)
