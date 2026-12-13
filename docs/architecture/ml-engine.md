# AI/ML Engine Architecture (`ml/`)

Model / engine version: `0.1.0`  
Package: `kneepulse-ml` (`ml/ml/`)

> **Validation & Clinical Disclaimer:** All models in `ml/` are evaluated on simulated
> two-IMU data and synthetic longitudinal cohorts. Experimental forecasts are explicitly tagged
> `validation_status = "experimental"` and carry `EXPERIMENTAL_DISCLAIMER`. Nothing in this
> package constitutes clinical validation or medical diagnosis.

## Components

1. **Feature Extraction (`features.py`)**
   - Converts `full_session` rows from `processed_session_metrics` and optional `symptom_reports`
     into `SessionFeatureVector` objects covering 13 core kinematic features (`overall_rom_deg`,
     `mean_rep_rom_deg`, `max_flexion_deg`, `min_extension_deg`, `rom_cv_pct`,
     `mean_extension_speed_dps`, `mean_flexion_speed_dps`, `mean_rep_duration_s`,
     `rep_duration_std_s`, `consistency_score`, `pause_count`, `partial_rep_count`,
     `movement_smoothness_rms_jerk`).

2. **Personalised Baseline Engine (`baseline.py`)**
   - `PersonalisedBaselineEngine(min_sessions=3, max_window_sessions=20)` learns per-patient
     mean, std, median, `1.4826 * MAD` (with feature-specific scale floors), and min/max across
     a rolling chronological window, updating incrementally as new sessions complete.

3. **Anomaly Detection & Session Comparison (`anomaly.py`)**
   - `MovementAnomalyDetector` strictly uses **only prior sessions** (`started_at <= target`) of
     the same patient (no future leakage) and waits until `baseline.is_established` (`>= 3`
     sessions) before flagging deviations:
     - `rom_drop`: significant drop in `overall_rom_deg`
     - `consistency_degradation`: drop in `consistency_score` or rise in `rom_cv_pct`
     - `speed_timing_deviation`: `|z| >= 3.0` on extension/flexion speed or rep duration
     - `pause_interruption_spike`: elevated pauses or partial repetitions
     - `multivariate_pattern_shift`: `IsolationForest` inside a `StandardScaler` pipeline when
       `>= 6` prior sessions exist
   - `compare_sessions` computes per-metric deltas between two sessions of the same patient.

4. **Movement Classification (`classification.py`)**
   - `MovementClassifier` wraps `SimpleImputer -> StandardScaler -> RandomForestClassifier` (or
     `LogisticRegression`) inside a `scikit-learn` `Pipeline` so preprocessing never leaks across
     CV folds, evaluated with `StratifiedGroupKFold` grouped by `patient_id`.
   - Evaluated on 60 simulated+processed sessions across 10 synthetic subjects (zero subject
     overlap across folds):
     - **Binary (`normal` vs `modified`)**: Accuracy `0.9833`, Macro-Precision `0.9762`,
       Macro-Recall `0.9875`, Macro-F1 `0.9815`, ROC-AUC `0.9987`.
     - **Multiclass (5 scenarios)**: Accuracy `0.9667`, Macro-Precision `0.9818`,
       Macro-Recall `0.9600`, Macro-F1 `0.9694`.

5. **Experimental Next-Session Prediction (`prediction.py`)**
   - `ExperimentalPerformancePredictor` forecasts `next_session_overall_rom_deg` (`deg`) and
     `next_session_consistency_score` (`score_0_100`) with 90% empirical residual CIs and
     self-reported symptom adjustments (`pain_score`, `stiffness_score`, `swelling_reported`).
   - Temporal offline evaluation (`evaluate_temporal`) enforces strictly causal `(t -> t+1)` pairs
     and a per-patient chronological 70/30 train/test split (`72` train / `36` test pairs across
     `12` synthetic patients):
     - `overall_rom_deg`: Ridge MAE `2.5579°` / RMSE `3.5586°` / $R^2$ `0.3975`
       (persistence baseline: MAE `3.1039°` / RMSE `4.1689°`).
     - `consistency_score`: Ridge MAE `3.4487` / RMSE `5.7470` / $R^2$ `-0.2150`
       (persistence baseline: MAE `4.5104` / RMSE `6.8330`).

## Architectural Separation
- ML training/evaluation code lives exclusively in `ml/`, never inside FastAPI API routes.
- Backend `MLService` (`backend/app/services/ml_service.py`) loads stored metrics/symptoms,
  invokes `ml` inference/baseline/anomaly modules, and persists outputs to `anomaly_events` and
  `prediction_results`.
