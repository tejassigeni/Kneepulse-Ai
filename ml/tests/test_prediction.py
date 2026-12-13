import math

from ml.datasets import generate_synthetic_cohort
from ml.features import SymptomFeatures, extract_session_features
from ml.prediction import (
    EXPERIMENTAL_DISCLAIMER,
    ExperimentalPerformancePredictor,
    build_temporal_dataset,
)


def test_temporal_dataset_is_causal_and_prediction_evaluation_passes():
    cohort = generate_synthetic_cohort(n_patients=12, sessions_per_patient=10, seed=42)
    df = build_temporal_dataset(cohort, target_metric="overall_rom_deg")
    # 12 patients * 9 sequential pairs = 108 pairs
    assert len(df) == 108
    assert (df["session_next_started_at"] > df["session_t_started_at"]).all()

    predictor = ExperimentalPerformancePredictor()
    eval_metrics = predictor.evaluate_temporal(
        cohort, target_metric="overall_rom_deg", train_fraction=0.7
    )
    assert eval_metrics.validation_status == "experimental"
    assert eval_metrics.n_train_pairs > 0 and eval_metrics.n_test_pairs > 0
    assert math.isfinite(eval_metrics.model_mae)
    assert math.isfinite(eval_metrics.model_rmse)
    assert eval_metrics.model_rmse <= eval_metrics.persistence_rmse + 1.5


def test_patient_next_session_prediction_and_symptom_sensitivity():
    cohort = generate_synthetic_cohort(n_patients=2, sessions_per_patient=6, seed=7)
    history = cohort["syn-pat-000"]

    predictor = ExperimentalPerformancePredictor()
    preds_base = predictor.predict_next_for_patient(history)
    assert len(preds_base) == 2

    rom_pred = next(p for p in preds_base if p.predicted_metric == "next_session_overall_rom_deg")
    assert rom_pred.validation_status == "experimental"
    assert rom_pred.input_summary["experimental_disclaimer"] == EXPERIMENTAL_DISCLAIMER
    assert 0.0 <= rom_pred.confidence_interval_low <= rom_pred.predicted_value <= rom_pred.confidence_interval_high <= 150.0

    # Elevated pain + swelling on the latest session should temper expected ROM
    flare_history = list(history[:-1])
    last = history[-1]
    flare_last = extract_session_features(
        session_id=last.session_id,
        patient_id=last.patient_id,
        started_at=last.started_at,
        metric_rows=[
            {"measurement_window": "full_session", "metric_name": k, "metric_value": v}
            for k, v in last.metrics.items()
        ],
        symptom_rows=[
            {
                "pain_score": 9,
                "stiffness_score": 8,
                "swelling_reported": True,
                "submitted_at": last.started_at,
            }
        ],
    )
    flare_history.append(flare_last)
    preds_flare = predictor.predict_next_for_patient(flare_history)
    rom_flare = next(p for p in preds_flare if p.predicted_metric == "next_session_overall_rom_deg")
    assert rom_flare.predicted_value < rom_pred.predicted_value
    assert isinstance(SymptomFeatures(), SymptomFeatures)
