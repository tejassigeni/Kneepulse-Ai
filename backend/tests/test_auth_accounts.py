"""PostgreSQL integration tests for Argon2id auth, registration, RBAC, and logout revocation."""

from __future__ import annotations

from app.core.config import get_settings
from app.core.passwords import verify_password
from app.core.security import create_access_token
from app.db.models import Patient, PatientPhysiotherapistAssignment, Physiotherapist, UserAccount
from app.services.auth_service import AuthService


def _hdrs(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_patient_registration_argon2id_login_and_rbac_isolation(client, db_session, monkeypatch):
    monkeypatch.setenv("AUTH_ENFORCE", "true")
    get_settings.cache_clear()
    try:
        # 1. Public patient registration succeeds and hashes password with Argon2id
        reg = client.post(
            "/api/v1/auth/register/patient",
            json={
                "email": "Alice.Patient@Example.com",
                "password": "StrongPass123!",
                "display_name": "Alice Patient",
            },
        )
        assert reg.status_code == 201
        reg_body = reg.json()
        assert reg_body["user"]["role"] == "patient"
        assert reg_body["user"]["email"] == "alice.patient@example.com"
        pat1_id = reg_body["user"]["actor_id"]
        token_p1 = reg_body["access_token"]

        # Verify separate UserAccount row linked to Patient & hashed with Argon2id
        acct = db_session.query(UserAccount).filter_by(email="alice.patient@example.com").one()
        assert acct.password_hash.startswith("$argon2id$")
        assert verify_password(acct.password_hash, "StrongPass123!")
        assert str(acct.patient_id) == pat1_id
        assert acct.physiotherapist_id is None

        # Duplicate registration rejected cleanly (409)
        dup = client.post(
            "/api/v1/auth/register/patient",
            json={
                "email": "alice.patient@example.com",
                "password": "AnotherPass123!",
                "display_name": "Duplicate",
            },
        )
        assert dup.status_code == 409

        # Weak password rejected cleanly (422)
        weak = client.post(
            "/api/v1/auth/register/patient",
            json={"email": "weak@example.com", "password": "short", "display_name": "Weak"},
        )
        assert weak.status_code == 422

        # No unrestricted public physiotherapist signup endpoint exists
        no_pub_pt = client.post(
            "/api/v1/auth/register/physiotherapist",
            json={"email": "hacker@example.com", "password": "StrongPass123!", "display_name": "No"},
        )
        assert no_pub_pt.status_code == 404

        # 2. Seed second patient + physiotherapist (assigned ONLY to pat2, NOT pat1)
        pat2 = Patient(patient_code="PAT-AUTH-2", display_name="Bob Unassigned")
        pt1 = Physiotherapist(display_name="Dr. Maya Lin", reference_code="PT-AUTH-1")
        db_session.add_all([pat2, pt1])
        db_session.flush()
        db_session.add(
            PatientPhysiotherapistAssignment(
                patient_id=pat2.id, physiotherapist_id=pt1.id, status="active"
            )
        )
        db_session.commit()

        auth_svc = AuthService(db_session)
        auth_svc.provision_account_for_existing_actor(
            email="pt1@clinic.dev",
            password="PhysioStrong123!",
            role="physiotherapist",
            actor_id=pt1.id,
        )

        # 3. Invalid credentials return uniform 401
        bad_pw = client.post(
            "/api/v1/auth/login",
            json={"email": "alice.patient@example.com", "password": "WrongPassword1!"},
        )
        assert bad_pw.status_code == 401
        bad_email = client.post(
            "/api/v1/auth/login",
            json={"email": "unknown@example.com", "password": "StrongPass123!"},
        )
        assert bad_email.status_code == 401

        # 4. Wrong portal role rejected with 403
        wrong_portal = client.post(
            "/api/v1/auth/login",
            json={
                "email": "alice.patient@example.com",
                "password": "StrongPass123!",
                "expected_role": "physiotherapist",
            },
        )
        assert wrong_portal.status_code == 403

        # 5. Valid logins work & /auth/me resolves profile
        login_p1 = client.post(
            "/api/v1/auth/login",
            json={
                "email": "alice.patient@example.com",
                "password": "StrongPass123!",
                "expected_role": "patient",
            },
        )
        assert login_p1.status_code == 200
        tok_p1_fresh = login_p1.json()["access_token"]

        login_pt1 = client.post(
            "/api/v1/auth/login",
            json={
                "email": "pt1@clinic.dev",
                "password": "PhysioStrong123!",
                "expected_role": "physiotherapist",
            },
        )
        assert login_pt1.status_code == 200
        tok_pt1 = login_pt1.json()["access_token"]

        me_pt = client.get("/api/v1/auth/me", headers=_hdrs(tok_pt1))
        assert me_pt.status_code == 200
        assert me_pt.json()["role"] == "physiotherapist"
        assert me_pt.json()["display_name"] == "Dr. Maya Lin"

        # 6. Cross-patient & unassigned-patient RBAC enforcement
        assert client.get(f"/api/v1/patients/{pat2.id}", headers=_hdrs(tok_p1_fresh)).status_code == 403
        assert client.get(f"/api/v1/patients/{pat1_id}", headers=_hdrs(tok_pt1)).status_code == 403
        assert client.get(f"/api/v1/patients/{pat2.id}", headers=_hdrs(tok_pt1)).status_code == 200

        # 7. Forgot-password is non-enumerating
        fp1 = client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "alice.patient@example.com", "role": "patient"},
        )
        fp2 = client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "nonexistent@example.com", "role": "patient"},
        )
        assert fp1.status_code == 200 and fp2.status_code == 200
        assert fp1.json()["message"] == fp2.json()["message"]

        # 8. Logout revokes Bearer token immediately
        out = client.post("/api/v1/auth/logout", headers=_hdrs(tok_p1_fresh))
        assert out.status_code == 200
        assert client.get(f"/api/v1/patients/{pat1_id}", headers=_hdrs(tok_p1_fresh)).status_code == 401
        # Earlier token token_p1 has distinct jti so verify expiration rejects too
        expired, _ = create_access_token(role="patient", actor_id=acct.patient_id, ttl_minutes=-1)
        assert client.get("/api/v1/auth/me", headers=_hdrs(expired)).status_code == 401
        assert token_p1 != tok_p1_fresh
    finally:
        get_settings.cache_clear()
