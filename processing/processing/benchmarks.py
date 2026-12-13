"""Accuracy benchmarking against synthetic ground truth and external reference CSV datasets."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from processing.models import GRAVITY_MPS2, SessionProcessingResult


@dataclass
class BenchmarkMetrics:
    dataset_name: str
    knee_angle_rmse_deg: float
    knee_angle_mae_deg: float
    max_abs_error_deg: float
    rom_error_deg: float
    expected_reps: int
    detected_reps: int

    def to_dict(self) -> dict:
        return asdict(self)


def evaluate_against_ground_truth(
    result: SessionProcessingResult,
    gt_time_s: np.ndarray,
    gt_knee_deg: np.ndarray,
    *,
    expected_reps: int,
    dataset_name: str = "reference",
) -> BenchmarkMetrics:
    """Compare estimated knee flexion trajectory and ROM against a reference trajectory."""
    est_t = result.orientation.time_s
    est_deg = result.orientation.knee_flexion_deg

    if est_t.size == gt_time_s.size and np.allclose(est_t, gt_time_s, atol=1e-6):
        ref_deg = gt_knee_deg
    else:
        ref_deg = np.interp(est_t, gt_time_s, gt_knee_deg)

    err = est_deg - ref_deg
    rmse = float(np.sqrt(np.mean(err**2)))
    mae = float(np.mean(np.abs(err)))
    max_err = float(np.max(np.abs(err)))
    expected_rom = float(np.ptp(ref_deg))
    est_rom = float(result.summary_metrics["overall_rom_deg"])
    rom_err = abs(est_rom - expected_rom)

    return BenchmarkMetrics(
        dataset_name=dataset_name,
        knee_angle_rmse_deg=round(rmse, 4),
        knee_angle_mae_deg=round(mae, 4),
        max_abs_error_deg=round(max_err, 4),
        rom_error_deg=round(rom_err, 4),
        expected_reps=expected_reps,
        detected_reps=len(result.repetitions),
    )


def load_reference_csv_dataset(
    imu_csv_path: str | Path,
    reference_csv_path: str | Path,
) -> tuple[list[dict], np.ndarray, np.ndarray]:
    """Load an external dual-IMU CSV and paired optical/goniometer reference CSV.

    ``imu_csv_path`` expects columns matching sensor contract v1.0.
    ``reference_csv_path`` expects ``time_s`` and ``knee_flexion_deg`` columns.
    """
    imu_df = pd.read_csv(imu_csv_path)
    ref_df = pd.read_csv(reference_csv_path)
    samples = imu_df.to_dict(orient="records")
    return (
        samples,
        ref_df["time_s"].to_numpy(dtype=np.float64),
        ref_df["knee_flexion_deg"].to_numpy(dtype=np.float64),
    )


def generate_analytical_sinusoidal_reference(
    *,
    fs_hz: float = 50.0,
    cycles: int = 4,
    cycle_period_s: float = 4.0,
    min_angle_deg: float = 10.0,
    max_angle_deg: float = 90.0,
    lead_in_s: float = 1.0,
) -> tuple[list[dict], np.ndarray, np.ndarray]:
    """Generate an analytical sinusoidal dual-IMU reference dataset (independent of simulator)."""
    motion_dur = cycles * cycle_period_s
    total_dur = lead_in_s + motion_dur + 0.5
    n = round(total_dur * fs_hz) + 1
    k = np.arange(n, dtype=np.int64)
    t = k / fs_hz
    ts_ms = np.round(k * 1000.0 / fs_hz).astype(np.int64)

    mid = 0.5 * (max_angle_deg + min_angle_deg)
    amp = 0.5 * (max_angle_deg - min_angle_deg)
    omega_c = 2.0 * np.pi / cycle_period_s

    theta_deg = np.full(n, max_angle_deg, dtype=np.float64)
    dtheta_dps = np.zeros(n, dtype=np.float64)
    active = (t >= lead_in_s) & (t <= lead_in_s + motion_dur)
    tm = t[active] - lead_in_s
    theta_deg[active] = mid + amp * np.cos(omega_c * tm)
    dtheta_dps[active] = -amp * omega_c * np.sin(omega_c * tm)

    # Thigh fixed horizontally (phi_t = 0), shank pitch = theta
    phi_t = np.zeros(n, dtype=np.float64)
    phi_s = np.radians(theta_deg)
    dphi_t = np.zeros(n, dtype=np.float64)
    dphi_s = np.radians(dtheta_dps)

    samples: list[dict] = []
    for seg, phi, dphi in (("thigh", phi_t, dphi_t), ("shank", phi_s, dphi_s)):
        ax = -GRAVITY_MPS2 * np.sin(phi)
        az = GRAVITY_MPS2 * np.cos(phi)
        for i in range(n):
            samples.append(
                {
                    "sensor_segment": seg,
                    "limb_side": "right",
                    "sequence_number": int(k[i]),
                    "device_timestamp_ms": int(ts_ms[i]),
                    "accel_x": float(ax[i]),
                    "accel_y": 0.0,
                    "accel_z": float(az[i]),
                    "gyro_x": 0.0,
                    "gyro_y": float(dphi[i]),
                    "gyro_z": 0.0,
                }
            )
    return samples, t, theta_deg
