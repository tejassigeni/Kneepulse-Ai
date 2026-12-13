"""Raw sensor sample repository."""

import uuid
from datetime import datetime

from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from app.db.models import RawSensorSample


class SensorSampleRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def find_existing_by_keys(
        self,
        session_id: uuid.UUID,
        keys: list[tuple[str, str, int]],
    ) -> dict[tuple[str, str, int], RawSensorSample]:
        if not keys:
            return {}
        stmt = select(RawSensorSample).where(
            RawSensorSample.session_id == session_id,
            tuple_(
                RawSensorSample.sensor_segment,
                RawSensorSample.limb_side,
                RawSensorSample.sequence_number,
            ).in_(keys),
        )
        rows = self.db.scalars(stmt).all()
        return {
            (row.sensor_segment, row.limb_side, row.sequence_number): row for row in rows
        }

    def add_all(self, samples: list[RawSensorSample]) -> None:
        self.db.add_all(samples)

    def list_paginated(
        self,
        *,
        session_id: uuid.UUID,
        limit: int,
        offset: int,
        sensor_segment: str | None = None,
        limb_side: str | None = None,
        seq_from: int | None = None,
        seq_to: int | None = None,
        captured_from: datetime | None = None,
        captured_to: datetime | None = None,
    ) -> tuple[list[RawSensorSample], int]:
        base = select(RawSensorSample).where(RawSensorSample.session_id == session_id)
        count_stmt = (
            select(func.count())
            .select_from(RawSensorSample)
            .where(RawSensorSample.session_id == session_id)
        )

        filters = []
        if sensor_segment is not None:
            filters.append(RawSensorSample.sensor_segment == sensor_segment)
        if limb_side is not None:
            filters.append(RawSensorSample.limb_side == limb_side)
        if seq_from is not None:
            filters.append(RawSensorSample.sequence_number >= seq_from)
        if seq_to is not None:
            filters.append(RawSensorSample.sequence_number <= seq_to)
        if captured_from is not None:
            filters.append(RawSensorSample.captured_at >= captured_from)
        if captured_to is not None:
            filters.append(RawSensorSample.captured_at <= captured_to)

        for cond in filters:
            base = base.where(cond)
            count_stmt = count_stmt.where(cond)

        total = self.db.scalar(count_stmt) or 0
        stmt = (
            base.order_by(
                RawSensorSample.captured_at.asc(),
                RawSensorSample.sequence_number.asc(),
                RawSensorSample.sensor_segment.asc(),
                RawSensorSample.limb_side.asc(),
            )
            .limit(limit)
            .offset(offset)
        )
        items = list(self.db.scalars(stmt).all())
        return items, total

    def list_all_for_session(
        self,
        session_id: uuid.UUID,
        *,
        limb_side: str | None = None,
    ) -> list[RawSensorSample]:
        stmt = select(RawSensorSample).where(RawSensorSample.session_id == session_id)
        if limb_side is not None:
            stmt = stmt.where(RawSensorSample.limb_side == limb_side)
        stmt = stmt.order_by(
            RawSensorSample.device_timestamp_ms.asc(),
            RawSensorSample.sequence_number.asc(),
            RawSensorSample.sensor_segment.asc(),
        )
        return list(self.db.scalars(stmt).all())
