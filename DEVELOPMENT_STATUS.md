# DEVELOPMENT_STATUS

_Last updated: 2026-12-13 — Phase 6 complete._

## Phase overview
| Phase | Status |
|-------|--------|
| 1 Project foundation | ✅ Complete |
| 2 Database & backend | ✅ Complete |
| 3 Sensor simulator | ✅ Complete |
| 4 Signal processing | ✅ Complete |
| 5 AI/ML engine | ✅ Complete |
| 6 Patient app | ✅ Complete |
| 7 Physiotherapist app | ⏳ Next |
| 8 Integration & testing | Pending |
| 9 Hardware integration | Pending |

## Completed features (Phase 6)
- **Typed API Client & Metrics Utilities (`frontend/src/lib/`)**:
  - `api.ts`: extended with `apiPost`/`apiPatch` and typed `patientsApi` / `sessionsApi` clients
    covering all Phase 2–5 `/api/v1/` endpoints (no hardcoded sensor or patient data).
  - `metrics.ts`: `parseSessionMetrics`, `buildRecoveryTrend`, and formatting helpers.
- **State & Data Hook (`frontend/src/hooks/usePatientDashboard.ts`)**:
  - Loads patients, sessions, processed metrics, symptom logs, personalised baseline, anomalies,
    experimental forecasts, and care team; supports live profile updates, session processing,
    deviation checks, forecast generation, and symptom submission.
- **Patient Dashboard UI (`frontend/src/components/` & `frontend/src/pages/`)**:
  - `AppLayout`: patient selector, API status pill, non-clinical/research build badge, and React
    Router navigation (`/patient`, `/patient/sessions`, `/patient/profile`).
  - `PatientOverviewPage`: `KpiGrid` (latest ROM, baseline status, consistency, sessions, alerts),
    `RecoveryTrendChart` (Recharts ROM + consistency + symptoms + baseline reference line),
    `ExperimentalForecastCard` (with mandatory `EXPERIMENTAL · NOT CLINICALLY VALIDATED` badge &
    disclaimer), latest `RomVisualisationCard`, and `MovementAlertsPanel`.
  - `PatientSessionsPage` & `SessionReportPanel`: chronological session history, kinematics metrics
    grid, per-repetition ROM bar chart & table, deviation alerts, `SymptomLogCard` (`0–10` pain &
    stiffness + swelling + notes), JSON report export, and `@media print` printable report.
  - `PatientProfilePage`: editable display name (`PATCH /patients/{id}`), assigned physiotherapists,
    personalised movement baseline table, and Phase 1 `SystemStatusCard`.
- **Live Dev Stack Seeded**: 5 simulated sessions for `PAT-SIM-DEMO` (including processed metrics,
  logged symptoms, 2 detected deviations, and 2 experimental forecasts) in PostgreSQL `kneepulse`.

## Tests performed (all executed and passing)
| Test | Result |
|------|--------|
| Frontend Vitest (`metrics.test.ts`, `SystemStatusCard.test.tsx`, `PatientDashboard.test.tsx`) | 9 passed (3 test files) |
| Frontend TypeScript + Vite build (`npm run build`) | pass (0 TS errors) |
| Frontend lint (`npm run lint`) | 0 errors (1 pre-existing Phase 1 warning in `useSystemStatus.ts`) |
| Backend pytest (PostgreSQL 16 `kneepulse_test`) | 23 passed |
| Simulator + Processing + ML pytest (PostgreSQL 16 `kneepulse_test`) | 31 passed |
| Python lint (`ruff check backend sensor_simulator processing ml tools`) | All checks passed (0 errors) |
| Live stack (`http://localhost:5173/` → `200`, `http://localhost:8000/api/v1/health/ready` → `ready`) | verified |

## Current issues / limitations
- **Authentication & RBAC not yet implemented** (deferred to Phase 7 before handling real patient data).
- **Browser visual check not run via Chrome DevTools MCP**: Chrome remote debugging is disabled on the host; UI behaviour verified via React Testing Library integration tests and production Vite/TS build.
- **Docker not installed on dev machine**: PostgreSQL 16 verified via `tools/devdb/devdb.py`.

## Next implementation task
**Phase 7 — Physiotherapist Application:** Build the separate physiotherapist-facing interface
(patient overview, individual patient history, session-to-session comparisons, movement analytics,
anomaly review workflow, experimental prediction inspection, progress reports) and implement
role-based access controls (RBAC) prior to handling real patient information.
