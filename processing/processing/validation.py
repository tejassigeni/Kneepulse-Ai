"""Raw dual-IMU sensor data validation and diagnostic checks."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import numpy as np

from processing.models import REQUIRED_SEGMENTS, ProcessingConfig, RawIMUSeries, ValidationReport

REQUIRED_FIELDS = (
    "sensor_segment",
    "limb_side",
    "sequence_number",
    "device_timestamp_ms",
    "accel_x",
    "accel_y",
    "accel_z",
    "gyro_x",
    "gyro_y",
    "gyro_z",
)


class SignalValidationError(ValueError):
    """Raised when raw sensor samples cannot be validated or processed."""


def _extract(sample: object, key: str) -> object:
    if isinstance(sample, Mapping):
        if key not in sample:
            raise SignalValidationError(f"Missing required field '{key}' in raw sample.")
        return sample[key]
    if not hasattr(sample, key):
        raise SignalValidationError(f"Missing required attribute '{key}' on raw sample.")
    return getattr(sample, key)


def parse_and_validate_samples(
    samples: Iterable[object],
    *,
    limb_side: str | None = None,
    config: ProcessingConfig | None = None,
) -> tuple[dict[str, RawIMUSeries], ValidationReport]:
    """Validate raw contract-v1.0 samples and split them into thigh/shank RawIMUSeries."""
    cfg = config or ProcessingConfig()
    rows = list(samples)
    if not rows:
        raise SignalValidationError("No raw sensor samples provided for processing.")

    sides = {str(_extract(r, "limb_side")) for r in rows}
    if limb_side is None:
        if len(sides) != 1:
            raise SignalValidationError(
                f"Multiple limb sides {sorted(sides)} present; specify limb_side explicitly."
            )
        target_limb = next(iter(sides))
    else:
        target_limb = limb_side

    grouped: dict[str, list[object]] = {"thigh": [], "shank": []}
    for r in rows:
        if str(_extract(r, "limb_side")) != target_limb:
            continue
        seg = str(_extract(r, "sensor_segment"))
        if seg not in grouped:
            raise SignalValidationError(f"Unsupported sensor_segment '{seg}'.")
        grouped[seg].append(r)

    errors: list[str] = []
    warnings: list[str] = []
    for seg in REQUIRED_SEGMENTS:
        if len(grouped[seg]) < cfg.min_samples_per_segment:
            errors.append(
                f"Segment '{seg}' has {len(grouped[seg])} samples "
                f"(minimum {cfg.min_samples_per_segment} required)."
            )
    if errors:
        raise SignalValidationError("; ".join(errors))

    series_map: dict[str, RawIMUSeries] = {}
    dup_removed = 0

    for seg in REQUIRED_SEGMENTS:
        seg_rows = grouped[seg]
        seq = np.array([int(_extract(r, "sequence_number")) for r in seg_rows], dtype=np.int64)
        ts_ms = np.array(
            [int(_extract(r, "device_timestamp_ms")) for r in seg_rows], dtype=np.int64
        )
        accel = np.array(
            [
                [
                    float(_extract(r, "accel_x")),
                    float(_extract(r, "accel_y")),
                    float(_extract(r, "accel_z")),
                ]
                for r in seg_rows
            ],
            dtype=np.float64,
        )
        gyro = np.array(
            [
                [
                    float(_extract(r, "gyro_x")),
                    float(_extract(r, "gyro_y")),
                    float(_extract(r, "gyro_z")),
                ]
                for r in seg_rows
            ],
            dtype=np.float64,
        )

        if not (np.all(np.isfinite(accel)) and np.all(np.isfinite(gyro))):
            raise SignalValidationError(f"Non-finite accel/gyro values found in '{seg}' stream.")
        if np.max(np.abs(accel)) > cfg.max_accel_abs_mps2:
            raise SignalValidationError(
                f"Accelerometer magnitude in '{seg}' exceeds +/-{cfg.max_accel_abs_mps2} m/s^2."
            )
        if np.max(np.abs(gyro)) > cfg.max_gyro_abs_rps:
            raise SignalValidationError(
                f"Gyroscope magnitude in '{seg}' exceeds +/-{cfg.max_gyro_abs_rps} rad/s."
            )
        if np.any(seq < 0) or np.any(ts_ms < 0):
            raise SignalValidationError(f"Negative sequence_number or timestamp in '{seg}' stream.")

        order = np.lexsort((seq, ts_ms))
        if not np.array_equal(order, np.arange(len(order))):
            warnings.append(f"Out-of-order samples sorted in '{seg}' stream.")
        seq, ts_ms, accel, gyro = seq[order], ts_ms[order], accel[order], gyro[order]

        _, unique_idx = np.unique(ts_ms, return_index=True)
        if len(unique_idx) < len(ts_ms):
            dup_removed += len(ts_ms) - len(unique_idx)
            warnings.append(
                f"Removed {len(ts_ms) - len(unique_idx)} duplicate timestamps in '{seg}' stream."
            )
            seq = seq[unique_idx]
            ts_ms = ts_ms[unique_idx]
            accel = accel[unique_idx]
            gyro = gyro[unique_idx]

        series_map[seg] = RawIMUSeries(
            segment=seg,
            limb_side=target_limb,
            sequence_number=seq,
            device_timestamp_ms=ts_ms,
            accel=accel,
            gyro=gyro,
        )

    dts = np.concatenate(
        [
            np.diff(series_map["thigh"].device_timestamp_ms),
            np.diff(series_map["shank"].device_timestamp_ms),
        ]
    )
    pos_dts = dts[dts > 0]
    if pos_dts.size == 0:
        raise SignalValidationError("Timestamps do not advance in raw sensor streams.")
    median_dt_ms = float(np.median(pos_dts))
    fs_hz = round(1000.0 / median_dt_ms, 3)

    t_start_ms = max(
        int(series_map["thigh"].device_timestamp_ms[0]),
        int(series_map["shank"].device_timestamp_ms[0]),
    )
    t_end_ms = min(
        int(series_map["thigh"].device_timestamp_ms[-1]),
        int(series_map["shank"].device_timestamp_ms[-1]),
    )
    if t_end_ms <= t_start_ms:
        raise SignalValidationError("Thigh and shank sensor streams do not overlap in time.")

    duration_s = (t_end_ms - t_start_ms) / 1000.0
    expected_per_sensor = max(1, round(duration_s * fs_hz) + 1)

    gap_thresh_ms = cfg.gap_threshold_factor * median_dt_ms
    gap_count = 0
    max_gap_ms = 0.0
    total_actual = 0
    for seg in REQUIRED_SEGMENTS:
        ts = series_map[seg].device_timestamp_ms
        in_win = ts[(ts >= t_start_ms) & (ts <= t_end_ms)]
        total_actual += int(in_win.size)
        seg_dts = np.diff(in_win)
        gaps = seg_dts[seg_dts > gap_thresh_ms]
        gap_count += int(gaps.size)
        if gaps.size > 0:
            max_gap_ms = max(max_gap_ms, float(np.max(gaps)))

    dropped_pct = max(0.0, (1.0 - total_actual / (2.0 * expected_per_sensor)) * 100.0)
    if dropped_pct > 1.0:
        warnings.append(f"Detected approximately {dropped_pct:.2f}% missing/dropped samples.")
    if max_gap_ms > 250.0:
        warnings.append(f"Detected transmission gap of {max_gap_ms / 1000.0:.2f} s.")

    report = ValidationReport(
        is_valid=True,
        limb_side=target_limb,
        estimated_fs_hz=fs_hz,
        thigh_sample_count=int(series_map["thigh"].sequence_number.size),
        shank_sample_count=int(series_map["shank"].sequence_number.size),
        aligned_sample_count=expected_per_sensor,
        duration_s=duration_s,
        dropped_sample_pct=round(dropped_pct, 3),
        gap_count=gap_count,
        max_gap_s=round(max_gap_ms / 1000.0, 4),
        duplicate_timestamps_removed=dup_removed,
        warnings=warnings,
        errors=[],
    )
    return series_map, report
