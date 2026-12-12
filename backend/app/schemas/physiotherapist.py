"""Pydantic schemas for Physiotherapists."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class PhysiotherapistCreate(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    reference_code: str | None = Field(
        default=None, min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"
    )


class PhysiotherapistRead(ORMModel):
    id: uuid.UUID
    display_name: str
    reference_code: str | None
    created_at: datetime
    updated_at: datetime
