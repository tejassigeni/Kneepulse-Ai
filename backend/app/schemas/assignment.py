"""Pydantic schemas for Patient-Physiotherapist assignments."""

import uuid
from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import AssignmentStatus, AwareUTCDatetime, ORMModel
from app.schemas.patient import PatientRead
from app.schemas.physiotherapist import PhysiotherapistRead


class AssignmentCreate(BaseModel):
    patient_id: uuid.UUID
    physiotherapist_id: uuid.UUID
    status: AssignmentStatus = "active"
    assigned_at: AwareUTCDatetime | None = None


class AssignmentRead(ORMModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    physiotherapist_id: uuid.UUID
    assigned_at: datetime
    status: AssignmentStatus


class PatientPhysiotherapistRead(ORMModel):
    assignment_id: uuid.UUID
    assignment_status: AssignmentStatus
    assigned_at: datetime
    physiotherapist: PhysiotherapistRead


class PhysiotherapistPatientRead(ORMModel):
    assignment_id: uuid.UUID
    assignment_status: AssignmentStatus
    assigned_at: datetime
    patient: PatientRead
