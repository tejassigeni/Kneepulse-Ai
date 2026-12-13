# DEVELOPMENT_STATUS

_Last updated: 2026-12-13 — Phase 8.1 complete._

## Phase overview
| Phase | Status |
|-------|--------|
| 1 Project foundation | ✅ Complete |
| 2 Database & backend | ✅ Complete |
| 3 Sensor simulator | ✅ Complete |
| 4 Signal processing | ✅ Complete |
| 5 AI/ML engine | ✅ Complete |
| 6 Patient app | ✅ Complete |
| 7 Physiotherapist app | ✅ Complete |
| 8 Integration & testing | ✅ Complete |
| 8.1 Complete UX & Role-Based Authentication | ✅ Complete |
| 9 Hardware integration | ⏳ Next |

## Completed features (Phase 8.1)
- **Database Schema & Alembic Migration (`9c4f21e8a712`)**:
  - `user_accounts` (Argon2id `password_hash`, role exclusivity check constraint linking separate auth identities to `patients` / `physiotherapists`).
  - `revoked_tokens` (persistent JWT `jti` revocation on logout).
  - `exercise_plans` (clinician-configured target ROM, max flexion, min extension, repetitions, rep duration, weekly frequency, instructions, status) linked to `rehabilitation_sessions.exercise_plan_id`.
- **Argon2id Authentication & Role-Based Authorization (`backend/app/core/passwords.py`, `security.py`, `routes/auth.py`)**:
  - Endpoints: `POST /auth/register/patient`, `POST /auth/login`, `POST /auth/logout`, `POST /auth/forgot-password`, `GET /auth/me`, and dev-restricted `POST /auth/token`.
  - No public physiotherapist self-registration; dev-only account provisioning via `tools/demo/seed_dev_accounts.py`.
  - Enabled `AUTH_ENFORCE=true` in `.env` and `.env.example` for live runtime.
- **Processing Scoring, Feedback & Live Streaming (`processing/processing/`)**:
  - `scoring.py`: Explainable 0–100 `compute_exercise_performance_score` (ROM adherence 35%, movement consistency 25%, tempo control 20%, completion 20%; minimum 2 reps gate + non-clinical disclaimer).
  - `feedback.py`: `MovementFeedbackEngine` emitting plain-language movement phase, rep completion, target ROM, speed variation, and unstable-sensor guidance.
  - `streaming.py`: `LiveMovementProcessor` executing the signal-processing pipeline incrementally on incoming dual-IMU chunks.
- **Live WebSocket Session & Exercise Plans (`backend/app/api/routes/plans.py`, `live.py`, `analytics.py`)**:
  - Authenticated `/api/v1/ws/sessions/{id}/live` streaming real `sensor_simulator` / `recorded_dataset` IMU chunks -> `SensorIngestionService` -> `LiveMovementProcessor`, supporting pause/resume/stop, closing session cleanly, computing processing + ML anomalies/predictions, and returning `SessionSummaryResponse`.
  - Exercise Plan CRUD (`/plans`, `/patients/{id}/plans`) and `GET /sessions/{id}/summary`.
- **Complete Patient & Physiotherapist Portals (`frontend/src/`)**:
  - Dedicated `/patient/login` (sign-in, registration, forgot password, link to clinician login) and `/physiotherapist/login` (clinician sign-in, forgot password, no public signup, link to patient login) with `AuthContext` + `ProtectedRoute`.
  - `/patient/live`: Live Exercise Session page with WebSocket telemetry cards, real-time Recharts knee-angle plot, movement guidance feed, calibration/data-quality bar, and post-session `SessionSummaryView` + `PerformanceScoreCard`.
  - `/physio/patient`: Clinician-entered `ExercisePlanEditor` tab, AI vs clinician badges, and updated analytics/progress reports.

## Tests performed (latest runs, all passing)
| Check | Scope / Command | Result |
|-------|-----------------|--------|
| Backend tests | `backend/tests` on PostgreSQL 16 (`kneepulse_test`) — incl. `test_auth_accounts.py` & `test_plans_and_live_ws.py` | 26 passed |
| Root package & integration tests | `sensor_simulator/tests`, `processing/tests` (incl. `test_scoring_feedback_streaming.py`), `ml/tests`, `tests/integration` on PostgreSQL 16 (`kneepulse_test`) | 39 passed |
| Python linting | `ruff check backend sensor_simulator processing ml tools tests` | All checks passed (0 errors) |
| Frontend tests | `cd frontend; npm test` (5 Vitest files incl. `AuthAndLiveWorkflow.test.tsx`) | 13 passed |
| Frontend build | `cd frontend; npm run build` (`tsc -b && vite build`) | Passed (0 TS errors) |
| Frontend lint | `cd frontend; npm run lint` (`oxlint`) | 0 errors (2 warnings) |
| Live E2E check (`:8000` `AUTH_ENFORCE=true` + `:5173`) | Patient login -> assigned plan -> WebSocket live stream (57 telemetry frames, 4 reps, ROM `74.67°`, score `91.0/100`) -> history -> 403 cross-role check -> logout -> 401 revoked token -> physio login -> summary match | Passed |

## Current issues / limitations
- **Synthetic & simulated validation only**: All live telemetry, accuracy metrics, and performance scores are computed on simulated/synthetic IMU streams; clinical validation requires physical ESP32/IMU hardware (Phase 9).
- **Development token issuer (`POST /auth/token`)**: Retained strictly for `APP_ENV=development` automated evaluation scripts; disabled outside development.

## Next implementation task
**Phase 9 — Hardware Integration:** Integrate the ESP32 microcontroller with two physical IMUs (thigh + shin), implement firmware speaking `sensor-data-contract-v1.0`, perform physical calibration, replace simulator feeds with live hardware streaming, and validate physical knee-angle estimates.
