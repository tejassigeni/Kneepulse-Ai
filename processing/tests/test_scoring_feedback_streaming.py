"""Unit and streaming tests for explainable scoring, guidance engine, and LiveMovementProcessor."""

from __future__ import annotations

from processing.feedback import MovementFeedbackEngine
from processing.pipeline import process_raw_samples
from processing.scoring import ExerciseTargets, ScoringConfig, compute_exercise_performance_score
from processing.streaming import LiveMovementProcessor
from sensor_simulator.exporters import stream_to_records
from sensor_simulator.generators import simulate
from sensor_simulator.scenarios import build_config


def _sim_records(scenario: str = "normal", *, repetitions: int = 4, seed: int = 77) -> list[dict]:
    res = simulate(
        build_config(
            scenario=scenario,
            repetitions=repetitions,
            sampling_rate_hz=25.0,
            seed=seed,
        )
    )
    rows: list[dict] = []
    for st in res.streams:
        rows.extend(stream_to_records(st, session_id=f"test-{scenario}"))
    rows.sort(key=lambda r: (r["device_timestamp_ms"], r["sensor_segment"]))
    return rows


def test_explainable_performance_score_computed_and_insufficient_data():
    targets = ExerciseTargets(
        target_repetitions=4,
        target_rom_deg=80.0,
        target_max_flexion_deg=90.0,
        target_min_extension_deg=10.0,
        target_rep_duration_s=3.5,
    )

    # Insufficient data (< 2 reps)
    insufficient = compute_exercise_performance_score({"overall_rom_deg": 75.0}, [object()], targets=targets)
    assert insufficient.status == "insufficient_data"
    assert insufficient.overall_score is None
    assert "not a medical recovery score" in insufficient.disclaimer.lower()

    # Normal execution against target
    proc_norm = process_raw_samples(_sim_records("normal", repetitions=4), targets=targets)
    assert proc_norm.performance_score is not None
    assert proc_norm.performance_score["status"] == "computed"
    assert proc_norm.performance_score["overall_score"] >= 80.0
    assert len(proc_norm.performance_score["components"]) == 4
    weight_sum = sum(c["weight"] for c in proc_norm.performance_score["components"])
    assert abs(weight_sum - 1.0) < 1e-6

    # Reduced ROM should score lower on rom_adherence than normal
    proc_red = process_raw_samples(_sim_records("reduced_rom", repetitions=4), targets=targets)
    assert proc_red.performance_score is not None
    norm_rom_comp = next(
        c for c in proc_norm.performance_score["components"] if c["name"] == "rom_adherence"
    )
    red_rom_comp = next(
        c for c in proc_red.performance_score["components"] if c["name"] == "rom_adherence"
    )
    assert red_rom_comp["score_0_100"] < norm_rom_comp["score_0_100"]


def test_live_movement_processor_and_feedback_engine_real_stream():
    targets = ExerciseTargets(target_repetitions=4, target_rom_deg=75.0, target_rep_duration_s=3.5)
    processor = LiveMovementProcessor(limb_side="right", targets=targets)

    records = _sim_records("normal", repetitions=4, seed=42)
    chunk_size = 20  # 10 samples per segment per chunk -> chunk 0 buffers/calibrates
    snapshots = []
    emitted_codes: set[str] = set()

    for idx in range(0, len(records), chunk_size):
        snap = processor.ingest_chunk(records[idx : idx + chunk_size])
        snapshots.append(snap)
        for ev in snap.feedback:
            emitted_codes.add(ev["code"])

    _, completed_ev = processor.finalize()
    emitted_codes.add(completed_ev["code"])

    assert snapshots[0].phase == "calibrating"
    assert snapshots[-1].repetition_count == 4
    assert snapshots[-1].measured_rom_deg > 70.0
    assert snapshots[-1].calibration["is_calibrated"] is True
    assert snapshots[-1].data_quality["status"] == "good"
    assert {"movement_detected", "extension_phase", "flexion_phase", "rep_completed", "session_completed"}.issubset(
        emitted_codes
    )


def test_feedback_engine_flags_unstable_sensor_and_speed_variation():
    engine = MovementFeedbackEngine(ExerciseTargets(target_repetitions=3, target_rep_duration_s=3.0))
    from processing.models import RepetitionMetrics, ValidationReport

    unstable_val = ValidationReport(
        is_valid=True,
        limb_side="right",
        estimated_fs_hz=50.0,
        thigh_sample_count=100,
        shank_sample_count=100,
        aligned_sample_count=100,
        duration_s=10.0,
        dropped_sample_pct=12.5,
        gap_count=3,
        max_gap_s=0.4,
        duplicate_timestamps_removed=0,
    )
    reps = [
        RepetitionMetrics(0, 1.0, 2.5, 4.0, 90.0, 10.0, 89.0, 90.0, 80.0, 1.5, 1.5, 3.0, 50.0, 70.0, 50.0, 70.0, False, False),
        RepetitionMetrics(1, 4.5, 7.5, 10.5, 89.0, 11.0, 88.0, 89.0, 78.0, 3.0, 3.0, 6.0, 25.0, 40.0, 25.0, 40.0, False, False),
    ]
    events = engine.evaluate_step(
        timestamp_s=10.5,
        phase="flexion",
        knee_angle_deg=70.0,
        knee_velocity_dps=30.0,
        measured_rom_deg=80.0,
        repetitions=reps,
        validation=unstable_val,
        pause_count=0,
    )
    codes = {ev.code for ev in events}
    assert "sensor_unstable" in codes
    assert "speed_variation" in codes


def test_scoring_missing_metrics_custom_weights_and_poor_quality_gate():
    targets = ExerciseTargets(target_repetitions=4, target_rom_deg=80.0, target_rep_duration_s=3.5)

    # Poor sensor quality (> 20% dropped) withholds numeric score
    poor = compute_exercise_performance_score(
        {"overall_rom_deg": 80.0, "consistency_score": 92.0, "repetition_count": 4},
        targets=targets,
        dropped_sample_pct=25.0,
    )
    assert poor.status == "insufficient_data"
    assert poor.overall_score is None
    assert poor.category_code == "insufficient_data"

    # Missing tempo measurement -> re-normalizes remaining available component weights without inventing data
    partial = compute_exercise_performance_score(
        {"overall_rom_deg": 80.0, "consistency_score": 90.0, "repetition_count": 4},
        targets=targets,
        scoring_config=ScoringConfig(config_version="score-cfg-custom-1"),
    )
    assert partial.status == "computed"
    assert partial.config_version == "score-cfg-custom-1"
    assert "tempo_consistency" in partial.missing_components
    assert abs(sum(partial.effective_weights.values()) - 1.0) < 1e-4
    tempo_comp = next(c for c in partial.components if c.name == "tempo_consistency")
    assert tempo_comp.available is False
    assert tempo_comp.score_0_100 is None

