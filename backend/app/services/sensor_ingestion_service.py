"""Transactional two-IMU sensor batch ingestion & historical retrieval service."""

import math
import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    SessionClosedError,
    ValidationDomainError,
)
from app.db.models import RawSensorSample
from app.repositories.device_repo import DeviceRepository
from app.repositories.sensor_repo import SensorSampleRepository
from app.repositories.session_repo import SessionRepository
from app.schemas.sensor import SensorBatchIngestionResult, SensorSampleBatchIn, SensorSampleIn


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _float_eq(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


def _sample_matches_existing(
    existing: RawSensorSample,
    incoming: SensorSampleIn,
    *,
    resolved_device_id: uuid.UUID | None,
    resolved_data_source: str,
) -> bool:
    return (
        existing.device_id == resolved_device_id
        and _as_utc(existing.captured_at) == _as_utc(incoming.captured_at)
        and existing.device_timestamp_ms == incoming.device_timestamp_ms
        and _float_eq(existing.accel_x, incoming.accel_x)
        and _float_eq(existing.accel_y, incoming.accel_y)
        and _float_eq(existing.accel_z, incoming.accel_z)
        and _float_eq(existing.gyro_x, incoming.gyro_x)
        and _float_eq(existing.gyro_y, incoming.gyro_y)
        and _float_eq(existing.gyro_z, incoming.gyro_z)
        and existing.data_source == resolved_data_source
        and existing.schema_version == incoming.schema_version
    )


def _samples_identical(
    a: tuple[SensorSampleIn, uuid.UUID | None, str],
    b: tuple[SensorSampleIn, uuid.UUID | None, str],
) -> bool:
    sa, dev_a, src_a = a
    sb, dev_b, src_b = b
    return (
        dev_a == dev_b
        and src_a == src_b
        and _as_utc(sa.captured_at) == _as_utc(sb.captured_at)
        and sa.device_timestamp_ms == sb.device_timestamp_ms
        and _float_eq(sa.accel_x, sb.accel_x)
        and _float_eq(sa.accel_y, sb.accel_y)
        and _float_eq(sa.accel_z, sb.accel_z)
        and _float_eq(sa.gyro_x, sb.gyro_x)
        and _float_eq(sa.gyro_y, sb.gyro_y)
        and _float_eq(sa.gyro_z, sb.gyro_z)
        and sa.schema_version == sb.schema_version
    )


class SensorIngestionService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()
        self.session_repo = SessionRepository(db)
        self.device_repo = DeviceRepository(db)
        self.sensor_repo = SensorSampleRepository(db)

    def ingest_batch(
        self, session_id: uuid.UUID, batch: SensorSampleBatchIn
    ) -> SensorBatchIngestionResult:
        if len(batch.samples) > self.settings.max_sample_batch_size:
            raise ValidationDomainError(
                f"Batch size {len(batch.samples)} exceeds maximum allowed "
                f"{self.settings.max_sample_batch_size}."
            )
        if batch.schema_version != self.settings.supported_sensor_schema_version:
            raise ValidationDomainError(
                f"Unsupported sensor schema version '{batch.schema_version}'."
            )

        session_obj = self.session_repo.get_by_id(session_id)
        if session_obj is None:
            raise NotFoundError(f"Rehabilitation session '{session_id}' not found.")
        if session_obj.status != "active":
            raise SessionClosedError(
                f"Cannot ingest samples into session '{session_id}' with status '{session_obj.status}'."
            )

        # Resolve and validate device_id and data_source consistency across the batch.
        referenced_devices: set[uuid.UUID] = set()
        if batch.device_id is not None:
            if session_obj.device_id is not None and batch.device_id != session_obj.device_id:
                raise ConflictError("Batch device_id does not match the session's bound device.")
            referenced_devices.add(batch.device_id)

        resolved_items: list[tuple[SensorSampleIn, uuid.UUID | None, str]] = []
        for sample in batch.samples:
            if sample.schema_version != batch.schema_version:
                raise ValidationDomainError(
                    "Sample schema_version does not match batch schema_version."
                )
            resolved_device_id = sample.device_id or batch.device_id or session_obj.device_id
            if (
                sample.device_id is not None
                and session_obj.device_id is not None
                and sample.device_id != session_obj.device_id
            ):
                raise ConflictError("Sample device_id does not match the session's bound device.")
            if resolved_device_id is not None:
                referenced_devices.add(resolved_device_id)

            if sample.data_source is not None and sample.data_source != session_obj.data_source:
                raise ConflictError(
                    f"Sample data_source '{sample.data_source}' does not match session "
                    f"data_source '{session_obj.data_source}'."
                )
            resolved_items.append((sample, resolved_device_id, session_obj.data_source))

        if referenced_devices:
            existing_devices = self.device_repo.get_existing_ids(referenced_devices)
            missing = referenced_devices - existing_devices
            if missing:
                raise NotFoundError(f"Referenced sensor device '{next(iter(missing))}' not found.")

        # Deduplicate within the incoming batch first.
        deduped: dict[tuple[str, str, int], tuple[SensorSampleIn, uuid.UUID | None, str]] = {}
        duplicate_count = 0
        for item in resolved_items:
            sample = item[0]
            key = (sample.sensor_segment, sample.limb_side, sample.sequence_number)
            if key in deduped:
                if _samples_identical(deduped[key], item):
                    duplicate_count += 1
                    continue
                raise ConflictError(
                    f"Conflicting duplicate sample within batch for key "
                    f"({key[0]}, {key[1]}, seq={key[2]})."
                )
            deduped[key] = item

        # Check existing rows in the database for idempotency vs conflict.
        existing_map = self.sensor_repo.find_existing_by_keys(session_id, list(deduped.keys()))
        to_insert: list[RawSensorSample] = []
        for key, (sample, dev_id, src) in deduped.items():
            existing_row = existing_map.get(key)
            if existing_row is not None:
                if _sample_matches_existing(
                    existing_row,
                    sample,
                    resolved_device_id=dev_id,
                    resolved_data_source=src,
                ):
                    duplicate_count += 1
                    continue
                raise ConflictError(
                    f"Conflicting reading for existing sample key "
                    f"({key[0]}, {key[1]}, seq={key[2]}). Existing readings cannot be overwritten."
                )

            to_insert.append(
                RawSensorSample(
                    session_id=session_id,
                    device_id=dev_id,
                    sensor_segment=sample.sensor_segment,
                    limb_side=sample.limb_side,
                    sequence_number=sample.sequence_number,
                    captured_at=_as_utc(sample.captured_at),
                    device_timestamp_ms=sample.device_timestamp_ms,
                    accel_x=sample.accel_x,
                    accel_y=sample.accel_y,
                    accel_z=sample.accel_z,
                    gyro_x=sample.gyro_x,
                    gyro_y=sample.gyro_y,
                    gyro_z=sample.gyro_z,
                    data_source=src,
                    schema_version=sample.schema_version,
                )
            )

        if to_insert:
            self.sensor_repo.add_all(to_insert)
            try:
                self.db.commit()
            except IntegrityError as exc:
                self.db.rollback()
                raise ConflictError(
                    "Concurrent sample conflict during transactional ingestion."
                ) from exc

        return SensorBatchIngestionResult(
            session_id=session_id,
            schema_version=batch.schema_version,
            received_count=len(batch.samples),
            inserted_count=len(to_insert),
            duplicate_count=duplicate_count,
        )

    def list_session_samples(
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
        if self.session_repo.get_by_id(session_id) is None:
            raise NotFoundError(f"Rehabilitation session '{session_id}' not found.")
        if seq_from is not None and seq_to is not None and seq_from > seq_to:
            raise ValidationDomainError("seq_from cannot exceed seq_to.")
        if captured_from is not None and captured_to is not None and captured_from > captured_to:
            raise ValidationDomainError("captured_from cannot be later than captured_to.")

        return self.sensor_repo.list_paginated(
            session_id=session_id,
            limit=limit,
            offset=offset,
            sensor_segment=sensor_segment,
            limb_side=limb_side,
            seq_from=seq_from,
            seq_to=seq_to,
            captured_from=captured_from,
            captured_to=captured_to,
        )
