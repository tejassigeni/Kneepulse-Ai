# KneePulse AI — REST API Reference (`/api/v1`)

Base URL: `${VITE_API_BASE_URL}` (default `http://localhost:8000/api/v1`)  
OpenAPI Swagger UI: `http://localhost:8000/api/v1/docs`

> **Security & Auth Notice (Phase 2 Milestone):** Authentication and role-based access control
> (RBAC) are not yet implemented in Phase 2 and will be added before handling real patient
> data. Do not store real patient PII/PHI or secrets in development fixtures.

## Error Envelope
Domain errors return JSON:
```json
{ "error": "conflict | not_found | session_closed | validation_error | payload_too_large", "detail": "..." }
```
Request schema validation errors return standard FastAPI `422 Unprocessable Entity`.

---

## Authentication & RBAC (`/auth`)

See [RBAC & Security Architecture](../architecture/rbac-security.md) for the full role matrix and
`AUTH_ENFORCE` behaviour.

- `POST /auth/token` → `200 OK` (`{ "role": "patient|physiotherapist|admin", "actor_id": "uuid|null" }`) — development Bearer token issuer
- `GET /auth/me` → `200 OK` | `401` (`{ "role", "actor_id", "subject", "auth_enforced" }`)

---

## Health

- `GET /health` → `200 OK`
- `GET /health/ready` → `200 OK` | `503 Service Unavailable`

---

## Patients

### `POST /patients` → `201 Created`
```json
// Request
{ "patient_code": "PAT-SIM-001", "display_name": "Synthetic Demo Patient" }
// Response
{
  "id": "878100c4-a2db-4c99-b5f3-f8423750178a",
  "patient_code": "PAT-SIM-001",
  "display_name": "Synthetic Demo Patient",
  "created_at": "2026-12-12T13:22:02.800843Z",
  "updated_at": "2026-12-12T13:22:02.800843Z"
}
```
- `GET /patients?limit=50&offset=0` → `200 OK` (`PaginatedResponse[PatientRead]`)
- `GET /patients/{id}` → `200 OK` | `404`
- `PATCH /patients/{id}` → `200 OK` | `404` | `409`

---

## Physiotherapists & Assignments

### `POST /physiotherapists` → `201 Created`
```json
{ "display_name": "Dr. Demo Physio", "reference_code": "PT-DEMO-01" }
```
- `GET /physiotherapists?limit=50&offset=0` → `200 OK`
- `GET /physiotherapists/{id}` → `200 OK` | `404`
- `GET /physiotherapists/{id}/patients` → `200 OK` | `403` | `404` (`list[PhysiotherapistPatientRead]`) — physiotherapist caseload

### `POST /assignments` → `201 Created`
```json
{
  "patient_id": "878100c4-a2db-4c99-b5f3-f8423750178a",
  "physiotherapist_id": "9f10b222-1111-4444-8888-000000000002",
  "status": "active"
}
```
- `GET /patients/{id}/physiotherapists` → `200 OK` | `404`

---

## Sensor Devices

### `POST /devices` → `201 Created`
```json
{
  "device_code": "ESP32-SIM-001",
  "device_type": "esp32_dual_imu",
  "status": "active",
  "firmware_version": "0.1.0-dev",
  "configuration_metadata": { "sample_rate_hz": 100, "segments": ["thigh", "shank"] }
}
```
- `GET /devices?limit=50&offset=0&status=active` → `200 OK`
- `GET /devices/{id}` → `200 OK` | `404`

---

## Rehabilitation Sessions

### `POST /sessions` → `201 Created`
```json
// Request
{
  "patient_id": "878100c4-a2db-4c99-b5f3-f8423750178a",
  "device_id": "2c8d1f3e-1111-4a2b-8c3d-000000000001",
  "exercise_type": "seated_knee_flexion_extension",
  "affected_limb": "right",
  "data_source": "simulator",
  "notes": "Synthetic baseline run"
}
```
- `GET /sessions?limit=50&offset=0&patient_id=...&status=active&data_source=simulator` → `200 OK`
- `GET /sessions/{id}` → `200 OK` | `404`
- `PATCH /sessions/{id}` → `200 OK` (transitions `active` → `completed` or `cancelled`, validates `ended_at >= started_at`)
- `GET /patients/{id}/sessions?limit=50&offset=0` → `200 OK` | `404`

---

## Sensor Ingestion & Historical Data

### `POST /sessions/{id}/samples/batch` → `201 Created`
See [Sensor Data Contract v1.0](../architecture/sensor-data-contract-v1.md) for payload schema.
```json
// Response
{
  "session_id": "11111111-2222-3333-4444-555555555555",
  "schema_version": "1.0",
  "received_count": 2,
  "inserted_count": 2,
  "duplicate_count": 0
}
```

### `GET /sessions/{id}/samples` → `200 OK`
Query parameters: `limit` (1–1000, default 100), `offset` (default 0), `sensor_segment` (`thigh|shank`),
`limb_side` (`left|right`), `seq_from`, `seq_to`, `captured_from`, `captured_to`.

---

## Analytics, Processing, Anomalies, Predictions & Symptoms

> Anomaly detection and predictive ML endpoints remain read-only stored-record queries in Phase 4.
> Signal processing (`POST /sessions/{id}/process`) computes kinematic & repetition metrics from
> immutable `raw_sensor_samples` and persists them into `processed_session_metrics`.

