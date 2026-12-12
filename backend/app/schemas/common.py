"""Shared schema types, enums, and pagination helpers."""

from datetime import UTC, datetime
from typing import Annotated, Literal, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

T = TypeVar("T")

LimbSide = Literal["left", "right"]
SensorSegment = Literal["thigh", "shank"]
DataSource = Literal["simulator", "recorded_dataset", "esp32"]
SessionStatus = Literal["active", "completed", "cancelled"]
ExerciseType = Literal["seated_knee_flexion_extension"]
DeviceStatus = Literal["active", "inactive", "maintenance", "retired"]
AssignmentStatus = Literal["active", "inactive", "completed"]
AnomalySeverity = Literal["low", "medium", "high", "critical"]
ReviewStatus = Literal["unreviewed", "acknowledged", "confirmed", "dismissed"]
ValidationStatus = Literal["experimental", "retrospective_eval", "validated"]


def _require_tz_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Timestamp must include timezone information (UTC recommended).")
    return dt.astimezone(UTC)


AwareUTCDatetime = Annotated[datetime, AfterValidator(_require_tz_utc)]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PaginatedResponse[T](BaseModel):
    items: list[T]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
