"""Data structures and configuration for the KneePulse AI signal-processing module."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np

GRAVITY_MPS2 = 9.80665
REQUIRED_SEGMENTS = ("thigh", "shank")


@dataclass
class ProcessingConfig:
    """Configurable parameters for signal validation, filtering, orientation, and rep detection."""

    # Validation & alignment
    min_samples_per_segment: int = 20
    max_accel_abs_mps2: float = 200.0
    max_gyro_abs_rps: float = 50.0
    gap_threshold_factor: float = 2.5

    # Filtering
    lowpass_cutoff_hz: float = 6.0
    lowpass_order: int = 4
    angle_smooth_cutoff_hz: float = 4.0

    # Calibration (quasi-static gyro bias & gravity check)
    lead_in_window_s: float = 0.8
    static_gyro_std_threshold_rps: float = 0.08
    static_accel_std_threshold_mps2: float = 0.35
    gravity_mps2: float = GRAVITY_MPS2
    reference_knee_angle_deg: float | None = None

    # Complementary orientation filter
    complementary_tau_s: float = 1.5
    dynamic_accel_sigma_g: float = 0.15

    # Repetition detection
    min_rep_rom_deg: float = 15.0
    min_rep_duration_s: float = 0.8
    active_speed_threshold_dps: float = 5.0
    pause_speed_threshold_dps: float = 3.0
    min_pause_duration_s: float = 0.5


@dataclass
class RawIMUSeries:
    """Validated, time-sorted raw readings for a single IMU segment."""

    segment: str  # "thigh" | "shank"
    limb_side: str  # "left" | "right"
    sequence_number: np.ndarray  # int64
    device_timestamp_ms: np.ndarray  # int64
    accel: np.ndarray  # (N, 3) m/s^2
    gyro: np.ndarray  # (N, 3) rad/s


@dataclass
class ValidationReport:
    """Raw input quality and synchronisation diagnostics."""

    is_valid: bool
    limb_side: str
    estimated_fs_hz: float
    thigh_sample_count: int
    shank_sample_count: int
    aligned_sample_count: int
    duration_s: float
    dropped_sample_pct: float
    gap_count: int
    max_gap_s: float
    duplicate_timestamps_removed: int
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AlignedDualIMU:
    """Thigh and shank raw signals aligned onto a shared uniform time grid."""

    limb_side: str
    fs_hz: float
    time_s: np.ndarray
    thigh_accel: np.ndarray
    thigh_gyro: np.ndarray
    shank_accel: np.ndarray
    shank_gyro: np.ndarray
    gap_mask: np.ndarray


@dataclass
class CalibrationResult:
    """Estimated static sensor biases and reference check per segment."""

    segment: str
    gyro_bias_rps: tuple[float, float, float]
    static_accel_norm_mps2: float
    static_pitch_deg: float
    static_sample_count: int
    pitch_offset_deg: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class OrientationSeries:
    """Estimated sagittal pitch and relative knee kinematics on the aligned grid."""

    time_s: np.ndarray
    thigh_pitch_deg: np.ndarray
    shank_pitch_deg: np.ndarray
    knee_flexion_deg: np.ndarray
    knee_velocity_dps: np.ndarray
    knee_jerk_dps3: np.ndarray


@dataclass
class RepetitionMetrics:
    """Computed metrics for a single detected seated knee flexion/extension repetition."""

    rep_index: int
    t_start_s: float
    t_peak_extension_s: float
    t_end_s: float
    start_flexion_deg: float
    min_extension_deg: float
    return_flexion_deg: float
    peak_flexion_deg: float
    rom_deg: float
    extension_duration_s: float
    flexion_duration_s: float
    total_duration_s: float
    mean_extension_speed_dps: float
    peak_extension_speed_dps: float
    mean_flexion_speed_dps: float
    peak_flexion_speed_dps: float
    pause_detected: bool
    is_partial_rep: bool

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class MetricRecord:
    """Serializable metric record matching the backend ProcessedSessionMetric schema."""

    metric_name: str
    metric_value: float
    unit: str
    measurement_window: str
    algorithm_version: str
    metadata: dict | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SessionProcessingResult:
    """Complete output of processing a dual-IMU rehabilitation session."""

    algorithm_version: str
    limb_side: str
    validation: ValidationReport
    thigh_calibration: CalibrationResult
    shank_calibration: CalibrationResult
    orientation: OrientationSeries
    repetitions: list[RepetitionMetrics]
    summary_metrics: dict[str, float]
    metric_records: list[MetricRecord]
    performance_score: dict | None = None