### `POST /sessions/{id}/process` → `200 OK` | `404` | `422`
Runs the `kneepulse-processing` pipeline (`0.1.0`) for the session's `affected_limb` (or optional
override), replacing any prior `processed_session_metrics` rows for that session. Request body is
optional:
```json
// Optional Request Body
{
  "limb_side": "right",
  "lowpass_cutoff_hz": 6.0,
  "reference_knee_angle_deg": 90.0
}
```
Returns `SessionProcessResponse` with `validation`, `thigh_calibration`, `shank_calibration`,
`repetitions` (per-rep ROM/speed/duration/pause details), `summary_metrics`, and persisted `metrics`.

- `GET /sessions/{id}/metrics` → `200 OK` | `404` (`list[ProcessedMetricRead]`)
- `GET /patients/{id}/anomalies?limit=50&offset=0&session_id=...&severity=...&review_status=...` → `200 OK` | `404`
- `POST /sessions/{id}/anomalies/detect` → `200 OK` | `404` | `422` (evaluates session against prior patient baseline and persists `AnomalyEvent` rows)
- `PATCH /anomalies/{anomaly_id}/review` → `200 OK` | `404` (`{ "review_status": "unreviewed|acknowledged|confirmed|dismissed" }`)
- `GET /patients/{id}/baseline` → `200 OK` | `404` (`PatientBaselineResponse`)
- `GET /sessions/{session_a_id}/compare/{session_b_id}` → `200 OK` | `404` | `409` | `422`
- `GET /patients/{id}/predictions?limit=50&offset=0&session_id=...` → `200 OK` | `404`
- `POST /patients/{id}/predictions/generate` → `200 OK` | `404` | `422` (generates and persists **experimental** next-session ROM & consistency predictions with `validation_status="experimental"` and disclaimer)

### `POST /sessions/{id}/symptoms` → `201 Created`
```json
{ "pain_score": 3, "stiffness_score": 4, "swelling_reported": false, "notes": "Mild stiffness" }
```
- `GET /sessions/{id}/symptoms` → `200 OK` | `404`

---

## Authentication, Exercise Plans, Summary & Live WebSocket (Phase 8.1)

### Role-Based Authentication (`/api/v1/auth`)
- `POST /auth/register/patient` → `201 Created` | `409 Conflict` | `422` (creates linked `Patient` + `UserAccount` with Argon2id hash; public registration is patient-only)
- `POST /auth/login` → `200 OK` | `401 Unauthorized` | `403 Forbidden` (checks Argon2id password + optional `expected_role`: `"patient"` or `"physiotherapist"`)
- `POST /auth/logout` → `200 OK` | `401` (inserts token `jti` into `revoked_tokens`)
- `POST /auth/forgot-password` → `200 OK` (uniform non-enumerating confirmation response)
- `GET /auth/me` → `200 OK` | `401` (`role`, `actor_id`, `user_id`, `email`, `display_name`, `auth_enforced`)
- `POST /auth/token` → `200 OK` | `403` (development-only token issuer; disabled outside `APP_ENV=development`)

### Exercise Plans & Session Summary
- `POST /plans` → `201 Created` | `403` | `404` (physiotherapist/admin only for assigned patient)
- `GET /patients/{patient_id}/plans` → `200 OK` | `403` | `404`
- `GET /plans/{plan_id}` → `200 OK` | `403` | `404`
- `PATCH /plans/{plan_id}` → `200 OK` | `403` | `404`
- `GET /sessions/{id}/summary` → `200 OK` | `403` | `404` (`SessionSummaryResponse` with reps, duration, avg/max ROM, consistency, explainable 0–100 `performance_score`, deviations, previous-session comparison, and baseline comparison)

### Live Exercise Session WebSocket (`/api/v1/ws/sessions/{session_id}/live?token=<jwt>`)
- Authenticates Bearer token and verifies active session ownership/assignment (`4401`/`4403`/`4404`/`4409` on rejection).
- Client sends initial `{"action": "start", "source": "simulator" | "recorded_dataset", "scenario": "...", "sampling_rate_hz": 25.0, "repetitions": 6, "speed_multiplier": 1.0}` and runtime controls (`"pause"`, `"resume"`, `"stop"`).
- Backend streams `{"type": "telemetry", "is_simulated": true, "progress": 0..1, "data": LiveTelemetrySnapshot}` frames backed by real raw IMU ingestion + `LiveMovementProcessor`, and finishes with `{"type": "session_complete", "performance_report_id": "...", "summary": SessionSummaryResponse}`.

### Personalised Knee Performance Reports (`/api/v1/performance-reports`)
- `GET /sessions/{id}/performance-report` → `200 OK` | `403` | `404` (fetches latest immutable report snapshot or generates and stores one)
- `POST /sessions/{id}/performance-report/generate` → `201 Created` | `403` | `404` (generates and persists a new immutable 7-section `PerformanceReport` snapshot; custom `weights`/`scoring_config_version` require `physiotherapist`/`admin`)
- `GET /patients/{id}/performance-reports?limit=50&offset=0&session_id=...` → `200 OK` | `403` | `404`
- `GET /performance-reports/{report_id}` → `200 OK` | `403` | `404`
- `PATCH /performance-reports/{report_id}/review` → `200 OK` | `403` | `404` (physiotherapist/admin only for assigned patient: updates `review_status` and `clinician_notes`)
