from datetime import UTC, datetime, timedelta


def _create_active_session(client, *, data_source="simulator", with_device=True):
    p = client.post(
        "/api/v1/patients",
        json={"patient_code": "PAT-IMU-01", "display_name": "IMU Patient"},
    ).json()
    dev = None
    if with_device:
        dev = client.post(
            "/api/v1/devices",
            json={"device_code": "DEV-IMU-01", "device_type": "esp32_dual_imu"},
        ).json()
    ses = client.post(
        "/api/v1/sessions",
        json={
            "patient_id": p["id"],
            "device_id": dev["id"] if dev else None,
            "affected_limb": "right",
            "data_source": data_source,
        },
    ).json()
    return p, dev, ses


def _sample(seq: int, segment: str = "thigh", limb: str = "right", t0: datetime | None = None):
    base = t0 or datetime(2026, 12, 12, 12, 0, 0, tzinfo=UTC)
    ts = base + timedelta(milliseconds=seq * 10)
    return {
        "sensor_segment": segment,
        "limb_side": limb,
        "sequence_number": seq,
        "captured_at": ts.isoformat(),
        "device_timestamp_ms": seq * 10,
        "accel_x": 0.12 + seq * 0.01,
        "accel_y": -0.34,
        "accel_z": 9.81,
        "gyro_x": 0.05,
        "gyro_y": -0.02,
        "gyro_z": 0.01,
        "schema_version": "1.0",
    }


def test_two_sensor_batch_ingestion_and_bilateral_support(client):
    _, dev, ses = _create_active_session(client)
    batch = {
        "schema_version": "1.0",
        "accel_unit": "m/s2",
        "gyro_unit": "rad/s",
        "device_id": dev["id"],
        "samples": [
            _sample(0, "thigh", "right"),
            _sample(0, "shank", "right"),
            _sample(1, "thigh", "right"),
            _sample(1, "shank", "right"),
            # Bilateral future support: left limb samples in the same schema
            _sample(0, "thigh", "left"),
            _sample(0, "shank", "left"),
        ],
    }
    resp = client.post(f"/api/v1/sessions/{ses['id']}/samples/batch", json=batch)
    assert resp.status_code == 201
    body = resp.json()
    assert body == {
        "session_id": ses["id"],
        "schema_version": "1.0",
        "received_count": 6,
        "inserted_count": 6,
        "duplicate_count": 0,
    }


def test_duplicate_idempotency_and_conflict_rejection(client):
    _, _, ses = _create_active_session(client)
    s0 = _sample(0, "thigh", "right")
    s1 = _sample(1, "shank", "right")

    first = client.post(
        f"/api/v1/sessions/{ses['id']}/samples/batch",
        json={"schema_version": "1.0", "samples": [s0, s1]},
    )
    assert first.status_code == 201
    assert first.json()["inserted_count"] == 2

    # Exact replay -> idempotent, 0 inserted, 2 duplicates
    replay = client.post(
        f"/api/v1/sessions/{ses['id']}/samples/batch",
        json={"schema_version": "1.0", "samples": [s0, s1]},
    )
    assert replay.status_code == 201
    assert replay.json()["inserted_count"] == 0
    assert replay.json()["duplicate_count"] == 2

    # Conflicting sample on existing key + new sample in same batch -> 409 and whole batch rolled back
    conflicting = dict(s0)
    conflicting["accel_x"] = 4.25
    s2 = _sample(2, "thigh", "right")
    conflict_resp = client.post(
        f"/api/v1/sessions/{ses['id']}/samples/batch",
        json={"schema_version": "1.0", "samples": [s2, conflicting]},
    )
    assert conflict_resp.status_code == 409

    # Verify transaction rolled back s2 as well and s0 was NOT overwritten
    stored = client.get(f"/api/v1/sessions/{ses['id']}/samples").json()
    assert stored["total"] == 2
    thigh_0 = next(item for item in stored["items"] if item["sensor_segment"] == "thigh")
    assert thigh_0["accel_x"] == s0["accel_x"]


