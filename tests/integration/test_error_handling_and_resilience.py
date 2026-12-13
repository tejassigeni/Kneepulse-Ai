"""Error-handling, validation, RBAC, and transactional resilience tests against PostgreSQL."""

from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient


def _sample(seq: int, *, accel_z: float = 9.81, segment: str = "thigh") -> dict:
    return {
        "sensor_segment": segment,
        "limb_side": "right",
        "sequence_number": seq,
        "captured_at": datetime(2026, 12, 13, 10, 0, seq % 60, tzinfo=UTC).isoformat(),
        "device_timestamp_ms": seq * 20,
        "accel_x": 0.1,
        "accel_y": 0.2,
        "accel_z": accel_z,
        "gyro_x": 0.01,
        "gyro_y": 0.02,
        "gyro_z": 0.0,
        "data_source": "simulator",
        "schema_version": "1.0",
    }


def test_http_error_contract_and_transactional_rollbacks(
    pg_client, monkeypatch, token_factory, reset_caches
):
    # Create baseline records unauthenticated while AUTH_ENFORCE is false.
    p1 = pg_client.post(
        "/api/v1/patients", json={"patient_code": "PAT-ERR-1", "display_name": "Error Test One"}
    ).json()
    p2 = pg_client.post(
        "/api/v1/patients", json={"patient_code": "PAT-ERR-2", "display_name": "Error Test Two"}
    ).json()
    s1 = pg_client.post(
        "/api/v1/sessions",
        json={"patient_id": p1["id"], "affected_limb": "right", "data_source": "simulator"},
    ).json()
    s2 = pg_client.post(
        "/api/v1/sessions",
        json={"patient_id": p2["id"], "affected_limb": "left", "data_source": "simulator"},
    ).json()

    # 1. 404 on unknown UUIDs
    missing_id = str(uuid.uuid4())
    assert pg_client.get(f"/api/v1/patients/{missing_id}").status_code == 404
    assert pg_client.get(f"/api/v1/sessions/{missing_id}").status_code == 404

    # 2. 422 on empty session processing and insufficient prediction history (< 3 sessions)
    assert pg_client.post(f"/api/v1/sessions/{s1['id']}/process").status_code == 422
    assert pg_client.post(f"/api/v1/patients/{p1['id']}/predictions/generate").status_code == 422

    # 3. 422 on invalid IMU values (NaN / invalid segment / unsupported schema)
    bad_batch = pg_client.post(
        f"/api/v1/sessions/{s1['id']}/samples/batch",
        json={"samples": [_sample(0, segment="thigh"), {**_sample(1), "sensor_segment": "ankle"}]},
    )
    assert bad_batch.status_code == 422
    # Entire invalid batch must be rejected transactionally -> 0 rows stored
    assert pg_client.get(f"/api/v1/sessions/{s1['id']}/samples").json()["total"] == 0

    nan_sample = _sample(0)
    nan_sample["accel_x"] = math.nan
    try:
        # Standard JSON encoders may reject NaN client-side; send raw JSON text if needed.
        resp_nan = pg_client.post(
            f"/api/v1/sessions/{s1['id']}/samples/batch",
            content='{"samples":[{"sensor_segment":"thigh","limb_side":"right","sequence_number":0,"captured_at":"2026-12-13T10:00:00Z","device_timestamp_ms":0,"accel_x":NaN,"accel_y":0.0,"accel_z":9.81,"gyro_x":0.0,"gyro_y":0.0,"gyro_z":0.0,"data_source":"simulator","schema_version":"1.0"}]}',
            headers={"Content-Type": "application/json"},
        )
        assert resp_nan.status_code == 422
    except ValueError:
        pass

    # 4. Valid batch succeeds; identical retry is idempotent; conflicting duplicate returns 409
    first = pg_client.post(
        f"/api/v1/sessions/{s1['id']}/samples/batch",
        json={"samples": [_sample(0), _sample(1)]},
    )
    assert first.status_code == 201
    assert first.json()["inserted_count"] == 2

    retry = pg_client.post(
        f"/api/v1/sessions/{s1['id']}/samples/batch",
        json={"samples": [_sample(0), _sample(1)]},
    )
    assert retry.status_code == 201
    assert retry.json()["duplicate_count"] == 2

    conflict = pg_client.post(
        f"/api/v1/sessions/{s1['id']}/samples/batch",
        json={"samples": [_sample(2), _sample(0, accel_z=1.25)]},
    )
    assert conflict.status_code == 409
    # Rollback ensures seq 2 from conflicting batch was not partially committed
    assert pg_client.get(f"/api/v1/sessions/{s1['id']}/samples").json()["total"] == 2

    # 5. Cross-patient session comparison rejected with 409
    assert pg_client.get(f"/api/v1/sessions/{s1['id']}/compare/{s2['id']}").status_code == 409

    # 6. Closed session rejects further sample ingestion with 409
    closed = pg_client.patch(f"/api/v1/sessions/{s1['id']}", json={"status": "completed"})
    assert closed.status_code == 200
    assert (
        pg_client.post(
            f"/api/v1/sessions/{s1['id']}/samples/batch",
            json={"samples": [_sample(5)]},
        ).status_code
        == 409
    )

    # 7. 413 payload limit enforcement when MAX_REQUEST_BODY_BYTES is tight
    monkeypatch.setenv("MAX_REQUEST_BODY_BYTES", "512")
    monkeypatch.setenv("AUTH_ENFORCE", "true")
    reset_caches()
    try:
        from app.main import create_app

        with TestClient(create_app()) as strict_client:
            # 401 when missing or malformed token
            assert strict_client.get("/api/v1/patients").status_code == 401
            assert (
                strict_client.get(
                    "/api/v1/patients", headers={"Authorization": "Bearer invalid.jwt.sig"}
                ).status_code
                == 401
            )

            # 403 when patient accesses another patient's data
            p1_hdrs = token_factory("patient", p1["id"])
            assert (
                strict_client.get(f"/api/v1/patients/{p2['id']}", headers=p1_hdrs).status_code == 403
            )

            # 413 when Content-Length exceeds MAX_REQUEST_BODY_BYTES
            oversized = strict_client.post(
                f"/api/v1/sessions/{s2['id']}/samples/batch",
                headers=token_factory("patient", p2["id"]),
                json={"samples": [_sample(i) for i in range(10)]},
            )
            assert oversized.status_code == 413
    finally:
        reset_caches()
