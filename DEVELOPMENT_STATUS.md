# DEVELOPMENT_STATUS

_Last updated: 2026-12-12 — Phase 1 complete._

## Phase overview
| Phase | Status |
|-------|--------|
| 1 Project foundation | ✅ Complete |
| 2 Database & backend | ⏳ Next |
| 3 Sensor simulator | Pending |
| 4 Signal processing | Pending |
| 5 AI/ML engine | Pending |
| 6 Patient app | Pending |
| 7 Physiotherapist app | Pending |
| 8 Integration & testing | Pending |
| 9 Hardware integration | Pending |

## Completed features (Phase 1)
- Single repo, uv workspace (`pyproject.toml`), Python 3.12 pinned (`.python-version`).
- Backend: FastAPI app factory, layered `api/routes → services → db`, pydantic-settings config
  from root `.env`, CORS, SQLAlchemy 2 engine/session (`DbSession` dependency).
- Endpoints: `GET /api/v1/health`, `GET /api/v1/health/ready` (503 when DB is down).
- Alembic scaffold wired to app settings and `Base.metadata` (no revisions yet).
- Frontend: Vite + React 19 + TS + Tailwind v4 + Recharts installed; typed API client; live
  System status card (Frontend/API/Database) polling the backend; env read from root `.env`.
- Docker Compose: `db` (postgres:16) + `backend` (profile `full`) with `backend/Dockerfile`.
- Docker-free dev DB: `tools/devdb` (pgserver) — starts real PostgreSQL 16 and syncs `.env`.
- Docs: `README.md`, `docs/ARCHITECTURE.md`, `docs/API.md`, `.env.example`.

## Tests performed (all executed and passing)
| Test | Result |
|------|--------|
| Backend pytest (SQLite) — health, readiness, 503 on unreachable DB, CORS, config parsing | 6/6 pass |
| Backend pytest against real PostgreSQL (pgserver) | 4/4 pass (pre-config tests) |
| `ruff check` backend + tools | clean |
| Frontend vitest — status card healthy / DB 503 / API unreachable | 3/3 pass |
| `npm run build` (tsc + vite) | pass |
| `npm run lint` (oxlint) | 0 errors, 1 warning (setState in polling effect — intentional) |
| Live stack: uvicorn + vite + PostgreSQL; `/health`, `/health/ready` (dialect postgresql), CORS header for :5173, Vite injects `VITE_API_BASE_URL` | verified via HTTP |

## Current issues / limitations
- **Docker is not installed** on the dev machine → `docker-compose.yml` and `backend/Dockerfile`
  are written but **not yet executed**. PostgreSQL was verified via `tools/devdb` instead.
- uv's standalone installer failed TLS validation on this network; uv was installed via pip and
  must run with `UV_SYSTEM_CERTS=1` (uv invoked as `python -m uv`).
- Visual browser check of the dashboard not done (Chrome remote debugging unavailable); UI
  behaviour covered by component tests and HTTP checks.
- `pgserver` picks a dynamic port; `devdb.py` rewrites `DATABASE_URL` in `.env` on start.

## Next implementation task
**Phase 2:** SQLAlchemy models (patients, physiotherapists, sensor devices, sessions, raw sensor
samples, processed metrics, anomaly events, predictions), versioned sensor-data contract,
first Alembic migration, Pydantic schemas, CRUD/ingestion/history APIs with validation and
error handling, tests against SQLite and PostgreSQL.