def test_invalid_samples_and_batch_limits_rejected(client, monkeypatch):
    from app.core.config import get_settings

    _, _, ses = _create_active_session(client)
    url = f"/api/v1/sessions/{ses['id']}/samples/batch"

    # Bad segment
    bad_seg = _sample(0, "thigh", "right")
    bad_seg["sensor_segment"] = "ankle"
    assert client.post(url, json={"samples": [bad_seg]}).status_code == 422

    # Bad limb
    bad_limb = _sample(0, "thigh", "right")
    bad_limb["limb_side"] = "center"
    assert client.post(url, json={"samples": [bad_limb]}).status_code == 422

    # Negative sequence
    bad_seq = _sample(0, "thigh", "right")
    bad_seq["sequence_number"] = -1
    assert client.post(url, json={"samples": [bad_seq]}).status_code == 422

    # Wrong unit
    assert (
        client.post(
            url,
            json={"accel_unit": "g", "samples": [_sample(0, "thigh", "right")]},
        ).status_code
        == 422
    )

    # Wrong schema version
    assert (
        client.post(
            url,
            json={"schema_version": "2.0", "samples": [_sample(0, "thigh", "right")]},
        ).status_code
        == 422
    )

    # Naive timestamp rejected
    naive = _sample(0, "thigh", "right")
    naive["captured_at"] = "2026-12-12T12:00:00"
    assert client.post(url, json={"samples": [naive]}).status_code == 422

    # Out-of-bounds IMU reading rejected
    oob = _sample(0, "thigh", "right")
    oob["accel_x"] = 999.0
    assert client.post(url, json={"samples": [oob]}).status_code == 422

    # Data source mismatch against session
    mismatch = _sample(0, "thigh", "right")
    mismatch["data_source"] = "esp32"
    assert client.post(url, json={"samples": [mismatch]}).status_code == 409

    # Batch size limit enforced
    monkeypatch.setenv("MAX_SAMPLE_BATCH_SIZE", "2")
    get_settings.cache_clear()
    try:
        too_many = [_sample(i, "thigh", "right") for i in range(3)]
        assert client.post(url, json={"samples": too_many}).status_code == 422
    finally:
        monkeypatch.delenv("MAX_SAMPLE_BATCH_SIZE", raising=False)
        get_settings.cache_clear()

    # Ensure zero samples persisted from all rejected calls
    assert client.get(f"/api/v1/sessions/{ses['id']}/samples").json()["total"] == 0


def test_request_size_limit_and_device_mismatch_rejected(client, monkeypatch):
    from app.core.config import get_settings

    _, _, ses = _create_active_session(client, with_device=True)
    other_dev = client.post(
        "/api/v1/devices",
        json={"device_code": "DEV-OTHER-99", "device_type": "esp32_dual_imu"},
    ).json()

    # Mismatched device_id rejected
    mismatch_resp = client.post(
        f"/api/v1/sessions/{ses['id']}/samples/batch",
        json={"device_id": other_dev["id"], "samples": [_sample(0, "thigh", "right")]},
    )
    assert mismatch_resp.status_code == 409

    # Oversized request rejected with 413
    monkeypatch.setenv("MAX_REQUEST_BODY_BYTES", "128")
    get_settings.cache_clear()
    try:
        from app.main import create_app
        from fastapi.testclient import TestClient

        with TestClient(create_app()) as limited_client:
            r = limited_client.post(
                f"/api/v1/sessions/{ses['id']}/samples/batch",
                json={"samples": [_sample(0, "thigh", "right")]},
            )
            assert r.status_code == 413
    finally:
        monkeypatch.delenv("MAX_REQUEST_BODY_BYTES", raising=False)
        get_settings.cache_clear()


def test_closed_session_ingestion_rejected(client):
    _, _, ses = _create_active_session(client)
    assert client.patch(f"/api/v1/sessions/{ses['id']}", json={"status": "completed"}).status_code == 200

    resp = client.post(
        f"/api/v1/sessions/{ses['id']}/samples/batch",
        json={"samples": [_sample(0, "thigh", "right")]},
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "session_closed"


def test_historical_sample_pagination_and_filtering(client):
    _, _, ses = _create_active_session(client, data_source="recorded_dataset", with_device=False)
    samples = []
    for seq in range(5):
        samples.append(_sample(seq, "thigh", "right"))
        samples.append(_sample(seq, "shank", "right"))

    assert (
        client.post(
            f"/api/v1/sessions/{ses['id']}/samples/batch",
            json={"samples": samples},
        ).status_code
        == 201
    )

    page1 = client.get(f"/api/v1/sessions/{ses['id']}/samples?limit=4&offset=0").json()
    page2 = client.get(f"/api/v1/sessions/{ses['id']}/samples?limit=4&offset=4").json()
    assert page1["total"] == 10
    assert len(page1["items"]) == 4
    assert len(page2["items"]) == 4
    # Deterministic ordering across pages
    ids1 = {x["id"] for x in page1["items"]}
    ids2 = {x["id"] for x in page2["items"]}
    assert ids1.isdisjoint(ids2)

    # Filter by sensor_segment and sequence range
    shank_filtered = client.get(
        f"/api/v1/sessions/{ses['id']}/samples?sensor_segment=shank&seq_from=2&seq_to=3"
    ).json()
    assert shank_filtered["total"] == 2
    assert all(item["sensor_segment"] == "shank" for item in shank_filtered["items"])
    assert [item["sequence_number"] for item in shank_filtered["items"]] == [2, 3]
