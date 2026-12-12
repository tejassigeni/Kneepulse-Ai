"""Pydantic schemas for patient-reported Symptom Reports (non-diagnostic)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import AwareUTCDatetime, ORMModel


class SymptomReportCreate(BaseModel):
    pain_score: int = Field(ge=0, le=10)
    stiffness_score: int = Field(ge=0, le=10)
    swelling_reported: bool = False
    notes: str | None = Field(default=None, max_length=1000)
    submitted_at: AwareUTCDatetime | None = None


class SymptomReportRead(ORMModel):
    id: uuid.UUID
    session_id: uuid.UUID
    pain_score: int
    stiffness_score: int
    swelling_reported: bool
    notes: str | None
    submitted_at: datetime
