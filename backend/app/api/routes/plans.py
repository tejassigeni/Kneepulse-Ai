"""REST endpoints for clinician-configured Exercise Plans."""

import uuid

from fastapi import APIRouter, status

from app.core.security import CurrentPrincipal, assert_patient_access, require_roles
from app.db.session import DbSession
from app.schemas.plan import ExercisePlanCreate, ExercisePlanRead, ExercisePlanUpdate
from app.services.plan_service import ExercisePlanService

router = APIRouter(tags=["exercise-plans"])


@router.post("/plans", response_model=ExercisePlanRead, status_code=status.HTTP_201_CREATED)
def create_exercise_plan(
    payload: ExercisePlanCreate,
    db: DbSession,
    principal: CurrentPrincipal,
) -> ExercisePlanRead:
    require_roles(principal, ("physiotherapist", "admin"))
    assert_patient_access(db, principal, payload.patient_id)
    return ExercisePlanService(db).create_plan(payload, principal=principal)


@router.get("/patients/{patient_id}/plans", response_model=list[ExercisePlanRead])
def list_patient_plans(
    patient_id: uuid.UUID,
    db: DbSession,
    principal: CurrentPrincipal,
) -> list[ExercisePlanRead]:
    assert_patient_access(db, principal, patient_id)
    return ExercisePlanService(db).list_for_patient(patient_id)


@router.get("/plans/{plan_id}", response_model=ExercisePlanRead)
def get_exercise_plan(
    plan_id: uuid.UUID,
    db: DbSession,
    principal: CurrentPrincipal,
) -> ExercisePlanRead:
    svc = ExercisePlanService(db)
    plan = svc.get_plan(plan_id)
    assert_patient_access(db, principal, plan.patient_id)
    return plan


@router.patch("/plans/{plan_id}", response_model=ExercisePlanRead)
def update_exercise_plan(
    plan_id: uuid.UUID,
    payload: ExercisePlanUpdate,
    db: DbSession,
    principal: CurrentPrincipal,
) -> ExercisePlanRead:
    require_roles(principal, ("physiotherapist", "admin"))
    svc = ExercisePlanService(db)
    plan = svc.get_plan(plan_id)
    assert_patient_access(db, principal, plan.patient_id)
    return svc.update_plan(plan_id, payload)
