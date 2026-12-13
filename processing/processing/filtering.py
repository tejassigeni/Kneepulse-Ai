"""Stream alignment and zero-phase Butterworth low-pass noise filtering."""

from __future__ import annotations

import numpy as np
from scipy.signal import butter, filtfilt

from processing.models import AlignedDualIMU, ProcessingConfig, RawIMUSeries


def _interp_3axis(t_src: np.ndarray, data: np.ndarray, t_dst: np.ndarray) -> np.ndarray:
    out = np.empty((t_dst.size, data.shape[1]), dtype=np.float64)
    for axis in range(data.shape[1]):
        out[:, axis] = np.interp(t_dst, t_src, data[:, axis])
    return out


def _compute_gap_mask(t_src: np.ndarray, t_dst: np.ndarray, max_dist_s: float) -> np.ndarray:
    idx = np.searchsorted(t_src, t_dst)
    idx_right = np.clip(idx, 0, t_src.size - 1)
    idx_left = np.clip(idx - 1, 0, t_src.size - 1)
    dist = np.minimum(np.abs(t_dst - t_src[idx_right]), np.abs(t_dst - t_src[idx_left]))
    return dist > max_dist_s


def align_dual_streams(
    thigh: RawIMUSeries,
    shank: RawIMUSeries,
    *,
    fs_hz: float,
    config: ProcessingConfig | None = None,
) -> AlignedDualIMU:
    """Align thigh and shank IMU streams onto a common uniform time grid."""
    cfg = config or ProcessingConfig()
    t0_ms = max(int(thigh.device_timestamp_ms[0]), int(shank.device_timestamp_ms[0]))
    t1_ms = min(int(thigh.device_timestamp_ms[-1]), int(shank.device_timestamp_ms[-1]))

    t_thigh = (thigh.device_timestamp_ms - t0_ms) / 1000.0
    t_shank = (shank.device_timestamp_ms - t0_ms) / 1000.0

    duration_s = (t1_ms - t0_ms) / 1000.0
    n_samples = max(2, round(duration_s * fs_hz) + 1)
    t_grid = np.arange(n_samples, dtype=np.float64) / fs_hz
    t_grid = t_grid[t_grid <= duration_s + 1e-6]

    max_dist_s = (cfg.gap_threshold_factor / 2.0) / fs_hz
    gap_mask = _compute_gap_mask(t_thigh, t_grid, max_dist_s) | _compute_gap_mask(
        t_shank, t_grid, max_dist_s
    )

    return AlignedDualIMU(
        limb_side=thigh.limb_side,
        fs_hz=fs_hz,
        time_s=t_grid,
        thigh_accel=_interp_3axis(t_thigh, thigh.accel, t_grid),
        thigh_gyro=_interp_3axis(t_thigh, thigh.gyro, t_grid),
        shank_accel=_interp_3axis(t_shank, shank.accel, t_grid),
        shank_gyro=_interp_3axis(t_shank, shank.gyro, t_grid),
        gap_mask=gap_mask,
    )


def lowpass_filter(
    signal: np.ndarray,
    *,
    fs_hz: float,
    cutoff_hz: float,
    order: int = 4,
) -> np.ndarray:
    """Zero-phase Butterworth low-pass filter supporting 1D or (N, C) arrays."""
    nyquist = 0.5 * fs_hz
    if nyquist <= 0 or cutoff_hz <= 0:
        return signal.copy()

    safe_cutoff = min(cutoff_hz, 0.9 * nyquist)
    min_len = 3 * (order + 1) + 1
    if signal.shape[0] <= min_len:
        return signal.copy()

    b, a = butter(order, safe_cutoff / nyquist, btype="low", analog=False)
    return filtfilt(b, a, signal, axis=0)


def filter_dual_imu(
    aligned: AlignedDualIMU,
    config: ProcessingConfig | None = None,
) -> AlignedDualIMU:
    """Apply zero-phase low-pass filtering to all accelerometer and gyroscope channels."""
    cfg = config or ProcessingConfig()
    return AlignedDualIMU(
        limb_side=aligned.limb_side,
        fs_hz=aligned.fs_hz,
        time_s=aligned.time_s,
        thigh_accel=lowpass_filter(
            aligned.thigh_accel,
            fs_hz=aligned.fs_hz,
            cutoff_hz=cfg.lowpass_cutoff_hz,
            order=cfg.lowpass_order,
        ),
        thigh_gyro=lowpass_filter(
            aligned.thigh_gyro,
            fs_hz=aligned.fs_hz,
            cutoff_hz=cfg.lowpass_cutoff_hz,
            order=cfg.lowpass_order,
        ),
        shank_accel=lowpass_filter(
            aligned.shank_accel,
            fs_hz=aligned.fs_hz,
            cutoff_hz=cfg.lowpass_cutoff_hz,
            order=cfg.lowpass_order,
        ),
        shank_gyro=lowpass_filter(
            aligned.shank_gyro,
            fs_hz=aligned.fs_hz,
            cutoff_hz=cfg.lowpass_cutoff_hz,
            order=cfg.lowpass_order,
        ),
        gap_mask=aligned.gap_mask,
    )
