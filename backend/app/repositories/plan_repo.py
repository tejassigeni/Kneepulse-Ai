"""Data access repository for clinician-configured Exercise Plans."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ExercisePlan


class ExercisePlanRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, plan: ExercisePlan) -> ExercisePlan:
        self.db.add(plan)
        self.db.flush()
        return plan

    def get_by_id(self, plan_id: uuid.UUID) -> ExercisePlan | None:
        return self.db.get(ExercisePlan, plan_id)

    def list_for_patient(self, patient_id: uuid.UUID) -> list[ExercisePlan]:
        stmt = (
            select(ExercisePlan)
            .where(ExercisePlan.patient_id == patient_id)
            .order_by(ExercisePlan.updated_at.desc(), ExercisePlan.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def get_active_for_patient(self, patient_id: uuid.UUID) -> ExercisePlan | None:
        stmt = (
            select(ExercisePlan)
            .where(ExercisePlan.patient_id == patient_id, ExercisePlan.status == "active")
            .order_by(ExercisePlan.updated_at.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)
