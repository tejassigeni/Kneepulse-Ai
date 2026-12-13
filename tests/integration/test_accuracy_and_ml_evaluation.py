"""Quantitative accuracy & ML evaluation suite (synthetic/simulated benchmarks only)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from ml.anomaly import MovementAnomalyDetector
from ml.classification import MovementClassifier
from ml.datasets import generate_synthetic_cohort
from ml.features import SessionFeatureVector, extract_session_features
from ml.prediction import ExperimentalPerformancePredictor
from processing.benchmarks import (
    evaluate_against_ground_truth,
    generate_analytical_sinusoidal_reference,
)
from processing.pipeline import process_raw_samples
from sensor_simulator.exporters import stream_to_records
from sensor_simulator.generators import simulate
from sensor_simulator.scenarios import SCENARIOS, build_config


def _records_for_limb(sim_result, *, session_id: str, limb: str) -> list[dict]:
    recs: list[dict] = []
    for stream in sim_result.streams:
        if stream.limb_side == limb:
            recs.extend(stream_to_records(stream, session_id=session_id))
    return recs


def _simulate_to_feature_vector(
    *,
    patient_id: str,
    session_id: str,
    scenario: str,
    started_at: datetime,
    seed: int,
    repetitions: int = 4,
) -> SessionFeatureVector:
    sim_res = simulate(
        build_config(
            scenario=scenario,
            repetitions=repetitions,
            sampling_rate_hz=25.0,
            seed=seed,
            start_time=started_at,
        )
    )
    raw = _records_for_limb(sim_res, session_id=session_id, limb=sim_res.metadata["affected_limb"])
    proc = process_raw_samples(raw)
    metric_rows = [
        {
            "metric_name": rec.metric_name,
            "metric_value": rec.metric_value,
            "measurement_window": rec.measurement_window,
            "unit": rec.unit,
        }
        for rec in proc.metric_records
    ]
    label = "normal" if scenario == "normal" else scenario
    return extract_session_features(
        session_id=session_id,
        patient_id=patient_id,
        started_at=started_at,
        metric_rows=metric_rows,
        label=label,
    )


def test_signal_processing_accuracy_across_benchmarks():
    """Verify signal processing RMSE, ROM accuracy, and repetition detection across datasets."""
    # 1. Analytical sinusoidal dual-IMU benchmark (independent of simulator)
    samples, gt_t, gt_deg = generate_analytical_sinusoidal_reference(
        fs_hz=50.0, cycles=4, min_angle_deg=10.0, max_angle_deg=90.0
    )
    proc_ref = process_raw_samples(samples)
    bench_ref = evaluate_against_ground_truth(
        proc_ref, gt_t, gt_deg, expected_reps=4, dataset_name="analytical_sinusoidal"
    )
    assert bench_ref.knee_angle_rmse_deg < 3.0
    assert bench_ref.rom_error_deg < 4.0
    assert bench_ref.detected_reps == 4

    # 2. All 7 simulator scenarios
    for scenario in SCENARIOS:
        sim_res = simulate(
            build_config(scenario=scenario, repetitions=4, sampling_rate_hz=50.0, seed=77)
        )
        raw = _records_for_limb(
            sim_res, session_id=f"bench-{scenario}", limb=sim_res.metadata["affected_limb"]
        )
        proc = process_raw_samples(raw)
        bench = evaluate_against_ground_truth(
            proc,
            sim_res.ground_truth.time_s,
            sim_res.ground_truth.knee_flexion_deg,
            expected_reps=4,
            dataset_name=f"sim_{scenario}",
        )
        assert bench.knee_angle_rmse_deg < 6.0, f"{scenario} RMSE too high: {bench.knee_angle_rmse_deg}"
        assert bench.rom_error_deg < 8.0, f"{scenario} ROM error too high: {bench.rom_error_deg}"
        if scenario != "transmission_issues":
            assert abs(bench.detected_reps - bench.expected_reps) <= 1

    # 3. Bilateral separation check
    bilateral = simulate(
        build_config(
            scenario="normal",
            repetitions=3,
            sampling_rate_hz=50.0,
            limbs=("left", "right"),
            affected_limb="left",
            seed=88,
        )
    )
    all_records: list[dict] = []
    for st in bilateral.streams:
        all_records.extend(stream_to_records(st, session_id="bilateral-bench"))
    for limb in ("left", "right"):
        proc_limb = process_raw_samples(all_records, limb_side=limb)
        assert proc_limb.limb_side == limb
        assert len(proc_limb.repetitions) == 3


def test_anomaly_detection_precision_recall_and_f1():
    """Verify anomaly detector achieves >= 0.85 Precision, Recall, and F1 on held-out sessions."""
    t0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    detector = MovementAnomalyDetector()

    tp = fp = fn = tn = 0
    for p_idx in range(8):
        pid = f"eval-pat-{p_idx}"
        baseline_history = [
            _simulate_to_feature_vector(
                patient_id=pid,
                session_id=f"{pid}-base-{s_idx}",
                scenario="normal",
                started_at=t0 + timedelta(days=s_idx * 2),
                seed=1000 + p_idx * 10 + s_idx,
            )
            for s_idx in range(4)
        ]

        # Normal holdout (expect 0 anomalies)
        normal_holdout = _simulate_to_feature_vector(
            patient_id=pid,
            session_id=f"{pid}-hold-norm",
            scenario="normal",
            started_at=t0 + timedelta(days=8),
            seed=2000 + p_idx,
        )
        _, det_norm = detector.detect(normal_holdout, baseline_history)
        if det_norm:
            fp += 1
        else:
            tn += 1

        # Two clearly anomalous holdouts per patient (reduced_rom + pauses)
        for a_idx, anom_scenario in enumerate(("reduced_rom", "pauses")):
            anom_holdout = _simulate_to_feature_vector(
                patient_id=pid,
                session_id=f"{pid}-hold-{anom_scenario}",
                scenario=anom_scenario,
                started_at=t0 + timedelta(days=10 + a_idx * 2),
                seed=3000 + p_idx * 10 + a_idx,
            )
            _, det_anom = detector.detect(anom_holdout, baseline_history)
            if det_anom:
                tp += 1
            else:
                fn += 1

    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = (2 * precision * recall) / max(precision + recall, 1e-9)

    assert tp + tn + fp + fn == 24
    assert precision >= 0.85, f"Precision below threshold: {precision:.3f} (TP={tp}, FP={fp})"
    assert recall >= 0.85, f"Recall below threshold: {recall:.3f} (TP={tp}, FN={fn})"
    assert f1 >= 0.85, f"F1 below threshold: {f1:.3f}"


def test_grouped_classification_and_temporal_prediction_evaluation():
    """Verify leakage-free grouped CV classification and chronological temporal prediction."""
    t0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    scenarios = ("normal", "reduced_rom", "inconsistent", "pauses")
    sessions: list[SessionFeatureVector] = []
    for p_idx in range(10):
        pid = f"clf-pat-{p_idx}"
        for sc_idx, sc in enumerate(scenarios):
            sessions.append(
                _simulate_to_feature_vector(
                    patient_id=pid,
                    session_id=f"{pid}-{sc}",
                    scenario=sc,
                    started_at=t0 + timedelta(days=sc_idx * 2),
                    seed=4000 + p_idx * 20 + sc_idx,
                )
            )

    bin_eval = MovementClassifier(task="binary", model_type="random_forest", random_state=42).evaluate_grouped_cv(
        sessions, n_splits=5
    )
    assert bin_eval.accuracy >= 0.85
    assert bin_eval.f1_macro >= 0.80
    assert bin_eval.validation_status == "experimental_synthetic_only"

    multi_eval = MovementClassifier(
        task="multiclass", model_type="random_forest", random_state=42
    ).evaluate_grouped_cv(sessions, n_splits=5)
    assert multi_eval.accuracy >= 0.75
    assert len(multi_eval.labels) == 4

    cohort = generate_synthetic_cohort(n_patients=15, sessions_per_patient=10, seed=42)
    temporal = ExperimentalPerformancePredictor().evaluate_temporal(
        cohort, target_metric="overall_rom_deg", train_fraction=0.7
    )
    assert temporal.n_train_pairs > 0 and temporal.n_test_pairs > 0
    assert temporal.model_mae <= temporal.persistence_mae + 1.0
    assert temporal.validation_status == "experimental"
