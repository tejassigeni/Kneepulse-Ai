# Phase 8 — Integration, Accuracy & ML Evaluation Report

> **Important Scope & Clinical Disclaimer:** All metrics in this report were measured on synthetic analytical reference trajectories and simulated two-IMU movement data (`sensor_simulator` & `ml.datasets`). This software is **not a medical device** and **not clinically validated**. Real human subject validation belongs to hardware and clinical study milestones after Phase 9.

## 1. Cross-Module Integration & Persistence Verification

Cross-module automated integration tests reside under `tests/integration/` and execute exclusively against a real **PostgreSQL 16** database (`TEST_DATABASE_URL`, failing immediately if not PostgreSQL) with fresh Alembic schema upgrades (`alembic upgrade head`):

| Test Suite | Coverage & Verifications |
|------------|--------------------------|
| `tests/integration/conftest.py` | Enforces PostgreSQL `TEST_DATABASE_URL`, verifies DB connectivity, runs Alembic `upgrade head`, cleans all 10 tables in reverse FK dependency order per test, provides `pg_client`, `pg_engine`, `token_factory`, `reset_caches`. |
| `tests/integration/test_full_rehab_lifecycle.py` | 3-patient (`PAT-P8-A`, `PAT-P8-B`, `PAT-P8-C`), 2-physiotherapist (`PT-P8-01`, `PT-P8-02`) lifecycle under `AUTH_ENFORCE=true`: readiness probe, admin seeding, simulator batch streaming, unilateral + bilateral (`left` & `right`) signal processing, symptom logging, baseline establishment, ROM-drop and pause anomaly detection, physiotherapist anomaly triage (`confirmed`), session comparison, experimental forecast persistence, cross-patient/cross-caseload `403` isolation, and direct PostgreSQL row counts via independent SQLAlchemy engine. |
| `tests/integration/test_error_handling_and_resilience.py` | Verifies HTTP error contract & transactional rollback on PostgreSQL: `401` (missing/invalid bearer token), `403` (cross-patient read), `404` (unknown UUIDs), `409` (conflicting duplicate IMU sample rollback, closed session ingestion, cross-patient session compare), `413` (`MAX_REQUEST_BODY_BYTES` enforcement), and `422` (invalid IMU batch rollback, NaN sample, empty session `/process`, `< 3` sessions prediction). |
| `tests/integration/test_accuracy_and_ml_evaluation.py` | Quantitative benchmarks covering analytical sinusoidal ground truth, all 7 simulator scenarios, bilateral processing isolation, held-out anomaly detection Precision/Recall/F1 (`>= 0.85`), 5-fold grouped-by-patient CV movement classification, and chronological temporal next-session ROM forecasting. |

## 2. Signal Processing Accuracy Evaluation

Measured via `tools/demo/run_demo.py --evaluate` (50 Hz sampling rate, 4 repetitions per dataset, complementary filter + 4th-order Butterworth low-pass + hysteresis rep segmentation):

| Dataset / Scenario | Knee Angle RMSE (°) | Knee Angle MAE (°) | Overall ROM Error (°) | Reps Detected |
|--------------------|--------------------:|-------------------:|----------------------:|--------------:|
| `analytical_sinusoidal` | 0.382 | 0.331 | 0.182 | 4 / 4 |
| `sim_normal` | 0.793 | 0.614 | 0.060 | 4 / 4 |
| `sim_reduced_rom` | 0.628 | 0.392 | 0.271 | 4 / 4 |
| `sim_variable_speed` | 0.657 | 0.464 | 0.289 | 4 / 4 |
| `sim_inconsistent` | 0.761 | 0.573 | 0.456 | 4 / 4 |
| `sim_sensor_noise` | 0.903 | 0.744 | 1.224 | 4 / 4 |
| `sim_pauses` | 0.687 | 0.451 | 0.030 | 4 / 4 |
| `sim_transmission_issues` | 0.781 | 0.599 | 0.011 | 4 / 4 |

All 8 benchmark datasets achieved knee flexion RMSE `< 1.0°`, ROM error `<= 1.224°`, and `4/4` exact repetition detection.

## 3. AI/ML Engine Evaluation (Experimental / Synthetic Cohort)

Measured via `tools/demo/run_demo.py --evaluate`:

### A. Personalised Movement Anomaly Detection
- **Protocol**: 8 synthetic patients, each calibrated on 4 normal baseline sessions (25 Hz, 4 reps) and evaluated on 3 held-out sessions: 1 normal session (`negative`) + 1 `reduced_rom` + 1 `pauses` (`positive`), totaling `n = 24` holdouts.
- **Observed Results**: `TP = 16`, `TN = 8`, `FP = 0`, `FN = 0` -> **Precision = 1.000**, **Recall = 1.000**, **F1 = 1.000**.

### B. Movement Execution Classification (Leakage-Free Grouped CV)
- **Protocol**: 10 patients x 4 scenarios (`normal`, `reduced_rom`, `inconsistent`, `pauses` = 40 sessions), evaluated with 5-fold `StratifiedGroupKFold` grouped by `patient_id` with scikit-learn `Pipeline` imputation/scaling fit solely inside training folds.
- **Observed Results**:
  - **Binary (`normal` vs `modified`)**: Accuracy = **1.000**, Macro F1 = **1.000**, ROC-AUC = **1.000**.
  - **Multiclass (4 scenarios)**: Accuracy = **1.000**, Macro F1 = **1.000**.

### C. Experimental Next-Session ROM Prediction
- **Protocol**: `generate_synthetic_cohort(n_patients=15, sessions_per_patient=10, seed=42)` evaluated with chronological per-patient split (`train_fraction=0.7`, `n_train_pairs=90`, `n_test_pairs=45`, `target_metric="overall_rom_deg"`).
- **Observed Results**: Ridge regression **MAE = 2.454°** (vs **Persistence baseline MAE = 3.126°**), **RMSE = 3.472°**, flagged `validation_status="experimental"`.

## 4. End-to-End Product Demonstration Runbook

With PostgreSQL (`tools/devdb/devdb.py` or `docker compose up -d db`), backend (`uvicorn app.main:app --port 8000`), and frontend (`npm run dev`) running:

```powershell
python -m uv run python tools/demo/run_demo.py --evaluate
```

This command verifies backend PostgreSQL readiness and frontend reachability, idempotently provisions two physiotherapists (`PT-DEMO-01`, `PT-DEMO-02`), three patients (`PAT-DEMO-01`, `PAT-DEMO-02`, `PAT-DEMO-03`), one virtual dual-IMU device (`SIM-DEMO-DUAL-01`), multi-session simulated IMU ingestion (including a bilateral session and anomalous `reduced_rom`/`pauses` sessions), signal processing, symptom logs, anomaly detection/review, session comparison, and an experimental prediction, then prints the quantitative benchmark tables above.

Open in browser:
- **Patient Portal:** `http://localhost:5173/patient`
- **Physiotherapist Portal:** `http://localhost:5173/physio`
- **Backend OpenAPI Docs:** `http://127.0.0.1:8000/docs`
