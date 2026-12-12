"""Typed, validated simulation configuration (plain dataclasses, no extra dependencies)."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from datetime import datetime

GRAVITY_MPS2 = 9.80665
LIMB_SIDES = ("left", "right")
SEGMENTS = ("thigh", "shank")
SUPPORTED_EXERCISES = ("seated_knee_flexion_extension",)


class ConfigError(ValueError):
    """Raised for invalid simulator configuration."""


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise ConfigError(msg)


@dataclass
class MovementConfig:
    """Seated knee flexion/extension movement parameters.

    Knee angle convention: 0 deg = full extension (shank in line with thigh),
    90 deg = shank vertical with a horizontal thigh. Larger value = more flexion.
    A repetition goes: max flexion -> extension angle (extension phase) -> hold ->
    back to max flexion (flexion phase) -> rest.
    """

    exercise_type: str = "seated_knee_flexion_extension"
    repetitions: int = 10
    start_angle_deg: float = 90.0
    max_flexion_deg: float = 90.0
    extension_angle_deg: float = 5.0
    extension_speed_dps: float = 60.0  # mean angular speed of the extension phase
    flexion_speed_dps: float = 60.0  # mean angular speed of the flexion phase
    hold_extension_s: float = 0.5
    rest_s: float = 1.0
    lead_in_s: float = 1.0  # static period before first rep (useful for calibration)
    lead_out_s: float = 1.0
    session_duration_s: float | None = None  # pad with rest or truncate to this duration
    # Controlled variability (all default to zero = perfectly repeatable movement)
    rom_jitter_deg: float = 0.0  # std-dev of per-rep end angles
    speed_jitter_frac: float = 0.0  # per-phase speed scaled by U(1-j, 1+j)
    rest_jitter_frac: float = 0.0  # rest/hold scaled by U(1-j, 1+j)
    pause_probability: float = 0.0  # probability of a mid-extension pause per rep
    pause_duration_s: tuple[float, float] = (1.0, 3.0)
    interrupt_probability: float = 0.0  # probability a rep is abandoned part-way
    extended_rest_every: int = 0  # insert an extended rest every N reps (0 = never)
    extended_rest_s: float = 0.0

    def validate(self) -> None:
        _require(self.exercise_type in SUPPORTED_EXERCISES,
                 f"Unsupported exercise '{self.exercise_type}'.")
        _require(self.repetitions >= 1, "repetitions must be >= 1")
        _require(-10.0 <= self.extension_angle_deg < self.max_flexion_deg <= 150.0,
                 "Require -10 <= extension_angle < max_flexion <= 150 degrees")
        _require(self.max_flexion_deg - self.extension_angle_deg >= 5.0,
                 "Range of motion must be at least 5 degrees")
        _require(-10.0 <= self.start_angle_deg <= 150.0, "start_angle must be in [-10, 150]")
        _require(self.extension_speed_dps > 0 and self.flexion_speed_dps > 0,
                 "speeds must be > 0")
        for name in ("hold_extension_s", "rest_s", "lead_in_s", "lead_out_s",
                     "rom_jitter_deg", "speed_jitter_frac", "rest_jitter_frac",
                     "extended_rest_s"):
            _require(getattr(self, name) >= 0, f"{name} must be >= 0")
        _require(self.speed_jitter_frac < 1.0 and self.rest_jitter_frac < 1.0,
                 "jitter fractions must be < 1")
        _require(0 <= self.pause_probability <= 1 and 0 <= self.interrupt_probability <= 1,
                 "probabilities must be in [0, 1]")
        _require(0 < self.pause_duration_s[0] <= self.pause_duration_s[1],
                 "pause_duration_s must be (min, max) with 0 < min <= max")
        _require(self.extended_rest_every >= 0, "extended_rest_every must be >= 0")
        if self.session_duration_s is not None:
            _require(self.session_duration_s > 0, "session_duration_s must be > 0")


@dataclass
class SegmentGeometry:
    """Planar two-segment leg geometry (seated, hip treated as fixed)."""

    thigh_length_m: float = 0.42  # hip joint centre -> knee joint centre
    thigh_sensor_offset_m: float = 0.30  # hip -> thigh IMU (i.e. ~12 cm above the knee)
    shank_sensor_offset_m: float = 0.12  # knee -> shank IMU (below the knee)
    thigh_pitch_deg: float = 0.0  # thigh angle below horizontal at max flexion (seated)
    thigh_coupling: float = 0.02  # thigh pitch change per unit knee-angle change

    def validate(self) -> None:
        _require(self.thigh_length_m > 0, "thigh_length_m must be > 0")
        _require(0 < self.thigh_sensor_offset_m <= self.thigh_length_m,
                 "thigh sensor must lie on the thigh")
        _require(0 < self.shank_sensor_offset_m <= 0.6, "shank_sensor_offset_m in (0, 0.6]")
        _require(-45 <= self.thigh_pitch_deg <= 45, "thigh_pitch_deg in [-45, 45]")
        _require(0 <= self.thigh_coupling <= 0.2, "thigh_coupling in [0, 0.2]")


@dataclass
class NoiseConfig:
    """White Gaussian measurement noise and constant bias (applied per sensor)."""

    accel_noise_std: float = 0.02  # m/s^2
    gyro_noise_std: float = 0.003  # rad/s
    accel_bias: tuple[float, float, float] = (0.0, 0.0, 0.0)  # m/s^2, sensor frame
    gyro_bias: tuple[float, float, float] = (0.0, 0.0, 0.0)  # rad/s, sensor frame
    accel_bias_std: float = 0.0  # additional random per-sensor bias (m/s^2)
    gyro_bias_std: float = 0.0  # additional random per-sensor bias (rad/s)
    accel_range_mps2: float = 16 * GRAVITY_MPS2  # +/-16 g full-scale (saturation)
    gyro_range_rps: float = 34.9  # ~ +/-2000 deg/s full-scale

    def validate(self) -> None:
        for name in ("accel_noise_std", "gyro_noise_std", "accel_bias_std", "gyro_bias_std"):
            _require(getattr(self, name) >= 0, f"{name} must be >= 0")
        _require(len(self.accel_bias) == 3 and len(self.gyro_bias) == 3,
                 "biases must be 3-vectors")
        _require(self.accel_range_mps2 > 0 and self.gyro_range_rps > 0, "ranges must be > 0")


@dataclass
class TransmissionConfig:
    """Simulated wireless transmission impairments (applied after measurement)."""

    drop_rate: float = 0.0  # independent per-sample drop probability, per sensor
    gap_count: int = 0  # number of burst gaps (all sensors of the device lose data)
    gap_duration_s: float = 0.5
    timestamp_jitter_ms: float = 0.0  # std-dev of host-side captured_at jitter (packet level)

    def validate(self) -> None:
        _require(0 <= self.drop_rate < 1, "drop_rate must be in [0, 1)")
        _require(self.gap_count >= 0, "gap_count must be >= 0")
        _require(self.gap_duration_s > 0, "gap_duration_s must be > 0")
        _require(self.timestamp_jitter_ms >= 0, "timestamp_jitter_ms must be >= 0")


@dataclass
class MountingConfig:
    """Sensor board orientation relative to the nominal segment frame (degrees, ZYX)."""

    roll_deg: float = 0.0
    pitch_deg: float = 0.0
    yaw_deg: float = 0.0


@dataclass
class SimulationConfig:
    scenario: str = "normal"
    sampling_rate_hz: float = 50.0
    seed: int | None = None
    start_time: datetime | None = None  # UTC; defaults to "now" at run time
    limbs: tuple[str, ...] = ("right",)
    affected_limb: str = "right"
    gravity_mps2: float = GRAVITY_MPS2
    movement: MovementConfig = field(default_factory=MovementConfig)
    geometry: SegmentGeometry = field(default_factory=SegmentGeometry)
    noise: NoiseConfig = field(default_factory=NoiseConfig)
    transmission: TransmissionConfig = field(default_factory=TransmissionConfig)
    mounting: dict[str, MountingConfig] = field(
        default_factory=lambda: {s: MountingConfig() for s in SEGMENTS}
    )

    def validate(self) -> SimulationConfig:
        _require(1.0 <= self.sampling_rate_hz <= 1000.0, "sampling_rate_hz must be in [1, 1000]")
        _require(len(self.limbs) >= 1 and all(lb in LIMB_SIDES for lb in self.limbs),
                 "limbs must be a non-empty subset of ('left', 'right')")
        _require(len(set(self.limbs)) == len(self.limbs), "limbs must be unique")
        _require(self.affected_limb in LIMB_SIDES, "affected_limb must be 'left' or 'right'")
        _require(self.seed is None or self.seed >= 0, "seed must be a non-negative integer")
        if self.start_time is not None:
            _require(self.start_time.tzinfo is not None, "start_time must be timezone-aware")
        _require(set(self.mounting) == set(SEGMENTS), "mounting must define thigh and shank")
        self.movement.validate()
        self.geometry.validate()
        self.noise.validate()
        self.transmission.validate()
        return self

    def to_dict(self) -> dict:
        d = dataclasses.asdict(self)
        d["start_time"] = self.start_time.isoformat() if self.start_time else None
        d["limbs"] = list(self.limbs)
        return d
