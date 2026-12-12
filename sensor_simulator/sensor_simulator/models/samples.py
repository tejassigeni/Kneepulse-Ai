"""In-memory result containers for a simulated session."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import numpy as np

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def us_to_datetime(us: int) -> datetime:
    """Exact epoch-microseconds -> aware UTC datetime (no float rounding)."""
    return EPOCH + timedelta(microseconds=int(us))


def datetime_to_us(dt: datetime) -> int:
    delta = dt.astimezone(UTC) - EPOCH
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds


@dataclass
class SensorStream:
    """Raw readings of one IMU after transmission effects (only delivered samples kept)."""

    sensor_id: str
    segment: str
    limb_side: str
    sequence_number: np.ndarray  # int64, device sample counter
    device_timestamp_ms: np.ndarray  # int64, monotonic device clock
    captured_at_us: np.ndarray  # int64 epoch microseconds (UTC), host timestamp
    accel: np.ndarray  # (n, 3) m/s^2
    gyro: np.ndarray  # (n, 3) rad/s
    n_generated: int
    sensor_info: dict = field(default_factory=dict)

    @property
    def n_delivered(self) -> int:
        return int(self.sequence_number.size)

    @property
    def n_dropped(self) -> int:
        return self.n_generated - self.n_delivered


@dataclass
class GroundTruth:
    """Noise-free simulated motion on the full (undropped) sample grid."""

    time_s: np.ndarray
    device_timestamp_ms: np.ndarray
    knee_flexion_deg: np.ndarray
    knee_velocity_dps: np.ndarray
    thigh_pitch_deg: np.ndarray
    shank_pitch_deg: np.ndarray
    phase: list[str]
    rep: np.ndarray


@dataclass
class SimulationResult:
    metadata: dict
    streams: list[SensorStream]
    ground_truth: GroundTruth

    @property
    def simulation_id(self) -> str:
        return self.metadata["simulation_id"]

    @property
    def total_samples(self) -> int:
        return sum(s.n_delivered for s in self.streams)

    def stream(self, segment: str, limb_side: str) -> SensorStream:
        for s in self.streams:
            if s.segment == segment and s.limb_side == limb_side:
                return s
        raise KeyError(f"No stream for {limb_side}-{segment}")
