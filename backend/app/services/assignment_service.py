"""Patient-physiotherapist assignment business logic."""

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.db.models import PatientPhysiotherapistAssignment, utc_now
from app.repositories.assignment_repo import AssignmentRepository
from app.repositories.patient_repo import PatientRepository
from app.repositories.physiotherapist_repo import PhysiotherapistRepository
from app.schemas.assignment import AssignmentCreate


class AssignmentService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = AssignmentRepository(db)
        self.patient_repo = PatientRepository(db)
        self.physio_repo = PhysiotherapistRepository(db)

    def create_assignment(self, payload: AssignmentCreate) -> PatientPhysiotherapistAssignment:
        if self.patient_repo.get_by_id(payload.patient_id) is None:
            raise NotFoundError(f"Patient '{payload.patient_id}' not found.")
        if self.physio_repo.get_by_id(payload.physiotherapist_id) is None:
            raise NotFoundError(f"Physiotherapist '{payload.physiotherapist_id}' not found.")
        if self.repo.get_by_pair(payload.patient_id, payload.physiotherapist_id) is not None:
            raise ConflictError(
                "This patient is already assigned to the specified physiotherapist."
            )

        assignment = PatientPhysiotherapistAssignment(
            patient_id=payload.patient_id,
            physiotherapist_id=payload.physiotherapist_id,
            assigned_at=payload.assigned_at or utc_now(),
            status=payload.status,
        )
        self.repo.add(assignment)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Patient-physiotherapist assignment already exists.") from exc
        self.db.refresh(assignment)
        return assignment

    def list_patient_physiotherapists(
        self, patient_id: uuid.UUID
    ) -> list[PatientPhysiotherapistAssignment]:
        if self.patient_repo.get_by_id(patient_id) is None:
            raise NotFoundError(f"Patient '{patient_id}' not found.")
        return self.repo.list_for_patient(patient_id)

    def list_physiotherapist_patients(
        self, physiotherapist_id: uuid.UUID
    ) -> list[PatientPhysiotherapistAssignment]:
        if self.physio_repo.get_by_id(physiotherapist_id) is None:
            raise NotFoundError(f"Physiotherapist '{physiotherapist_id}' not found.")
        return self.repo.list_for_physiotherapist(physiotherapist_id)
