# Sensor Data Contract v1.0

Version: `1.0`  
Schema identifier: `schema_version = "1.0"`  
Producers: `sensor_simulator` (Phase 3, `data_source="simulator"`), Recorded Datasets (`"recorded_dataset"`), ESP32 Dual-IMU Firmware (Phase 9, `"esp32"`).  
Consumer: `POST /api/v1/sessions/{session_id}/samples/batch`

> **Simulated vs Physical Data:** Samples produced by `sensor_simulator` always set `data_source = "simulator"` and include `data_kind = "simulated"` in local export metadata; they must never be presented as real patient measurements.

## Design Principles
- One shared, versioned JSON contract so simulated streams, recorded datasets, and physical ESP32 hardware are interchangeable without changing backend ingestion or storage.
- Raw readings are preserved verbatim in `raw_sensor_samples` and separated from processed movement metrics.
- Bilateral future-proofing: each sample declares both `sensor_segment` (`thigh` or `shank`, where `shank` corresponds to the shin) and `limb_side` (`left` or `right`).

## Units & Physical Validation Bounds

| Field | Required Unit | Validation Rule |
|-------|---------------|-----------------|
| `accel_unit` | `"m/s2"` | Literal `"m/s2"` required in batch envelope |
| `gyro_unit` | `"rad/s"` | Literal `"rad/s"` required in batch envelope |
| `accel_x`, `accel_y`, `accel_z` | m/s² | Finite float, `[-200.0, 200.0]` (~±20g) |
| `gyro_x`, `gyro_y`, `gyro_z` | rad/s | Finite float, `[-50.0, 50.0]` (~±2860 °/s) |
| `sequence_number` | integer | `>= 0` (per `(session_id, sensor_segment, limb_side)`) |
| `device_timestamp_ms` | milliseconds | Integer `>= 0` (monotonic device clock) |
| `captured_at` | ISO-8601 UTC | Timezone-aware datetime (normalized to UTC; naive timestamps rejected) |
| `sensor_segment` | enum | `"thigh"` or `"shank"` |
| `limb_side` | enum | `"left"` or `"right"` |
| `data_source` | enum | `"simulator"`, `"recorded_dataset"`, or `"esp32"` (must match session) |

## Batch Payload Structure

```json
{
  "schema_version": "1.0",
  "accel_unit": "m/s2",
  "gyro_unit": "rad/s",
  "device_id": "2c8d1f3e-1111-4a2b-8c3d-000000000001",
  "samples": [
    {
      "sensor_segment": "thigh",
      "limb_side": "right",
      "sequence_number": 0,
      "captured_at": "2026-12-12T12:00:00.000Z",
      "device_timestamp_ms": 0,
      "accel_x": 0.12,
      "accel_y": -0.34,
      "accel_z": 9.81,
      "gyro_x": 0.05,
      "gyro_y": -0.02,
      "gyro_z": 0.01,
      "schema_version": "1.0"
    },
    {
      "sensor_segment": "shank",
      "limb_side": "right",
      "sequence_number": 0,
      "captured_at": "2026-12-12T12:00:00.000Z",
      "device_timestamp_ms": 0,
      "accel_x": 0.08,
      "accel_y": -0.11,
      "accel_z": 9.79,
      "gyro_x": 0.04,
      "gyro_y": -0.01,
      "gyro_z": 0.00,
      "schema_version": "1.0"
    }
  ]
}
```

## Idempotency, Atomicity & Limits
- **Idempotency key**: `(session_id, sensor_segment, limb_side, sequence_number)`.
- Re-sending identical readings returns HTTP `201` with `inserted_count: 0` and `duplicate_count: N`.
- Sending different readings for an existing key rolls back the entire batch and returns HTTP `409 Conflict` (existing raw readings are never overwritten).
- Closed sessions (`completed` or `cancelled`) reject ingestion with HTTP `409 Conflict` (`error: "session_closed"`).
- Default limits (configurable via env): `MAX_SAMPLE_BATCH_SIZE=1000`, `MAX_REQUEST_BODY_BYTES=2097152` (2 MiB).
