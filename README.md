# KneePulse AI

Intelligent knee rehabilitation monitoring: two-IMU (thigh + shin) wearable → ESP32 → backend
→ signal processing → personalised ML → patient & physiotherapist dashboards.

> **Status:** software-first development using simulated data. Not a medical device and not
> clinically validated. See [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md).

## Repository layout (modular monolith, single repo)

| Path | Purpose |
|------|---------|
| `backend/` | FastAPI app (`app/api` routes → `app/services` logic → `app/db` persistence), Alembic migrations |
| `frontend/` | React + TypeScript + Vite + Tailwind + Recharts |
| `tools/devdb/` | Optional Docker-free local PostgreSQL (pgserver) |
| `docs/` | Architecture & API contract docs |
| *(later)* `contracts/`, `simulator/`, `processing/`, `ml/`, `firmware/` | Added in phases 2–9 |

## Prerequisites

- Python ≥ 3.12 managed by **uv** (`pip install uv` or the official installer)
- Node.js ≥ 20 + npm
- PostgreSQL 16 via **Docker Compose** (preferred) *or* `tools/devdb` (no Docker)

> If your network intercepts TLS, set `UV_SYSTEM_CERTS=1` so uv uses the OS certificate store.

## Setup

```powershell
copy .env.example .env               # all config lives in the root .env
uv sync --all-packages               # creates .venv with backend + tools
cd frontend; npm install; cd ..
```

### Database — option A: Docker Compose (preferred)
```powershell
docker compose up -d db              # PostgreSQL on localhost:5432 (matches .env.example)
```

### Database — option B: no Docker
```powershell
uv run --package kneepulse-devdb python tools/devdb/devdb.py
```
Starts PostgreSQL from `./.devdb` and rewrites `DATABASE_URL` in `.env` (the port is chosen
dynamically). Keep the terminal open.

## Run

```powershell
# terminal 1 — backend (http://localhost:8000, docs at /api/v1/docs)
cd backend; uv run uvicorn app.main:app --reload --port 8000

# terminal 2 — frontend (http://localhost:5173)
cd frontend; npm run dev
```

The home page shows a live **System status** card (Frontend / API / Database).

## Tests

```powershell
cd backend; uv run pytest                     # uses isolated SQLite by default
$env:TEST_DATABASE_URL="postgresql+psycopg://..."; uv run pytest   # against real PostgreSQL
cd frontend; npm test; npm run build; npm run lint
```

## API (Phase 1)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/health` | Liveness: service, version, environment |
| GET | `/api/v1/health/ready` | Readiness: DB connectivity; **503** if DB unreachable |

Full contracts: [docs/API.md](docs/API.md). Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
