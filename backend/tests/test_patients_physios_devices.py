import uuid


def test_patient_crud_and_uniqueness(client):
    create_resp = client.post(
        "/api/v1/patients",
        json={"patient_code": "PAT-TEST-001", "display_name": "Test Patient Alpha"},
    )
    assert create_resp.status_code == 201
    patient = create_resp.json()
    assert patient["patient_code"] == "PAT-TEST-001"
    assert patient["display_name"] == "Test Patient Alpha"
    pid = patient["id"]

    # Duplicate patient_code rejected with 409
    dup_resp = client.post(
        "/api/v1/patients",
        json={"patient_code": "PAT-TEST-001", "display_name": "Duplicate"},
    )
    assert dup_resp.status_code == 409

    # Retrieve single & list
    get_resp = client.get(f"/api/v1/patients/{pid}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == pid

    list_resp = client.get("/api/v1/patients?limit=10&offset=0")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["items"][0]["id"] == pid

    # Partial update
    patch_resp = client.patch(
        f"/api/v1/patients/{pid}",
        json={"display_name": "Test Patient Updated"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["display_name"] == "Test Patient Updated"

    # Missing patient 404
    assert client.get(f"/api/v1/patients/{uuid.uuid4()}").status_code == 404


def test_physiotherapist_creation_and_retrieval(client):
    r1 = client.post(
        "/api/v1/physiotherapists",
        json={"display_name": "Dr. Sim Clinician", "reference_code": "PT-REF-01"},
    )
    assert r1.status_code == 201
    pt = r1.json()
    assert pt["reference_code"] == "PT-REF-01"

    # Optional reference_code allowed (multiple NULLs)
    r2 = client.post(
        "/api/v1/physiotherapists",
        json={"display_name": "Clinician Two"},
    )
    assert r2.status_code == 201
    assert r2.json()["reference_code"] is None

    # Duplicate reference_code rejected
    dup = client.post(
        "/api/v1/physiotherapists",
        json={"display_name": "Other", "reference_code": "PT-REF-01"},
    )
    assert dup.status_code == 409

    listed = client.get("/api/v1/physiotherapists")
    assert listed.status_code == 200
    assert listed.json()["total"] == 2

    fetched = client.get(f"/api/v1/physiotherapists/{pt['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["display_name"] == "Dr. Sim Clinician"


def test_patient_physiotherapist_assignment(client):
    p = client.post(
        "/api/v1/patients",
        json={"patient_code": "PAT-ASG-01", "display_name": "Patient One"},
    ).json()
    pt = client.post(
        "/api/v1/physiotherapists",
        json={"display_name": "PT One", "reference_code": "PT-ASG-01"},
    ).json()

    asg = client.post(
        "/api/v1/assignments",
        json={"patient_id": p["id"], "physiotherapist_id": pt["id"], "status": "active"},
    )
    assert asg.status_code == 201
    assert asg.json()["status"] == "active"

    # Duplicate assignment rejected
    dup = client.post(
        "/api/v1/assignments",
        json={"patient_id": p["id"], "physiotherapist_id": pt["id"]},
    )
    assert dup.status_code == 409

    # Missing entity rejected with 404
    missing = client.post(
        "/api/v1/assignments",
        json={"patient_id": str(uuid.uuid4()), "physiotherapist_id": pt["id"]},
    )
    assert missing.status_code == 404

    linked = client.get(f"/api/v1/patients/{p['id']}/physiotherapists")
    assert linked.status_code == 200
    items = linked.json()
    assert len(items) == 1
    assert items[0]["physiotherapist"]["id"] == pt["id"]
    assert items[0]["assignment_status"] == "active"


def test_device_registration_and_listing(client):
    r = client.post(
        "/api/v1/devices",
        json={
            "device_code": "ESP32-SIM-001",
            "device_type": "esp32_dual_imu",
            "status": "active",
            "firmware_version": "0.1.0-dev",
            "configuration_metadata": {"sample_rate_hz": 100, "imus": ["thigh", "shank"]},
        },
    )
    assert r.status_code == 201
    dev = r.json()
    assert dev["device_code"] == "ESP32-SIM-001"
    assert dev["configuration_metadata"]["sample_rate_hz"] == 100

    # Duplicate device_code
    assert (
        client.post(
            "/api/v1/devices",
            json={"device_code": "ESP32-SIM-001", "device_type": "esp32_dual_imu"},
        ).status_code
        == 409
    )

    assert client.get(f"/api/v1/devices/{dev['id']}").status_code == 200
    listed = client.get("/api/v1/devices?status=active")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
