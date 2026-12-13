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

    def has_active_assignment(
        self, patient_id: uuid.UUID, physiotherapist_id: uuid.UUID
    ) -> bool:
        stmt = select(PatientPhysiotherapistAssignment.id).where(
            PatientPhysiotherapistAssignment.patient_id == patient_id,
            PatientPhysiotherapistAssignment.physiotherapist_id == physiotherapist_id,
            PatientPhysiotherapistAssignment.status == "active",
        )
        return self.db.scalar(stmt) is not None

    def list_active_patient_ids(self, physiotherapist_id: uuid.UUID) -> list[uuid.UUID]:
        stmt = select(PatientPhysiotherapistAssignment.patient_id).where(
            PatientPhysiotherapistAssignment.physiotherapist_id == physiotherapist_id,
            PatientPhysiotherapistAssignment.status == "active",
        )
        return list(self.db.scalars(stmt).all())

    def list_for_physiotherapist(
        self, physiotherapist_id: uuid.UUID
    ) -> list[PatientPhysiotherapistAssignment]:
        stmt = (
            select(PatientPhysiotherapistAssignment)
            .options(joinedload(PatientPhysiotherapistAssignment.patient))
            .where(PatientPhysiotherapistAssignment.physiotherapist_id == physiotherapist_id)
            .order_by(PatientPhysiotherapistAssignment.assigned_at.desc())
        )
        return list(self.db.scalars(stmt).all())
