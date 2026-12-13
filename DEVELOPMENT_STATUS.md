# DEVELOPMENT_STATUS

_Last updated: 2026-12-13 — Phase 7 complete._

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
| 8 Integration & testing | ⏳ Next |
| 9 Hardware integration | Pending |

## Completed features (Phase 7)
- **Role-Based Access Control (RBAC) & Auth (`backend/app/core/security.py`, `routes/auth.py`)**:
  - Signed HMAC-SHA256 Bearer tokens (`POST /api/v1/auth/token`, `GET /api/v1/auth/me`) with
    roles `patient`, `physiotherapist`, and `admin`, configurable via `AUTH_ENFORCE`,
    `AUTH_SECRET_KEY`, and `AUTH_TOKEN_TTL_MINUTES`.
  - Role & assignment enforcement across all routes: patients scoped strictly to own records,
    physiotherapists scoped strictly to actively assigned patients (`GET /physiotherapists/{id}/patients`)
    and permitted to review anomalies (`PATCH /anomalies/{id}/review`), `401` on missing/invalid/expired
    tokens when `AUTH_ENFORCE=true`, `403` on cross-patient or insufficient-role access.
- **Separate Physiotherapist Portal (`frontend/src/`)**:
  - `usePhysioDashboard` hook: issues scoped `physiotherapist` Bearer token, fetches assigned
    caseload, patient histories, baselines, anomalies, and predictions.
  - `PhysioLayout` & `PhysioCaseloadPage` (`/physio`): caseload KPIs and multi-patient overview
    table (`PAT-SIM-DEMO` & `PAT-SIM-002` seeded in live dev PostgreSQL).
  - `PhysioPatientWorkspacePage` (`/physio/patient`):
    - **History & Analytics**: recovery trend chart, latest ROM chart, and full movement analytics table.
    - **Session Comparison** (`SessionComparisonCard`): side-by-side metric comparison chart & delta table.
    - **Anomaly Reports** (`AnomalyReviewPanel`): severity/status filtering and clinician review triage.
    - **Experimental Predictions**: forecast generation + stored history table with explicit disclaimer.
    - **Progress Report** (`ProgressReportPanel`): printable & JSON-exportable rehabilitation report.
- **Documentation**: `docs/architecture/rbac-security.md`, `docs/api/api-reference.md`,
  `docs/ARCHITECTURE.md`, `README.md`, `DEVELOPMENT_STATUS.md`.

## Tests performed (all executed and passing)
| Test | Result |
|------|--------|
| Backend pytest (PostgreSQL 16 `kneepulse_test`) — incl. `test_rbac.py` (`401`/`403`/`200` across `patient`, `physiotherapist`, `admin`) | 24 passed |
| Simulator + Processing + ML pytest (PostgreSQL 16 `kneepulse_test`) | 31 passed |
| Python lint (`ruff check backend sensor_simulator processing ml tools`) | All checks passed (0 errors) |
| Frontend Vitest (`metrics.test.ts`, `SystemStatusCard.test.tsx`, `PatientDashboard.test.tsx`, `PhysioPortal.test.tsx`) | 10 passed (4 test files) |
| Frontend TypeScript + Vite build (`npm run build`) | pass (0 TS errors) |
| Frontend lint (`npm run lint`) | 0 errors (1 pre-existing Phase 1 warning in `useSystemStatus.ts`) |
| Live stack (`http://localhost:5173/physio`, `http://localhost:8000/api/v1/auth/token`, caseload size `2`) | verified |

## Current issues / limitations
- **Development token issuer (`POST /auth/token`)**: suitable for development and testing; must be
  replaced with an external OIDC/OAuth2 identity provider (with MFA and `AUTH_ENFORCE=true`)
  before handling real patient PII/PHI.
- **Browser visual check not run via Chrome DevTools MCP**: Chrome remote debugging disabled on host;
  UI behaviour verified via React Testing Library integration tests and production Vite/TS build.
- **Docker not installed on dev machine**: PostgreSQL 16 verified via `tools/devdb/devdb.py`.

## Next implementation task
**Phase 8 — Integration & Testing:** Run full end-to-end multi-patient & multi-session integration
tests connecting simulator, backend, processing, ML, RBAC, and frontend; evaluate accuracy, ML
performance, and error handling; prepare an automated end-to-end product demonstration.
