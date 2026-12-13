"""Pydantic schemas for clinician-configured Exercise Plans."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ExerciseType, LimbSide, ORMModel

PlanStatus = Literal["active", "paused", "completed", "archived"]


class ExercisePlanCreate(BaseModel):
    patient_id: uuid.UUID
    physiotherapist_id: uuid.UUID | None = None
    title: str = Field(min_length=2, max_length=160)
    exercise_type: ExerciseType = "seated_knee_flexion_extension"
    affected_limb: LimbSide = "right"
    instructions: str = Field(min_length=5, max_length=3000)
    target_repetitions: int = Field(default=10, ge=1, le=200)
    target_rom_deg: float = Field(default=80.0, gt=0.0, le=160.0)
    target_max_flexion_deg: float = Field(default=90.0, gt=0.0, le=160.0)
    target_min_extension_deg: float = Field(default=10.0, ge=0.0, le=120.0)
    target_rep_duration_s: float = Field(default=3.5, ge=0.5, le=30.0)
    target_sessions_per_week: int = Field(default=4, ge=1, le=21)
    clinician_notes: str | None = Field(default=None, max_length=2000)
    status: PlanStatus = "active"


class ExercisePlanUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    affected_limb: LimbSide | None = None
    instructions: str | None = Field(default=None, min_length=5, max_length=3000)
    target_repetitions: int | None = Field(default=None, ge=1, le=200)
    target_rom_deg: float | None = Field(default=None, gt=0.0, le=160.0)
    target_max_flexion_deg: float | None = Field(default=None, gt=0.0, le=160.0)
    target_min_extension_deg: float | None = Field(default=None, ge=0.0, le=120.0)
    target_rep_duration_s: float | None = Field(default=None, ge=0.5, le=30.0)
    target_sessions_per_week: int | None = Field(default=None, ge=1, le=21)
    clinician_notes: str | None = Field(default=None, max_length=2000)
    status: PlanStatus | None = None

    @model_validator(mode="after")
    def _ensure_non_empty(self) -> "ExercisePlanUpdate":
        if all(
            getattr(self, field) is None
            for field in (
                "title",
                "affected_limb",
                "instructions",
                "target_repetitions",
                "target_rom_deg",
                "target_max_flexion_deg",
                "target_min_extension_deg",
                "target_rep_duration_s",
                "target_sessions_per_week",
                "clinician_notes",
                "status",
            )
        ):
            raise ValueError("At least one updatable field must be provided.")
        return self


class ExercisePlanRead(ORMModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    physiotherapist_id: uuid.UUID | None
    title: str
    exercise_type: str
    affected_limb: LimbSide
    instructions: str
    target_repetitions: int
    target_rom_deg: float
    target_max_flexion_deg: float
    target_min_extension_deg: float
    target_rep_duration_s: float
    target_sessions_per_week: int
    clinician_notes: str | None
    status: PlanStatus
    created_at: datetime
    updated_at: datetime
