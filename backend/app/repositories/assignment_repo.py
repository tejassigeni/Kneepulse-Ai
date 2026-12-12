"""Patient-Physiotherapist assignment repository."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db.models import PatientPhysiotherapistAssignment


class AssignmentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, assignment: PatientPhysiotherapistAssignment) -> PatientPhysiotherapistAssignment:
        self.db.add(assignment)
        return assignment

    def get_by_pair(
        self, patient_id: uuid.UUID, physiotherapist_id: uuid.UUID
    ) -> PatientPhysiotherapistAssignment | None:
        stmt = select(PatientPhysiotherapistAssignment).where(
            PatientPhysiotherapistAssignment.patient_id == patient_id,
            PatientPhysiotherapistAssignment.physiotherapist_id == physiotherapist_id,
        )
        return self.db.scalar(stmt)

    def list_for_patient(
        self, patient_id: uuid.UUID
    ) -> list[PatientPhysiotherapistAssignment]:
        stmt = (
            select(PatientPhysiotherapistAssignment)
            .options(joinedload(PatientPhysiotherapistAssignment.physiotherapist))
            .where(PatientPhysiotherapistAssignment.patient_id == patient_id)
            .order_by(PatientPhysiotherapistAssignment.assigned_at.desc())
        )
        return list(self.db.scalars(stmt).all())
