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

    def list_paginated(
        self,
        *,
        limit: int,
        offset: int,
        allowed_patient_ids: list[uuid.UUID] | None = None,
    ) -> tuple[list[Patient], int]:
        base = select(Patient)
        count_stmt = select(func.count()).select_from(Patient)
        if allowed_patient_ids is not None:
            if not allowed_patient_ids:
                return [], 0
            base = base.where(Patient.id.in_(allowed_patient_ids))
            count_stmt = count_stmt.where(Patient.id.in_(allowed_patient_ids))

        total = self.db.scalar(count_stmt) or 0
        stmt = (
            base.order_by(Patient.created_at.desc(), Patient.patient_code.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self.db.scalars(stmt).all())
        return items, total
