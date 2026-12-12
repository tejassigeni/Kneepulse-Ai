import uuid


def _seed_patient_and_device(client):
    p = client.post(
        "/api/v1/patients",
        json={"patient_code": "PAT-SES-01", "display_name": "Session Patient"},
    ).json()
    d = client.post(
        "/api/v1/devices",
        json={"device_code": "DEV-SES-01", "device_type": "virtual_simulator"},
    ).json()
    return p, d


def test_rehabilitation_session_lifecycle(client):
    p, d = _seed_patient_and_device(client)

    # Create active session
    resp = client.post(
        "/api/v1/sessions",
        json={
            "patient_id": p["id"],
            "device_id": d["id"],
            "exercise_type": "seated_knee_flexion_extension",
            "affected_limb": "right",
            "data_source": "simulator",
            "notes": "Baseline synthetic session",
        },
    )
    assert resp.status_code == 201
    ses = resp.json()
    assert ses["status"] == "active"
    assert ses["affected_limb"] == "right"

    # Patient sessions endpoint
    p_sessions = client.get(f"/api/v1/patients/{p['id']}/sessions")
    assert p_sessions.status_code == 200
    assert p_sessions.json()["total"] == 1

    # Invalid ended_at earlier than started_at rejected
    bad_end = client.patch(
        f"/api/v1/sessions/{ses['id']}",
        json={"ended_at": "2020-01-01T00:00:00Z"},
    )
    assert bad_end.status_code == 422

    # Close session
    closed = client.patch(
        f"/api/v1/sessions/{ses['id']}",
        json={"status": "completed", "notes": "Finished 10 reps"},
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "completed"
    assert closed.json()["ended_at"] is not None

    # Cannot re-open closed session
    reopen = client.patch(f"/api/v1/sessions/{ses['id']}", json={"status": "active"})
    assert reopen.status_code == 409

    # Filter list by status
    filtered = client.get(f"/api/v1/sessions?patient_id={p['id']}&status=completed")
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1


def test_session_creation_rejects_unknown_fk_and_invalid_fields(client):
    assert (
        client.post(
            "/api/v1/sessions",
            json={
                "patient_id": str(uuid.uuid4()),
                "affected_limb": "left",
                "data_source": "simulator",
            },
        ).status_code
        == 404
    )

    p = client.post(
        "/api/v1/patients",
        json={"patient_code": "PAT-SES-02", "display_name": "P2"},
    ).json()

    assert (
        client.post(
            "/api/v1/sessions",
            json={
                "patient_id": p["id"],
                "device_id": str(uuid.uuid4()),
                "affected_limb": "left",
                "data_source": "simulator",
            },
        ).status_code
        == 404
    )


def test_symptom_reports_creation_and_validation(client):
    p, _ = _seed_patient_and_device(client)
    ses = client.post(
        "/api/v1/sessions",
        json={
            "patient_id": p["id"],
            "affected_limb": "left",
            "data_source": "recorded_dataset",
        },
    ).json()

    r = client.post(
        f"/api/v1/sessions/{ses['id']}/symptoms",
        json={
            "pain_score": 3,
            "stiffness_score": 4,
            "swelling_reported": False,
            "notes": "Mild morning stiffness",
        },
    )
    assert r.status_code == 201
    assert r.json()["pain_score"] == 3

    # Out-of-range pain score rejected
    bad = client.post(
        f"/api/v1/sessions/{ses['id']}/symptoms",
        json={"pain_score": 11, "stiffness_score": 2, "swelling_reported": True},
    )
    assert bad.status_code == 422

    listed = client.get(f"/api/v1/sessions/{ses['id']}/symptoms")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
