"""Segment orientation estimation and relative knee flexion/extension kinematics."""

from __future__ import annotations

import numpy as np

from processing.filtering import lowpass_filter
from processing.models import (
    AlignedDualIMU,
    CalibrationResult,
    OrientationSeries,
    ProcessingConfig,
)


def estimate_segment_pitch(
    time_s: np.ndarray,
    accel: np.ndarray,
    gyro_cal: np.ndarray,
    *,
    static_pitch_deg: float,
    config: ProcessingConfig | None = None,
) -> np.ndarray:
    """Estimate sagittal pitch phi (radians below horizontal) via an adaptive complementary filter.

    Uses accelerometer tilt atan2(-ax, az) with dynamic acceleration down-weighting and
    bias-corrected gyroscope Y integration.
    """
    cfg = config or ProcessingConfig()
    n = time_s.size
    phi_acc = np.unwrap(np.arctan2(-accel[:, 0], accel[:, 2]))
    phi = np.empty(n, dtype=np.float64)
    phi[0] = float(np.radians(static_pitch_deg))

    tau = max(1e-3, cfg.complementary_tau_s)
    g = cfg.gravity_mps2
    sigma_g = max(1e-3, cfg.dynamic_accel_sigma_g)
    gyro_y = gyro_cal[:, 1]
    accel_norm = np.linalg.norm(accel, axis=1)

    for k in range(1, n):
        dt = float(time_s[k] - time_s[k - 1])
        base_w = dt / (tau + dt)
        acc_err_g = abs(float(accel_norm[k]) - g) / g
        w_acc = base_w * float(np.exp(-((acc_err_g / sigma_g) ** 2)))
        phi[k] = (1.0 - w_acc) * (phi[k - 1] + float(gyro_y[k]) * dt) + w_acc * float(phi_acc[k])

    return phi


def estimate_knee_kinematics(
    aligned_filtered: AlignedDualIMU,
    thigh_gyro_cal: np.ndarray,
    shank_gyro_cal: np.ndarray,
    thigh_cal: CalibrationResult,
    shank_cal: CalibrationResult,
    *,
    config: ProcessingConfig | None = None,
) -> OrientationSeries:
    """Compute relative thigh-shank knee flexion angle, angular velocity, and jerk."""
    cfg = config or ProcessingConfig()
    time_s = aligned_filtered.time_s
    fs_hz = aligned_filtered.fs_hz

    thigh_pitch_rad = estimate_segment_pitch(
        time_s,
        aligned_filtered.thigh_accel,
        thigh_gyro_cal,
        static_pitch_deg=thigh_cal.static_pitch_deg,
        config=cfg,
    )
    shank_pitch_rad = estimate_segment_pitch(
        time_s,
        aligned_filtered.shank_accel,
        shank_gyro_cal,
        static_pitch_deg=shank_cal.static_pitch_deg,
        config=cfg,
    )

    knee_flexion_deg = np.degrees(shank_pitch_rad - thigh_pitch_rad)

    if cfg.reference_knee_angle_deg is not None:
        init_n = min(knee_flexion_deg.size, max(5, round(0.4 * fs_hz)))
        initial_angle = float(np.mean(knee_flexion_deg[:init_n]))
        offset = float(cfg.reference_knee_angle_deg - initial_angle)
        knee_flexion_deg = knee_flexion_deg + offset
        shank_cal.pitch_offset_deg = round(offset, 4)

    knee_smooth = lowpass_filter(
        knee_flexion_deg,
        fs_hz=fs_hz,
        cutoff_hz=cfg.angle_smooth_cutoff_hz,
        order=2,
    )
    dt = 1.0 / fs_hz
    knee_velocity_dps = np.gradient(knee_smooth, dt)
    knee_accel_dps2 = np.gradient(knee_velocity_dps, dt)
    knee_jerk_dps3 = np.gradient(knee_accel_dps2, dt)

    return OrientationSeries(
        time_s=time_s,
        thigh_pitch_deg=np.degrees(thigh_pitch_rad),
        shank_pitch_deg=np.degrees(shank_pitch_rad),
        knee_flexion_deg=knee_flexion_deg,
        knee_velocity_dps=knee_velocity_dps,
        knee_jerk_dps3=knee_jerk_dps3,
    )
