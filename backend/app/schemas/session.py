"""Pydantic schemas for Rehabilitation Sessions."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import (
    AwareUTCDatetime,
    DataSource,
    ExerciseType,
    LimbSide,
    ORMModel,
    SessionStatus,
)


class SessionCreate(BaseModel):
    patient_id: uuid.UUID
    device_id: uuid.UUID | None = None
    exercise_plan_id: uuid.UUID | None = None
    exercise_type: ExerciseType = "seated_knee_flexion_extension"
    affected_limb: LimbSide
    data_source: DataSource
    started_at: AwareUTCDatetime | None = None
    notes: str | None = Field(default=None, max_length=2000)


class SessionUpdate(BaseModel):
    status: SessionStatus | None = None
    ended_at: AwareUTCDatetime | None = None
    notes: str | None = Field(default=None, max_length=2000)
    device_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _ensure_non_empty(self) -> "SessionUpdate":
        if (
            self.status is None
            and self.ended_at is None
            and self.notes is None
            and self.device_id is None
        ):
            raise ValueError("At least one updatable field must be provided.")
        return self


class SessionRead(ORMModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    device_id: uuid.UUID | None
    exercise_plan_id: uuid.UUID | None = None
    exercise_type: str
    affected_limb: LimbSide
    started_at: datetime
    ended_at: datetime | None
    data_source: DataSource
    status: SessionStatus
    notes: str | None
    created_at: datetime
    updated_at: datetime
