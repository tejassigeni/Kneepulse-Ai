import numpy as np
import pytest
from processing.filtering import align_dual_streams, lowpass_filter
from processing.models import ProcessingConfig
from processing.validation import SignalValidationError, parse_and_validate_samples


def _make_pair(n: int = 50, dt_ms: int = 20):
    rows = []
    for seg in ("thigh", "shank"):
        for k in range(n):
            rows.append(
                {
                    "sensor_segment": seg,
                    "limb_side": "right",
                    "sequence_number": k,
                    "device_timestamp_ms": k * dt_ms,
                    "accel_x": 0.0,
                    "accel_y": 0.0,
                    "accel_z": 9.80665,
                    "gyro_x": 0.0,
                    "gyro_y": 0.0,
                    "gyro_z": 0.0,
                }
            )
    return rows


def test_validation_rejects_missing_segment_nan_and_oob():
    rows = _make_pair(30)
    only_thigh = [r for r in rows if r["sensor_segment"] == "thigh"]
    with pytest.raises(SignalValidationError, match="shank"):
        parse_and_validate_samples(only_thigh)

    with_nan = _make_pair(30)
    with_nan[5]["accel_x"] = float("nan")
    with pytest.raises(SignalValidationError, match="Non-finite"):
        parse_and_validate_samples(with_nan)

    with_oob = _make_pair(30)
    with_oob[3]["gyro_y"] = 120.0
    with pytest.raises(SignalValidationError, match="exceeds"):
        parse_and_validate_samples(with_oob)


def test_validation_sorts_deduplicates_and_detects_gaps():
    rows = _make_pair(40, dt_ms=20)
    # Remove a 0.4 s gap in shank (indices 15..34 of shank) and duplicate seq 2
    thigh = [r for r in rows if r["sensor_segment"] == "thigh"]
    shank = [r for r in rows if r["sensor_segment"] == "shank" and not (15 <= r["sequence_number"] <= 34)]
    shank.append(dict(shank[2]))
    shuffled = list(reversed(thigh)) + shank

    series_map, report = parse_and_validate_samples(shuffled, config=ProcessingConfig(min_samples_per_segment=10))
    assert report.is_valid
    assert report.estimated_fs_hz == 50.0
    assert report.duplicate_timestamps_removed == 1
    assert report.gap_count >= 1
    assert report.max_gap_s >= 0.4
    assert np.all(np.diff(series_map["thigh"].device_timestamp_ms) > 0)

    aligned = align_dual_streams(series_map["thigh"], series_map["shank"], fs_hz=50.0)
    assert np.any(aligned.gap_mask)
    assert aligned.thigh_accel.shape[0] == aligned.shank_accel.shape[0]


def test_lowpass_filter_attenuates_high_frequency_noise_and_handles_short_signals():
    fs = 50.0
    t = np.arange(0, 4.0, 1.0 / fs)
    clean = np.sin(2 * np.pi * 0.5 * t)
    noisy = clean + 0.5 * np.sin(2 * np.pi * 15.0 * t)
    filtered = lowpass_filter(noisy, fs_hz=fs, cutoff_hz=6.0, order=4)

    err_before = float(np.sqrt(np.mean((noisy[20:-20] - clean[20:-20]) ** 2)))
    err_after = float(np.sqrt(np.mean((filtered[20:-20] - clean[20:-20]) ** 2)))
    assert err_after < err_before * 0.1

    short = np.ones((8, 3), dtype=np.float64)
    out_short = lowpass_filter(short, fs_hz=fs, cutoff_hz=6.0, order=4)
    assert np.array_equal(short, out_short)
