# KneePulse AI

Intelligent knee rehabilitation monitoring: two-IMU (thigh + shin) wearable → ESP32 → backend
→ signal processing → personalised ML → patient & physiotherapist dashboards.

> **Status:** software-first development using simulated and synthetic data (Phases 1–8 complete). Not a medical device and not
> clinically validated. Role-based access control (`AUTH_ENFORCE`) is implemented and opt-in for local dev. See
> [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md).

## Repository layout (modular monolith, single repo)

| Path | Purpose |
|------|---------|
| `backend/` | FastAPI app (`api/routes` → `services` → `repositories` → `db`), Alembic migrations |
| `frontend/` | React 19 + TypeScript + Vite + Tailwind + Recharts (`Patient Portal` `/patient/*` & `Physiotherapist Portal` `/physio/*`) |
| `tools/devdb/` | Optional Docker-free local PostgreSQL (`pgserver`) |
| `sensor_simulator/` | Two-IMU (thigh + shank) simulator, 7 scenarios, CSV/JSON/plot exporters, API client & CLI |
| `processing/` | Independent signal processing (`kneepulse-processing`): validation, filtering, calibration, orientation, ROM & rep metrics |
| `ml/` | Independent AI/ML (`kneepulse-ml`): personalised baselines, anomaly detection, classification, experimental prediction |
| `tests/integration/` | Cross-module PostgreSQL end-to-end, resilience, and quantitative accuracy/ML evaluation suite |
| `tools/demo/` | Reproducible end-to-end demonstration and benchmark runner (`run_demo.py`) |
| `docs/` | Architecture, database schema, sensor contract v1.0, signal processing, ML engine, API reference, integration/evaluation report |
| *(later)* `firmware/` | Added in Phase 9 |

## Prerequisites (Windows PowerShell)

- Python ≥ 3.12 managed by **uv** (if the standalone installer fails TLS validation, install via `python -m pip install --user uv` and run `python -m uv`)
- Node.js ≥ 20 + npm
- PostgreSQL 16 via **Docker Compose** (preferred) *or* `tools/devdb` (no Docker)

> If your network intercepts TLS, set `$env:UV_SYSTEM_CERTS="1"` before running `uv`.

## Setup (Windows PowerShell)

```powershell
Copy-Item .env.example .env
$env:UV_SYSTEM_CERTS="1"
python -m uv sync --all-packages
cd frontend; npm install; cd ..
```

### Database — option A: Docker Compose (preferred)
```powershell
docker compose up -d db              # PostgreSQL on localhost:5432
```

### Database — option B: no Docker (`tools/devdb`)
```powershell
python -m uv run --package kneepulse-devdb python tools/devdb/devdb.py
```
Starts PostgreSQL 16 from `./.devdb` and updates `DATABASE_URL` in `.env` (keep this terminal open).

### Apply Database Migrations
```powershell
cd backend
python -m uv run alembic upgrade head
cd ..
```

## Run

```powershell
# Terminal 1 — backend (http://localhost:8000, Swagger docs at /api/v1/docs)
cd backend; python -m uv run uvicorn app.main:app --reload --port 8000

# Terminal 2 — frontend (http://localhost:5173)
cd frontend; npm run dev
```

### Patient Portal (`/patient`)
- **Overview (`/patient`)**: KPI summary cards, recovery & consistency trend chart, experimental next-session outlook, latest ROM visualisation, and movement deviation alerts.
- **Sessions & Reports (`/patient/sessions`)**: exercise session history, movement metrics, per-repetition ROM chart & table, deviation alerts, symptom logging, JSON export, and printable reports.
- **Profile & System (`/patient/profile`)**: editable patient profile, assigned physiotherapists, personalised movement baseline table, and live API/DB system status.

### Physiotherapist Portal (`/physio`)
- **Caseload Overview (`/physio`)**: scoped by RBAC Bearer token (`POST /api/v1/auth/token`), displays assigned patients, baseline status, latest ROM, and unreviewed alerts.
- **Patient Workspace (`/physio/patient`)**: patient history & movement analytics, side-by-side session comparison, anomaly review triage (`PATCH /anomalies/{id}/review`), experimental prediction inspection, and printable/JSON progress reports.

## Tests & Linting

```powershell
# Backend unit tests (isolated SQLite)
cd backend; python -m uv run pytest tests -v

# Backend full integration tests (real PostgreSQL, including fresh DB migration test)
$env:TEST_DATABASE_URL="postgresql+psycopg://postgres:@127.0.0.1:<port>/kneepulse"
cd backend; python -m uv run pytest tests -v

# Backend + Simulator + Processing + ML + Tools + Tests lint
python -m uv run ruff check backend sensor_simulator processing ml tools tests

# Simulator, Processing, ML & Cross-Module Phase 8 Integration tests (PostgreSQL required for tests/integration)
$env:TEST_DATABASE_URL="postgresql+psycopg://postgres:@127.0.0.1:<port>/kneepulse_test"
python -m uv run pytest sensor_simulator/tests processing/tests ml/tests tests/integration -v

# Reproducible End-to-End Product Demo + Accuracy/ML Evaluation Benchmarks (live backend + frontend)
python -m uv run python tools/demo/run_demo.py --evaluate

# Frontend tests, build, lint
cd frontend; npm test; npm run build; npm run lint
```

## Sensor Simulator Quickstart

```powershell
python -m uv run python -m sensor_simulator scenarios
python -m uv run python -m sensor_simulator run --scenario normal --repetitions 5 --sampling-rate 50 --output csv
python -m uv run python -m sensor_simulator run --scenario normal --repetitions 5 --sampling-rate 50 --send-to-api
```

## Documentation

- [Database Schema & ER Diagram](docs/architecture/database-schema.md)
- [Sensor Data Contract v1.0](docs/architecture/sensor-data-contract-v1.md)
- [Signal Processing Architecture](docs/architecture/signal-processing.md)
- [AI/ML Engine Architecture](docs/architecture/ml-engine.md)
- [RBAC & Security Architecture](docs/architecture/rbac-security.md)
- [API Reference (`/api/v1`)](docs/api/api-reference.md)
- [Simulator Testing Guide](docs/testing/simulator-testing.md)
- [Integration & Evaluation Report](docs/testing/integration-evaluation-report.md)
- [Architecture Overview](docs/ARCHITECTURE.md)
