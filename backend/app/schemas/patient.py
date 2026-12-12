"""Pydantic schemas for Patients."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class PatientCreate(BaseModel):
    patient_code: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    display_name: str = Field(min_length=1, max_length=120)


class PatientUpdate(BaseModel):
    patient_code: str | None = Field(
        default=None, min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"
    )
    display_name: str | None = Field(default=None, min_length=1, max_length=120)


class PatientRead(ORMModel):
    id: uuid.UUID
    patient_code: str
    display_name: str
    created_at: datetime
    updated_at: datetime
