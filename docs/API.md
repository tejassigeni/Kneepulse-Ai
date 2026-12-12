# API Contract

Base URL: `${VITE_API_BASE_URL}` (default `http://localhost:8000/api/v1`).
Interactive OpenAPI docs: `/api/v1/docs`; schema: `/api/v1/openapi.json`.

## Health

### `GET /health` → 200
```json
{ "status": "ok", "service": "KneePulse AI", "version": "0.1.0",
  "environment": "development", "timestamp": "2026-12-12T12:18:58Z" }
```

### `GET /health/ready` → 200 | 503
```json
{ "status": "ready", "database": { "ok": true, "dialect": "postgresql", "latency_ms": 28.7, "error": null } }
```
On DB failure: HTTP 503 with `status: "unavailable"`, `database.ok: false`, `database.error`
set to the exception class name (no connection details are leaked).
