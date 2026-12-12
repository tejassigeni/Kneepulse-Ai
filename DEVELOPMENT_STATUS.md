# DEVELOPMENT_STATUS

_Last updated: 2026-12-12 — Phase 2 complete._

## Phase overview
| Phase | Status |
|-------|--------|
| 1 Project foundation | ✅ Complete |
| 2 Database & backend | ✅ Complete |
| 3 Sensor simulator | ⏳ Next |
| 4 Signal processing | Pending |
| 5 AI/ML engine | Pending |
| 6 Patient app | Pending |
| 7 Physiotherapist app | Pending |
| 8 Integration & testing | Pending |
| 9 Hardware integration | Pending |

## Completed features (Phase 2)
- **PostgreSQL ORM & Alembic Migration (`86b3ac29f658_initial_core_schema.py`)**:
  - 10 models in `backend/app/db/models.py`: `Patient`, `Physiotherapist`,
    `PatientPhysiotherapistAssignment`, `SensorDevice`, `RehabilitationSession`,
    `RawSensorSample`, `ProcessedSessionMetric`, `AnomalyEvent`, `PredictionResult`,
    `SymptomReport`.
  - UUIDv4 primary keys, timezone-aware UTC timestamps, PostgreSQL `JSONB` metadata columns,
    indexes, unique constraints, check constraints, `RESTRICT`/`CASCADE`/`SET NULL` FK rules,
    and composite FKs preventing cross-patient anomaly/prediction links.
- **Layered Backend Architecture (`backend/app/`)**:
  - `schemas/`: Pydantic v2 request/response schemas and sensor-data contract `1.0`.
  - `repositories/`: SQLAlchemy 2.x data-access repositories.
  - `services/`: business rules, validation, cross-entity checks, and transactional batch
    ingestion with idempotency `(session_id, sensor_segment, limb_side, sequence_number)` and
    conflict rejection (`409 Conflict` without overwriting existing raw samples).
  - `api/routes/`: versioned `/api/v1/` endpoints for patients, physiotherapists,
    assignments, devices, rehabilitation sessions, two-IMU batch sample ingestion, paginated
    sample history, stored metrics/anomalies/predictions retrieval, and symptom reports.
  - `core/exceptions.py` & `main.py`: domain exception mapping and 2 MiB request-size guard.
- **Documentation**:
  - `README.md`, `docs/ARCHITECTURE.md`, `docs/architecture/database-schema.md`,
    `docs/architecture/sensor-data-contract-v1.md`, `docs/api/api-reference.md`, `.env.example`.

## Tests performed (all executed and passing)
| Test | Result |
|------|--------|
| Backend pytest (SQLite) — Phase 1 + Phase 2 CRUD, batch ingestion, idempotency, closed-session rejection, pagination, FK integrity, SQLite migration | 22 passed, 1 skipped (PG migration) |
| Backend pytest (PostgreSQL 16 via `TEST_DATABASE_URL`) — all 23 tests including fresh PostgreSQL DB Alembic `upgrade head` / `downgrade base` & `JSONB` check | 23 passed |
| `ruff check .` (backend) | clean (0 errors) |
| Frontend (`npm test`, `npm run build`, `npm run lint`) | 3/3 tests pass, build pass, 0 lint errors |
| Live running stack (`uvicorn :8000` + `vite :5173` + PostgreSQL) | `/api/v1/health/ready` ready (postgresql), `/api/v1/patients` 200 OK |

## Current issues / limitations
- **Authentication & RBAC not yet implemented**: deferred to a later milestone prior to handling
  real patient data (clearly documented in `README.md` and `docs/api/api-reference.md`).
- **Docker not installed on dev machine**: `docker-compose.yml` and `backend/Dockerfile` remain
  unverified locally; PostgreSQL 16 verification ran via `tools/devdb/devdb.py`.
- **Browser visual check not done**: Chrome remote debugging is not enabled; frontend
  behaviour is covered by Vitest unit tests and Vite build/HTTP checks.

## Next implementation task
**Phase 3 — Sensor Simulator:** Build an independent Python two-IMU simulator generating
realistic seated knee flexion/extension accelerometer & gyroscope streams (thigh + shank,
normal and modified movement patterns, varying speed/ROM/consistency) and streaming to
`POST /api/v1/sessions/{id}/samples/batch` via sensor-data contract `v1.0`.
