"""Sensor device repository."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import SensorDevice


class DeviceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, device: SensorDevice) -> SensorDevice:
        self.db.add(device)
        return device

    def get_by_id(self, device_id: uuid.UUID) -> SensorDevice | None:
        return self.db.get(SensorDevice, device_id)

    def get_by_code(self, device_code: str) -> SensorDevice | None:
        stmt = select(SensorDevice).where(SensorDevice.device_code == device_code)
        return self.db.scalar(stmt)

    def get_existing_ids(self, device_ids: set[uuid.UUID]) -> set[uuid.UUID]:
        if not device_ids:
            return set()
        stmt = select(SensorDevice.id).where(SensorDevice.id.in_(device_ids))
        return set(self.db.scalars(stmt).all())

    def list_paginated(
        self, *, limit: int, offset: int, status: str | None = None
    ) -> tuple[list[SensorDevice], int]:
        base = select(SensorDevice)
        count_stmt = select(func.count()).select_from(SensorDevice)
        if status is not None:
            base = base.where(SensorDevice.status == status)
            count_stmt = count_stmt.where(SensorDevice.status == status)
        total = self.db.scalar(count_stmt) or 0
        stmt = (
            base.order_by(SensorDevice.created_at.desc(), SensorDevice.device_code.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self.db.scalars(stmt).all())
        return items, total
