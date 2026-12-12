"""Pydantic schemas for Sensor Devices."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import DeviceStatus, ORMModel


class DeviceCreate(BaseModel):
    device_code: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    device_type: str = Field(min_length=2, max_length=64)
    status: DeviceStatus = "active"
    firmware_version: str | None = Field(default=None, max_length=64)
    configuration_metadata: dict[str, Any] = Field(default_factory=dict)


class DeviceRead(ORMModel):
    id: uuid.UUID
    device_code: str
    device_type: str
    status: DeviceStatus
    firmware_version: str | None
    configuration_metadata: dict[str, Any]
    created_at: datetime
