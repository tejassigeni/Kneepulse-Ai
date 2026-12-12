"""Sensor device business logic."""

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.db.models import SensorDevice
from app.repositories.device_repo import DeviceRepository
from app.schemas.device import DeviceCreate


class DeviceService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = DeviceRepository(db)

    def register_device(self, payload: DeviceCreate) -> SensorDevice:
        if self.repo.get_by_code(payload.device_code) is not None:
            raise ConflictError(f"Device code '{payload.device_code}' already exists.")
        device = SensorDevice(
            device_code=payload.device_code,
            device_type=payload.device_type,
            status=payload.status,
            firmware_version=payload.firmware_version,
            configuration_metadata=payload.configuration_metadata,
        )
        self.repo.add(device)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(f"Device code '{payload.device_code}' already exists.") from exc
        self.db.refresh(device)
        return device

    def get_device(self, device_id: uuid.UUID) -> SensorDevice:
        device = self.repo.get_by_id(device_id)
        if device is None:
            raise NotFoundError(f"Device '{device_id}' not found.")
        return device

    def list_devices(
        self, *, limit: int, offset: int, status: str | None = None
    ) -> tuple[list[SensorDevice], int]:
        return self.repo.list_paginated(limit=limit, offset=offset, status=status)
