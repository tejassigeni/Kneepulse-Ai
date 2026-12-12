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
| Settings | `app/core/config.py` |
| DB engine/session | `app/db/session.py`, models registry `app/db/models.py` |
| Services | `app/services/*` |
| Routes | `app/api/routes/*`, aggregated in `app/api/router.py` |
| Migrations | `backend/alembic/` |

## Change log
- **Phase 1** — foundation: health/readiness endpoints, CORS, env config, Alembic scaffold,
  frontend status card, Docker Compose + Docker-free dev DB.
