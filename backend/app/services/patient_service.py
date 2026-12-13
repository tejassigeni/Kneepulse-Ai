"""Patient business logic."""

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.db.models import Patient
from app.repositories.patient_repo import PatientRepository
from app.schemas.patient import PatientCreate, PatientUpdate


class PatientService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = PatientRepository(db)

    def create_patient(self, payload: PatientCreate) -> Patient:
        if self.repo.get_by_code(payload.patient_code) is not None:
            raise ConflictError(f"Patient code '{payload.patient_code}' already exists.")
        patient = Patient(patient_code=payload.patient_code, display_name=payload.display_name)
        self.repo.add(patient)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(f"Patient code '{payload.patient_code}' already exists.") from exc
        self.db.refresh(patient)
        return patient

    def get_patient(self, patient_id: uuid.UUID) -> Patient:
        patient = self.repo.get_by_id(patient_id)
        if patient is None:
            raise NotFoundError(f"Patient '{patient_id}' not found.")
        return patient

    def list_patients(
        self,
        *,
        limit: int,
        offset: int,
        allowed_patient_ids: list[uuid.UUID] | None = None,
    ) -> tuple[list[Patient], int]:
        return self.repo.list_paginated(
            limit=limit, offset=offset, allowed_patient_ids=allowed_patient_ids
        )

    def update_patient(self, patient_id: uuid.UUID, payload: PatientUpdate) -> Patient:
        patient = self.get_patient(patient_id)
        if payload.patient_code is not None and payload.patient_code != patient.patient_code:
            existing = self.repo.get_by_code(payload.patient_code)
            if existing is not None and existing.id != patient.id:
                raise ConflictError(f"Patient code '{payload.patient_code}' already exists.")
            patient.patient_code = payload.patient_code
        if payload.display_name is not None:
            patient.display_name = payload.display_name
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Patient update violated uniqueness constraints.") from exc
        self.db.refresh(patient)
        return patient
