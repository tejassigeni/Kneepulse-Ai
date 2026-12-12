"""Versioned sensor-data contract (v1.0) and ingestion/query schemas."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas.common import AwareUTCDatetime, DataSource, LimbSide, ORMModel, SensorSegment

# Physical IMU sanity bounds: +/- 200 m/s^2 (~20g) and +/- 50 rad/s (~2860 deg/s).
AccelAxis = Annotated[float, Field(allow_inf_nan=False, ge=-200.0, le=200.0)]
GyroAxis = Annotated[float, Field(allow_inf_nan=False, ge=-50.0, le=50.0)]


class SensorSampleIn(BaseModel):
    """Single IMU reading matching sensor-data contract v1.0."""

    device_id: uuid.UUID | None = None
    sensor_segment: SensorSegment
    limb_side: LimbSide
    sequence_number: int = Field(ge=0)
    captured_at: AwareUTCDatetime
    device_timestamp_ms: int = Field(ge=0)
    accel_x: AccelAxis
    accel_y: AccelAxis
    accel_z: AccelAxis
    gyro_x: GyroAxis
    gyro_y: GyroAxis
    gyro_z: GyroAxis
    data_source: DataSource | None = None
    schema_version: Literal["1.0"] = "1.0"


class SensorSampleBatchIn(BaseModel):
    """Transactional batch ingestion envelope shared by simulator, datasets, and ESP32."""

    schema_version: Literal["1.0"] = "1.0"
    accel_unit: Literal["m/s2"] = "m/s2"
    gyro_unit: Literal["rad/s"] = "rad/s"
    device_id: uuid.UUID | None = None
    samples: list[SensorSampleIn] = Field(min_length=1)


class SensorSampleRead(ORMModel):
    id: uuid.UUID
    session_id: uuid.UUID
    device_id: uuid.UUID | None
    sensor_segment: SensorSegment
    limb_side: LimbSide
    sequence_number: int
    captured_at: datetime
    device_timestamp_ms: int
    accel_x: float
    accel_y: float
    accel_z: float
    gyro_x: float
    gyro_y: float
    gyro_z: float
    data_source: DataSource
    schema_version: str
    ingested_at: datetime


class SensorBatchIngestionResult(BaseModel):
    session_id: uuid.UUID
    schema_version: str
    received_count: int
    inserted_count: int
    duplicate_count: int
