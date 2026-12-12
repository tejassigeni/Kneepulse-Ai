"""Patient repository."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Patient


class PatientRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, patient: Patient) -> Patient:
        self.db.add(patient)
        return patient

    def get_by_id(self, patient_id: uuid.UUID) -> Patient | None:
        return self.db.get(Patient, patient_id)

    def get_by_code(self, patient_code: str) -> Patient | None:
        stmt = select(Patient).where(Patient.patient_code == patient_code)
        return self.db.scalar(stmt)

    def list_paginated(self, *, limit: int, offset: int) -> tuple[list[Patient], int]:
        total = self.db.scalar(select(func.count()).select_from(Patient)) or 0
        stmt = (
            select(Patient)
            .order_by(Patient.created_at.desc(), Patient.patient_code.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self.db.scalars(stmt).all())
        return items, total
