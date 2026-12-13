"""End-to-end two-IMU signal-processing pipeline."""

from __future__ import annotations

from collections.abc import Iterable

from processing import ALGORITHM_VERSION
from processing.calibration import calibrate_segment
from processing.filtering import align_dual_streams, filter_dual_imu
from processing.models import (
    MetricRecord,
    ProcessingConfig,
    SessionProcessingResult,
)
from processing.orientation import estimate_knee_kinematics
from processing.repetitions import analyze_repetitions_and_metrics
from processing.scoring import ExerciseTargets, compute_exercise_performance_score
from processing.validation import parse_and_validate_samples

SUMMARY_METRIC_UNITS: dict[str, str] = {
    "repetition_count": "count",
    "max_flexion_deg": "deg",
    "min_extension_deg": "deg",
    "overall_rom_deg": "deg",
    "mean_rep_rom_deg": "deg",
    "rom_std_deg": "deg",
    "rom_cv_pct": "pct",
    "mean_extension_speed_dps": "deg/s",
    "peak_extension_speed_dps": "deg/s",
    "mean_flexion_speed_dps": "deg/s",
    "peak_flexion_speed_dps": "deg/s",
    "mean_rep_duration_s": "s",
    "rep_duration_std_s": "s",
    "cadence_rpm": "reps/min",
    "pause_count": "count",
    "partial_rep_count": "count",
    "movement_smoothness_rms_jerk": "deg/s3",
    "consistency_score": "score_0_100",
    "data_quality_dropped_pct": "pct",
    "exercise_performance_score": "score_0_100",
}


def process_raw_samples(
    samples: Iterable[object],
    *,
    limb_side: str | None = None,
    config: ProcessingConfig | None = None,
    targets: ExerciseTargets | None = None,
) -> SessionProcessingResult:
    """Validate, filter, calibrate, estimate knee kinematics, and extract session metrics."""
    cfg = config or ProcessingConfig()

    series_map, validation = parse_and_validate_samples(samples, limb_side=limb_side, config=cfg)
    aligned = align_dual_streams(
        series_map["thigh"],
        series_map["shank"],
        fs_hz=validation.estimated_fs_hz,
        config=cfg,
    )
    filtered = filter_dual_imu(aligned, config=cfg)

    _, thigh_gyro_cal, thigh_cal = calibrate_segment(
        "thigh",
        filtered.time_s,
        filtered.thigh_accel,
        filtered.thigh_gyro,
        fs_hz=filtered.fs_hz,
        config=cfg,
    )
    _, shank_gyro_cal, shank_cal = calibrate_segment(
        "shank",
        filtered.time_s,
        filtered.shank_accel,
        filtered.shank_gyro,
        fs_hz=filtered.fs_hz,
        config=cfg,
    )

    orientation = estimate_knee_kinematics(
        filtered,
        thigh_gyro_cal,
        shank_gyro_cal,
        thigh_cal,
        shank_cal,
        config=cfg,
    )
    reps, summary = analyze_repetitions_and_metrics(
        orientation,
        validation,
        fs_hz=filtered.fs_hz,
        config=cfg,
    )

    records: list[MetricRecord] = []
    for name, val in summary.items():
        records.append(
            MetricRecord(
                metric_name=name,
                metric_value=val,
                unit=SUMMARY_METRIC_UNITS[name],
                measurement_window="full_session",
                algorithm_version=ALGORITHM_VERSION,
                metadata=validation.to_dict() if name == "data_quality_dropped_pct" else None,
            )
        )
    for rep in reps:
        win = f"rep_{rep.rep_index + 1}"
        records.append(
            MetricRecord(
                metric_name="rep_rom_deg",
                metric_value=rep.rom_deg,
                unit="deg",
                measurement_window=win,
                algorithm_version=ALGORITHM_VERSION,
                metadata=rep.to_dict(),
            )
        )
        records.append(
            MetricRecord(
                metric_name="rep_duration_s",
                metric_value=rep.total_duration_s,
                unit="s",
                measurement_window=win,
                algorithm_version=ALGORITHM_VERSION,
                metadata=None,
            )
        )

    perf_score = compute_exercise_performance_score(summary, reps, targets=targets)
    if perf_score.status == "computed" and perf_score.overall_score is not None:
        summary["exercise_performance_score"] = perf_score.overall_score
        records.append(
            MetricRecord(
                metric_name="exercise_performance_score",
                metric_value=perf_score.overall_score,
                unit="score_0_100",
                measurement_window="full_session",
                algorithm_version=ALGORITHM_VERSION,
                metadata=perf_score.to_dict(),
            )
        )

    return SessionProcessingResult(
        algorithm_version=ALGORITHM_VERSION,
        limb_side=validation.limb_side,
        validation=validation,
        thigh_calibration=thigh_cal,
        shank_calibration=shank_cal,
        orientation=orientation,
        repetitions=reps,
        summary_metrics=summary,
        metric_records=records,
        performance_score=perf_score.to_dict(),
    )
