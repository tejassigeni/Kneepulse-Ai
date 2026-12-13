from datetime import UTC, datetime, timedelta

from ml.classification import MovementClassifier
from ml.features import extract_session_features
from processing.pipeline import process_raw_samples
from sensor_simulator.exporters import stream_to_records
from sensor_simulator.generators import simulate
from sensor_simulator.scenarios import build_config


def _build_simulated_classification_dataset() -> list:
    scenarios = ("normal", "reduced_rom", "variable_speed", "inconsistent", "pauses")
    vectors = []
    t0 = datetime(2026, 12, 1, 8, 0, 0, tzinfo=UTC)

    for p_idx in range(10):
        pid = f"sim-subj-{p_idx:02d}"
        for s_idx, scenario in enumerate(scenarios):
            seed = 1000 + p_idx * 17 + s_idx
            # Generate 2 normal sessions per patient to balance binary class distribution
            runs = [scenario] if scenario != "normal" else ["normal", "normal"]
            for r_idx, sc in enumerate(runs):
                sim_res = simulate(
                    build_config(sc, repetitions=3, sampling_rate_hz=25.0, seed=seed + r_idx * 97)
                )
                raw = []
                for stream in sim_res.streams:
                    raw.extend(stream_to_records(stream, session_id=sim_res.simulation_id))
                proc = process_raw_samples(raw)
                vec = extract_session_features(
                    session_id=f"{pid}-{sc}-{r_idx}",
                    patient_id=pid,
                    started_at=t0 + timedelta(hours=s_idx + r_idx * 6),
                    metric_rows=proc.metric_records,
                    label=sc,
                )
                vectors.append(vec)
    return vectors


def test_grouped_cv_classification_and_persistence(tmp_path):
    dataset = _build_simulated_classification_dataset()

    # Binary: normal vs modified
    bin_clf = MovementClassifier(task="binary", model_type="random_forest", random_state=42)
    bin_eval = bin_clf.evaluate_grouped_cv(dataset, n_splits=5)
    assert bin_eval.n_patients == 10
    assert bin_eval.f1_macro >= 0.85
    assert bin_eval.roc_auc is not None and bin_eval.roc_auc >= 0.90

    # Multiclass across 5 scenarios
    multi_clf = MovementClassifier(task="multiclass", model_type="random_forest", random_state=42)
    multi_eval = multi_clf.evaluate_grouped_cv(dataset, n_splits=5)
    assert multi_eval.f1_macro >= 0.75
    assert len(multi_eval.labels) == 5

    # Model persistence round-trip
    model_path = tmp_path / "movement_clf.joblib"
    bin_clf.save(model_path)
    loaded = MovementClassifier.load(model_path)
    sample = dataset[0]
    assert loaded.predict(sample) == bin_clf.predict(sample)
    assert loaded.predict_proba(sample) == bin_clf.predict_proba(sample)
