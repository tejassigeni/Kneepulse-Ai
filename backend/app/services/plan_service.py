"""Business logic for clinician-configured Exercise Plans."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.security import AuthPrincipal
from app.db.models import ExercisePlan
from app.repositories.patient_repo import PatientRepository
from app.repositories.physiotherapist_repo import PhysiotherapistRepository
from app.repositories.plan_repo import ExercisePlanRepository
from app.schemas.plan import ExercisePlanCreate, ExercisePlanUpdate


class ExercisePlanService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = ExercisePlanRepository(db)
        self.patient_repo = PatientRepository(db)
        self.physio_repo = PhysiotherapistRepository(db)

    def create_plan(
        self, payload: ExercisePlanCreate, *, principal: AuthPrincipal | None = None
    ) -> ExercisePlan:
        if self.patient_repo.get_by_id(payload.patient_id) is None:
            raise NotFoundError(f"Patient '{payload.patient_id}' not found.")

        physio_id = payload.physiotherapist_id
        if physio_id is None and principal and principal.role == "physiotherapist":
            physio_id = principal.actor_id
        if physio_id is not None and self.physio_repo.get_by_id(physio_id) is None:
            raise NotFoundError(f"Physiotherapist '{physio_id}' not found.")

        plan = ExercisePlan(
            patient_id=payload.patient_id,
            physiotherapist_id=physio_id,
            title=payload.title.strip(),
            exercise_type=payload.exercise_type,
            affected_limb=payload.affected_limb,
            instructions=payload.instructions.strip(),
            target_repetitions=payload.target_repetitions,
            target_rom_deg=payload.target_rom_deg,
            target_max_flexion_deg=payload.target_max_flexion_deg,
            target_min_extension_deg=payload.target_min_extension_deg,
            target_rep_duration_s=payload.target_rep_duration_s,
            target_sessions_per_week=payload.target_sessions_per_week,
            clinician_notes=payload.clinician_notes,
            status=payload.status,
        )
        self.repo.add(plan)
        self.db.commit()
        self.db.refresh(plan)
        return plan

    def get_plan(self, plan_id: uuid.UUID) -> ExercisePlan:
        plan = self.repo.get_by_id(plan_id)
        if plan is None:
            raise NotFoundError(f"Exercise plan '{plan_id}' not found.")
        return plan

    def list_for_patient(self, patient_id: uuid.UUID) -> list[ExercisePlan]:
        if self.patient_repo.get_by_id(patient_id) is None:
            raise NotFoundError(f"Patient '{patient_id}' not found.")
        return self.repo.list_for_patient(patient_id)

    def update_plan(self, plan_id: uuid.UUID, payload: ExercisePlanUpdate) -> ExercisePlan:
        plan = self.get_plan(plan_id)
        updates = payload.model_dump(exclude_unset=True)
        for key, value in updates.items():
            if isinstance(value, str):
                value = value.strip()
            setattr(plan, key, value)
        self.db.commit()
        self.db.refresh(plan)
        return plan
