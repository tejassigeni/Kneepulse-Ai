"""Static sensor calibration: gyroscope bias estimation and gravity/pose alignment."""

from __future__ import annotations

import numpy as np
import pandas as pd

from processing.models import CalibrationResult, ProcessingConfig


def _detect_static_mask(
    time_s: np.ndarray,
    accel: np.ndarray,
    gyro: np.ndarray,
    *,
    fs_hz: float,
    config: ProcessingConfig,
) -> np.ndarray:
    """Detect quasi-static samples using local sliding variance (invariant to constant bias)."""
    win = max(5, round(0.25 * fs_hz))
    gyro_std = (
        pd.DataFrame(gyro).rolling(win, center=True, min_periods=3).std().fillna(0.0).to_numpy()
    )
    accel_std = (
        pd.DataFrame(accel).rolling(win, center=True, min_periods=3).std().fillna(0.0).to_numpy()
    )
    gyro_quiet = np.linalg.norm(gyro_std, axis=1) < config.static_gyro_std_threshold_rps
    accel_quiet = np.linalg.norm(accel_std, axis=1) < config.static_accel_std_threshold_mps2
    static_all = gyro_quiet & accel_quiet

    lead_mask = static_all & (time_s <= config.lead_in_window_s)
    if int(np.sum(lead_mask)) >= max(5, int(0.2 * fs_hz)):
        return lead_mask
    if int(np.sum(static_all)) >= 5:
        return static_all

    score = np.linalg.norm(gyro_std, axis=1)
    thresh = float(np.quantile(score, 0.15))
    return score <= thresh


def calibrate_segment(
    segment: str,
    time_s: np.ndarray,
    accel: np.ndarray,
    gyro: np.ndarray,
    *,
    fs_hz: float,
    config: ProcessingConfig | None = None,
) -> tuple[np.ndarray, np.ndarray, CalibrationResult]:
    """Estimate and remove gyroscope bias and report static gravity/pitch diagnostics."""
    cfg = config or ProcessingConfig()
    static_mask = _detect_static_mask(time_s, accel, gyro, fs_hz=fs_hz, config=cfg)

    gyro_bias = np.mean(gyro[static_mask], axis=0)
    gyro_cal = gyro - gyro_bias

    static_accel_mean = np.mean(accel[static_mask], axis=0)
    static_norm = float(np.linalg.norm(static_accel_mean))
    # Coordinate frame: x distal, z anterior outward, pitch phi below horizontal => atan2(-ax, az)
    static_pitch_deg = float(np.degrees(np.arctan2(-static_accel_mean[0], static_accel_mean[2])))

    result = CalibrationResult(
        segment=segment,
        gyro_bias_rps=(float(gyro_bias[0]), float(gyro_bias[1]), float(gyro_bias[2])),
        static_accel_norm_mps2=round(static_norm, 4),
        static_pitch_deg=round(static_pitch_deg, 4),
        static_sample_count=int(np.sum(static_mask)),
    )
    return accel.copy(), gyro_cal, result
