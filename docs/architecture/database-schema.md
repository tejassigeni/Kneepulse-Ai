# Database Schema & Entity Relationships

Target RDBMS: **PostgreSQL 16** (managed via SQLAlchemy 2.x ORM and Alembic migrations in
`backend/alembic/`). All primary keys are UUIDv4, all timestamps are timezone-aware UTC
(`TIMESTAMPTZ`), and `JSONB` is used only for flexible metadata/evidence payloads.

## Entity Relationship Diagram

```mermaid
erDiagram
    patients ||--o{ patient_physiotherapist_assignments : "assigned"
    physiotherapists ||--o{ patient_physiotherapist_assignments : "manages"
    patients ||--o{ rehabilitation_sessions : "performs"
    sensor_devices ||--o{ rehabilitation_sessions : "used_in"
    rehabilitation_sessions ||--o{ raw_sensor_samples : "records"
    sensor_devices ||--o{ raw_sensor_samples : "captured_by"
    rehabilitation_sessions ||--o{ processed_session_metrics : "produces"
    patients ||--o{ anomaly_events : "has"
    rehabilitation_sessions ||--o{ anomaly_events : "detected_in"
    patients ||--o{ prediction_results : "has"
    rehabilitation_sessions ||--o{ prediction_results : "context_for"
    rehabilitation_sessions ||--o{ symptom_reports : "accompanied_by"
    patients ||--o| user_accounts : "authenticates"
    physiotherapists ||--o| user_accounts : "authenticates"
    patients ||--o{ exercise_plans : "assigned_plan"
    physiotherapists ||--o{ exercise_plans : "configures"
    exercise_plans ||--o{ rehabilitation_sessions : "guides"
    rehabilitation_sessions ||--o{ performance_reports : "interpreted_by"
    patients ||--o{ performance_reports : "owns_report"
```

## Tables

