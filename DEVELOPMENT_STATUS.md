# DEVELOPMENT_STATUS

_Last updated: 2026-12-13 — Phase 5 complete._

## Phase overview
| Phase | Status |
|-------|--------|
| 1 Project foundation | ✅ Complete |
| 2 Database & backend | ✅ Complete |
| 3 Sensor simulator | ✅ Complete |
| 4 Signal processing | ✅ Complete |
| 5 AI/ML engine | ✅ Complete |
| 6 Patient app | ⏳ Next |
| 7 Physiotherapist app | Pending |
| 8 Integration & testing | Pending |
| 9 Hardware integration | Pending |

## Completed features (Phase 5)
- **Independent `ml/` package** (`kneepulse-ml`, `MODEL_VERSION = "0.1.0"`):
  - `features.py`: `SessionFeatureVector`, `SymptomFeatures`, and `extract_session_features` over
    13 full-session kinematic metrics + self-reported symptom context.
  - `baseline.py`: `PersonalisedBaselineEngine` learning per-patient mean, std, median,
    `1.4826 * MAD` (with scale floors), min/max, and incremental rolling updates across sessions.
  - `anomaly.py`: causal `MovementAnomalyDetector` (`rom_drop`, `consistency_degradation`,
    `speed_timing_deviation`, `pause_interruption_spike`, and `IsolationForest` multivariate check)
    plus `compare_sessions` with cross-patient rejection.
  - `classification.py`: `MovementClassifier` (binary & multiclass `Pipeline` inside
    `StratifiedGroupKFold` grouped by `patient_id`) with `joblib` persistence.
  - `prediction.py`: `ExperimentalPerformancePredictor` for causal temporal evaluation and
    next-session ROM/consistency forecasts with 90% empirical CIs, symptom adjustments, and
    mandatory `validation_status = "experimental"` + disclaimer.
  - `datasets.py`: synthetic longitudinal cohort generator for non-clinical evaluation.
- **Backend integration (`backend/`)**:
  - `MLService` (`backend/app/services/ml_service.py`), repository helpers (`analytics_repo.py`,
    `symptom_repo.py`), schemas (`schemas/analytics.py`), and endpoints under `/api/v1/`:
    `GET /patients/{id}/baseline`, `POST /sessions/{id}/anomalies/detect`,
    `PATCH /anomalies/{anomaly_id}/review`, `GET /sessions/{a}/compare/{b}`, and
    `POST /patients/{id}/predictions/generate`.
- **Documentation**: `docs/architecture/ml-engine.md`, `docs/api/api-reference.md`,
  `docs/ARCHITECTURE.md`, `README.md`, `DEVELOPMENT_STATUS.md`.

## Tests performed (all executed and passing)
| Test | Result |
|------|--------|
| Backend pytest (PostgreSQL 16 `kneepulse_test`) — Phase 1 + Phase 2 suite | 23 passed |
| Simulator + Processing + ML pytest (PostgreSQL 16 `kneepulse_test`) — 7 simulator + 17 processing + 7 ML tests (baselines, causal anomaly detection, session comparison, grouped-CV classification on 60 simulated+processed sessions, temporal prediction vs persistence, PostgreSQL E2E) | 31 passed |
| `ruff check backend sensor_simulator processing ml tools` | All checks passed (0 errors) |
| Offline ML evaluation — grouped-CV classification (60 sessions / 10 subjects) & chronological temporal split (72 train / 36 test pairs) | Binary F1 `0.9815`, AUC `0.9987`; Multiclass F1 `0.9694`; Temporal ROM MAE `2.5579°` (vs persistence `3.1039°`) |
| Live HTTP smoke test (`GET /api/v1/patients/{id}/baseline`) against running backend (:8000) & PostgreSQL | 200 OK |
| Frontend (`npm test`, `npm run build`, `npm run lint`) | 3/3 tests pass, build pass, 0 lint errors |

## Current issues / limitations
- **Experimental & synthetic evaluation only**: all classification and prediction metrics are
  derived from simulated/synthetic cohorts and do not represent clinical validation.
- **Per-patient forecasts require `>= 3` processed sessions** (`422` returned when history is insufficient).
- **Authentication & RBAC not yet implemented** (deferred to Phase 7 before handling real patient data).
- **Docker not installed on dev machine**: PostgreSQL 16 verified via `tools/devdb/devdb.py`.

## Next implementation task
**Phase 6 — Patient Application:** Build the patient-facing React dashboard (patient profile,
rehabilitation overview, session history, movement metrics, Recharts ROM & recovery trend
visualisations, symptom logging, movement deviation alerts, and session reports).
