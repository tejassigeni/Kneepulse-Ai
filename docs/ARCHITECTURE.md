# Architecture

Modular monolith in one repository. Modules are independently organised and tested, but
deployed together (one backend process + one frontend + one PostgreSQL).

```mermaid
flowchart LR
  HW["ESP32 + 2 IMUs (Phase 9)"] -->|"sensor contract v1"| API
  SIM["Simulator (Phase 3)"] -->|"sensor contract v1"| API
  subgraph Backend["backend (FastAPI)"]
    API["api/routes"] --> SVC["services"]
    SVC --> DB[("PostgreSQL")]
    SVC --> PROC["processing pkg (Phase 4)"]
    SVC --> ML["ml pkg (Phase 5)"]
  end
  FE["frontend (React)"] -->|REST /api/v1| API
```

## Rules enforced
- Routes (`app/api/routes`) only do HTTP concerns; logic lives in `app/services`.
- Config only from environment / root `.env` (`app/core/config.py`).
- Raw sensor samples are stored immutably; processed metrics live in separate tables.
- ML training code lives in the `ml` package, never in API routes.
- Simulator and hardware share one versioned sensor-data contract, so the simulator is replaceable.
- Synthetic data is never used to claim clinical validity.

## Backend layers
| Layer | Path |
|-------|------|
| Settings & exceptions | `app/core/config.py`, `app/core/exceptions.py` |
| DB engine/session | `app/db/session.py`, ORM models `app/db/models.py` |
| Repositories | `app/repositories/*` (SQLAlchemy 2.x data access) |
| Schemas & contracts | `app/schemas/*` (Pydantic v2, sensor contract v1.0) |
| Services | `app/services/*` (business rules & transaction boundaries) |
| Routes | `app/api/routes/*`, aggregated in `app/api/router.py` |
| Migrations | `backend/alembic/` |

## Change log
- **Phase 1** — foundation: health/readiness endpoints, CORS, env config, Alembic scaffold,
  frontend status card, Docker Compose + Docker-free dev DB.
- **Phase 2** — core database & backend: 10 PostgreSQL ORM models, initial Alembic migration,
  repositories, services, sensor contract v1.0, REST endpoints for patients, physiotherapists,
  assignments, devices, sessions, transactional two-IMU batch ingestion, historical queries,
  stored metrics/anomalies/predictions retrieval, and symptom reports. See
  [database-schema.md](architecture/database-schema.md),
  [sensor-data-contract-v1.md](architecture/sensor-data-contract-v1.md), and
  [api-reference.md](api/api-reference.md).
- **Phase 3** — sensor simulator: `sensor_simulator/` two-IMU engine, 7 engineering scenarios,
  CSV/JSON/Matplotlib exporters, `BackendClient` & CLI.
- **Phase 4** — signal processing: `processing/` independent package (`kneepulse-processing`)
  with raw validation, Butterworth filtering, static calibration, adaptive complementary filter
  knee-angle estimation, repetition detection & session metrics, benchmark suite, and
  `POST /api/v1/sessions/{id}/process` persistence. See
  [signal-processing.md](architecture/signal-processing.md).
- **Phase 5** — AI/ML engine: `ml/` independent package (`kneepulse-ml`) with personalised
  baseline engine, movement anomaly detection & session comparison, grouped-CV movement
  classification, experimental next-session prediction, and backend `MLService` + endpoints. See
  [ml-engine.md](architecture/ml-engine.md).
- **Phase 6** — Patient application: React + TypeScript + Recharts patient portal (`/patient`,
  `/patient/sessions`, `/patient/profile`) consuming live `/api/v1/` endpoints for profile,
  care team, KPIs, ROM/recovery charts, session reports, symptom logging, deviation alerts, and
  clearly labelled experimental forecasts.
- **Phase 7** — Physiotherapist application & RBAC: signed Bearer token auth & role/assignment
  RBAC (`backend/app/core/security.py`), `GET /physiotherapists/{id}/patients` caseload API, and
  separate React Physiotherapist Portal (`/physio`, `/physio/patient`) with caseload overview,
  history/analytics, session comparison, anomaly review triage, experimental predictions, and
  progress reports. See [rbac-security.md](architecture/rbac-security.md).
- **Phase 8** — Integration, accuracy & ML evaluation: PostgreSQL cross-module integration and
  resilience tests (`tests/integration/`), quantitative signal-processing & ML evaluation suite,
  and reproducible end-to-end demonstration runner (`tools/demo/run_demo.py`). See
  [integration-evaluation-report.md](testing/integration-evaluation-report.md).
- **Phase 8.1** — Complete end-to-end UX & role-based authentication: Argon2id `user_accounts` +
  token revocation (`revoked_tokens`), `/patient/login` & `/physiotherapist/login` portals,
  clinician-configured `exercise_plans`, live WebSocket dual-IMU streaming (`/ws/sessions/{id}/live`)
  backed by `LiveMovementProcessor` + `MovementFeedbackEngine`, explainable 0–100
  `exercise_performance_score`, and automated `SessionSummaryResponse`. See
  [rbac-security.md](architecture/rbac-security.md) and [api-reference.md](api/api-reference.md).
- **Phase 8.2 (Personalised Performance Report)** — `My Performance` (`/patient/performance`) and
  clinician `DetailedPerformanceReportPanel`: comparable-session baseline engine (`fit_comparable`
  excluding incomplete/low-quality/outlier sessions), configurable `ScoringConfig`, deterministic
  rule-based plain-English interpretation engine (`interpretation_engine.py`), and immutable
  PostgreSQL `performance_reports` snapshot storage with clinician review workflow.