| Table | Key Columns & Constraints | Deletion Behaviour |
|-------|---------------------------|--------------------|
| `patients` | `id` (UUID PK), `patient_code` (unique, indexed), `display_name`, `created_at`, `updated_at` | Referenced sessions/anomalies/predictions use `RESTRICT` |
| `physiotherapists` | `id` (UUID PK), `display_name`, `reference_code` (nullable, unique, indexed), `created_at`, `updated_at` | Assignments `CASCADE` |
| `patient_physiotherapist_assignments` | `id` (UUID PK), `patient_id` (FK), `physiotherapist_id` (FK), `assigned_at`, `status` (`active\|inactive\|completed`), unique `(patient_id, physiotherapist_id)` | `CASCADE` on patient/physio delete |
| `sensor_devices` | `id` (UUID PK), `device_code` (unique, indexed), `device_type`, `status` (`active\|inactive\|maintenance\|retired`), `firmware_version`, `configuration_metadata` (`JSONB`), `created_at` | `SET NULL` on sessions/samples |
| `rehabilitation_sessions` | `id` (UUID PK), `patient_id` (FK), `device_id` (nullable FK), `exercise_plan_id` (nullable FK -> `exercise_plans.id`), `exercise_type` (default `seated_knee_flexion_extension`), `affected_limb` (`left\|right`), `started_at`, `ended_at` (`>= started_at`), `data_source` (`simulator\|recorded_dataset\|esp32`), `status` (`active\|completed\|cancelled`), `notes`, unique `(id, patient_id)` | `RESTRICT` on patient; `SET NULL` on device/plan |
| `raw_sensor_samples` | `id` (UUID PK), `session_id` (FK), `device_id` (nullable FK), `sensor_segment` (`thigh\|shank`), `limb_side` (`left\|right`), `sequence_number` (`>=0`), `captured_at`, `device_timestamp_ms` (`>=0`), `accel_x/y/z` (`DOUBLE PRECISION`, m/s²), `gyro_x/y/z` (`DOUBLE PRECISION`, rad/s), `data_source`, `schema_version`, `ingested_at`; unique `(session_id, sensor_segment, limb_side, sequence_number)` | `RESTRICT` on session (preserves raw readings); `SET NULL` on device |
| `processed_session_metrics` | `id` (UUID PK), `session_id` (FK), `metric_name`, `metric_value`, `unit`, `measurement_window`, `algorithm_version`, `calculated_at`, `metadata_json` (`JSONB`) | `CASCADE` on session |
| `anomaly_events` | `id` (UUID PK), `patient_id` (FK), `session_id` (FK), `anomaly_type`, `severity` (`low\|medium\|high\|critical`), `detection_score`, `event_timestamp`, `baseline_version`, `model_version`, `supporting_evidence` (`JSONB`), `review_status` (`unreviewed\|acknowledged\|confirmed\|dismissed`), `created_at`; composite FK `(session_id, patient_id) -> rehabilitation_sessions(id, patient_id)` | `RESTRICT` |
| `prediction_results` | `id` (UUID PK), `patient_id` (FK), `session_id` (nullable FK), `predicted_metric`, `prediction_horizon`, `predicted_value`, `unit`, `confidence_interval_low/high`, `model_version`, `generated_at`, `input_summary` (`JSONB`), `validation_status` (`experimental\|retrospective_eval\|validated`); composite FK `(session_id, patient_id) -> rehabilitation_sessions(id, patient_id)` | `RESTRICT` |
| `symptom_reports` | `id` (UUID PK), `session_id` (FK), `pain_score` (0–10), `stiffness_score` (0–10), `swelling_reported` (bool), `notes`, `submitted_at` (patient-reported, non-diagnostic) | `CASCADE` on session |
| `user_accounts` | `id` (UUID PK), `email` (unique, indexed), `password_hash` (Argon2id), `role` (`patient\|physiotherapist\|admin`), `patient_id` (unique nullable FK), `physiotherapist_id` (unique nullable FK), `is_active`, `last_login_at`, `created_at`, `updated_at`; role-to-profile exclusivity CHECK | `CASCADE` on patient/physio |
| `revoked_tokens` | `jti` (String PK), `revoked_at`, `expires_at` (indexed) | Auto-pruned past `expires_at` |
| `exercise_plans` | `id` (UUID PK), `patient_id` (FK), `physiotherapist_id` (nullable FK), `title`, `exercise_type`, `affected_limb`, `instructions`, `target_repetitions`, `target_rom_deg`, `target_max_flexion_deg`, `target_min_extension_deg`, `target_rep_duration_s`, `target_sessions_per_week`, `clinician_notes`, `status` | `CASCADE` on patient; `SET NULL` on physio |
| `performance_reports` | `id` (UUID PK), `session_id` (FK), `patient_id` (FK), `report_version`, `scoring_config_version`, `baseline_version`, `target_config_version`, `overall_score`, `score_category`, `data_quality_status`, `report_snapshot` (`JSONB`), `clinician_notes`, `review_status`, `reviewed_by_physiotherapist_id`, `reviewed_at`, `generated_at`; composite FK `(session_id, patient_id) -> rehabilitation_sessions` | `CASCADE` on session; `RESTRICT` on patient |

## Data Integrity & Cross-Patient Protections
- **Immutable raw sensor data**: `raw_sensor_samples` uses `ON DELETE RESTRICT` toward `rehabilitation_sessions`, and the ingestion service rejects conflicting updates to existing `(session_id, sensor_segment, limb_side, sequence_number)` rows with `409 Conflict`.
- **Cross-patient prevention**: Composite foreign keys on `anomaly_events` and `prediction_results` enforce at the database level that a referenced `session_id` belongs to the same `patient_id`.
- **Bilateral extensibility**: Each raw sample explicitly stores `limb_side` (`left` or `right`) and `sensor_segment` (`thigh` or `shank`), supporting dual-leg setups without altering the table schema.

## Alembic Migration Commands (Windows PowerShell)

```powershell
cd backend
python -m uv run alembic current
python -m uv run alembic upgrade head
python -m uv run alembic downgrade base
python -m uv run alembic revision --autogenerate -m "describe_change"
```
