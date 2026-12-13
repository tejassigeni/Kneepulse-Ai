from datetime import UTC, datetime

from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.models import AnomalyEvent, RehabilitationSession


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_rbac_enforcement_across_roles_and_assignments(client, db_session, monkeypatch):
    # Create 2 patients, 2 physiotherapists, 1 assignment (p1 <-> pt1), 1 session & anomaly for p1
    p1 = client.post(
        "/api/v1/patients", json={"patient_code": "PAT-RBAC-1", "display_name": "Patient One"}
    ).json()
    p2 = client.post(
        "/api/v1/patients", json={"patient_code": "PAT-RBAC-2", "display_name": "Patient Two"}
    ).json()
    pt1 = client.post(
        "/api/v1/physiotherapists",
        json={"display_name": "PT One", "reference_code": "PT-RB-1"},
    ).json()
    pt2 = client.post(
        "/api/v1/physiotherapists",
        json={"display_name": "PT Two", "reference_code": "PT-RB-2"},
    ).json()

    assert (
        client.post(
            "/api/v1/assignments",
            json={"patient_id": p1["id"], "physiotherapist_id": pt1["id"]},
        ).status_code
        == 201
    )

    ses_p1 = RehabilitationSession(
        patient_id=p1["id"],
        affected_limb="right",
        data_source="simulator",
        status="completed",
    )
    ses_p2 = RehabilitationSession(
        patient_id=p2["id"],
        affected_limb="left",
        data_source="simulator",
        status="completed",
    )
    db_session.add_all([ses_p1, ses_p2])
    db_session.flush()

    anom_p1 = AnomalyEvent(
        patient_id=p1["id"],
        session_id=ses_p1.id,
        anomaly_type="rom_drop",
        severity="medium",
        detection_score=0.75,
        event_timestamp=datetime(2026, 12, 13, 10, 0, tzinfo=UTC),
        baseline_version="b-0.1.0-n3",
        model_version="0.1.0",
        supporting_evidence={"drop_deg": 12.0},
        review_status="unreviewed",
    )
    db_session.add(anom_p1)
    db_session.commit()

    # Turn on AUTH_ENFORCE=true
    monkeypatch.setenv("AUTH_ENFORCE", "true")
    get_settings.cache_clear()
    try:
        # 1. Unauthenticated requests rejected on protected routes, allowed on health/token
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/health/ready").status_code == 200
        assert client.get("/api/v1/patients").status_code == 401
        assert (
            client.get("/api/v1/patients", headers={"Authorization": "Bearer bad.token.sig"}).status_code
            == 401
        )

        # Issue real tokens via POST /auth/token
        t_p1 = client.post(
            "/api/v1/auth/token", json={"role": "patient", "actor_id": p1["id"]}
        ).json()["access_token"]
        t_pt1 = client.post(
            "/api/v1/auth/token", json={"role": "physiotherapist", "actor_id": pt1["id"]}
        ).json()["access_token"]
        t_pt2 = client.post(
            "/api/v1/auth/token", json={"role": "physiotherapist", "actor_id": pt2["id"]}
        ).json()["access_token"]
        t_admin = client.post("/api/v1/auth/token", json={"role": "admin"}).json()["access_token"]

        # Expired token rejected with 401
        expired_tok, _ = create_access_token(role="admin", actor_id=None, ttl_minutes=-1)
        assert client.get("/api/v1/auth/me", headers=_headers(expired_tok)).status_code == 401

        # 2. Patient role checks
        me_p1 = client.get("/api/v1/auth/me", headers=_headers(t_p1))
        assert me_p1.status_code == 200
        assert me_p1.json()["role"] == "patient"

        # Patient sees only self
        p1_list = client.get("/api/v1/patients", headers=_headers(t_p1)).json()
        assert p1_list["total"] == 1
        assert p1_list["items"][0]["id"] == p1["id"]

        assert client.get(f"/api/v1/patients/{p1['id']}", headers=_headers(t_p1)).status_code == 200
        assert client.get(f"/api/v1/patients/{p2['id']}", headers=_headers(t_p1)).status_code == 403
        assert client.get(f"/api/v1/sessions/{ses_p2.id}", headers=_headers(t_p1)).status_code == 403
        assert (
            client.patch(
                f"/api/v1/anomalies/{anom_p1.id}/review",
                json={"review_status": "confirmed"},
                headers=_headers(t_p1),
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/physiotherapists/{pt1['id']}/patients", headers=_headers(t_p1)
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/devices",
                json={"device_code": "DEV-BLOCK", "device_type": "esp32_dual_imu"},
                headers=_headers(t_p1),
            ).status_code
            == 403
        )

        # 3. Physiotherapist role checks (caseload scoping + cross-patient isolation)
        caseload_pt1 = client.get(
            f"/api/v1/physiotherapists/{pt1['id']}/patients", headers=_headers(t_pt1)
        )
        assert caseload_pt1.status_code == 200
        assert len(caseload_pt1.json()) == 1
        assert caseload_pt1.json()[0]["patient"]["id"] == p1["id"]

        # PT1 can read & review assigned p1, but NOT unassigned p2 or PT2's caseload
        assert client.get(f"/api/v1/patients/{p1['id']}", headers=_headers(t_pt1)).status_code == 200
        assert client.get(f"/api/v1/patients/{p2['id']}", headers=_headers(t_pt1)).status_code == 403
        assert (
            client.get(
                f"/api/v1/physiotherapists/{pt2['id']}/patients", headers=_headers(t_pt1)
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/anomalies/{anom_p1.id}/review",
                json={"review_status": "confirmed"},
                headers=_headers(t_pt1),
            ).status_code
            == 200
        )

        # PT2 (unassigned to p1) gets 403 when trying to review p1's anomaly
        assert (
            client.patch(
                f"/api/v1/anomalies/{anom_p1.id}/review",
                json={"review_status": "dismissed"},
                headers=_headers(t_pt2),
            ).status_code
            == 403
        )
        assert client.get("/api/v1/patients", headers=_headers(t_pt2)).json()["total"] == 0

        # PT cannot create another physiotherapist
        assert (
            client.post(
                "/api/v1/physiotherapists",
                json={"display_name": "Unauthorized PT"},
                headers=_headers(t_pt1),
            ).status_code
            == 403
        )

        # 4. Admin role checks
        assert client.get("/api/v1/patients", headers=_headers(t_admin)).json()["total"] == 2
        assert client.get(f"/api/v1/patients/{p2['id']}", headers=_headers(t_admin)).status_code == 200
    finally:
        monkeypatch.delenv("AUTH_ENFORCE", raising=False)
        get_settings.cache_clear()
