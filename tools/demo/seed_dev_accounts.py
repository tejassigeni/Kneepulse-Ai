"""Development-only CLI to provision demo Patient & Physiotherapist accounts and exercise plans.

Never import or invoke this in production. Passwords default only in APP_ENV=development
and can be overridden via environment variables or CLI arguments.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import select

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def seed_dev_accounts(
    *,
    patient_email: str,
    patient_password: str,
    physio_email: str,
    physio_password: str,
    reset_password: bool = False,
) -> dict:
    from app.core.config import get_settings
    from app.core.passwords import hash_password
    from app.db.models import (
        ExercisePlan,
        Patient,
        PatientPhysiotherapistAssignment,
        Physiotherapist,
        UserAccount,
    )
    from app.db.session import _session_factory
    from app.services.auth_service import AuthService

    settings = get_settings()
    if settings.app_env != "development":
        raise RuntimeError("seed_dev_accounts.py is restricted to APP_ENV=development.")

    with _session_factory()() as db:
        # 1. Ensure primary demo physiotherapist & patient exist
        pt = db.scalar(
            select(Physiotherapist).where(Physiotherapist.reference_code == "PT-DEMO-01")
        )
        if pt is None:
            pt = Physiotherapist(display_name="Dr. Maya Lin", reference_code="PT-DEMO-01")
            db.add(pt)
            db.flush()

        pat = db.scalar(select(Patient).where(Patient.patient_code == "PAT-DEMO-01"))
        if pat is None:
            pat = db.scalar(select(Patient).order_by(Patient.created_at.asc()))
        if pat is None:
            pat = Patient(patient_code="PAT-DEMO-01", display_name="Alice Walker")
            db.add(pat)
            db.flush()

        # 2. Ensure all existing patients are assigned to PT-DEMO-01 if unassigned
        all_patients = list(db.scalars(select(Patient)).all())
        for p in all_patients:
            existing_asgn = db.scalar(
                select(PatientPhysiotherapistAssignment).where(
                    PatientPhysiotherapistAssignment.patient_id == p.id,
                    PatientPhysiotherapistAssignment.physiotherapist_id == pt.id,
                )
            )
            if existing_asgn is None:
                db.add(
                    PatientPhysiotherapistAssignment(
                        patient_id=p.id,
                        physiotherapist_id=pt.id,
                        status="active",
                    )
                )

        # 3. Ensure at least one active ExercisePlan exists for primary demo patient
        existing_plan = db.scalar(
            select(ExercisePlan).where(
                ExercisePlan.patient_id == pat.id,
                ExercisePlan.status == "active",
            )
        )
        if existing_plan is None:
            db.add(
                ExercisePlan(
                    patient_id=pat.id,
                    physiotherapist_id=pt.id,
                    title="Seated Knee Flexion & Extension — Phase 1 Mobility",
                    exercise_type="seated_knee_flexion_extension",
                    affected_limb="right",
                    instructions=(
                        "Sit upright with thigh supported cleanly on the chair edge. "
                        "Slowly extend the knee toward full straightening, pause briefly without "
                        "locking, then smoothly return to seated flexion. Stop if sharp discomfort occurs."
                    ),
                    target_repetitions=6,
                    target_rom_deg=75.0,
                    target_max_flexion_deg=90.0,
                    target_min_extension_deg=15.0,
                    target_rep_duration_s=3.5,
                    target_sessions_per_week=5,
                    clinician_notes="Clinician-configured Phase 1 mobility target.",
                    status="active",
                )
            )

        db.commit()

        # 4. Provision separate UserAccount auth identities
        auth_svc = AuthService(db)
        pat_acct = auth_svc.provision_account_for_existing_actor(
            email=patient_email,
            password=patient_password,
            role="patient",
            actor_id=pat.id,
        )
        pt_acct = auth_svc.provision_account_for_existing_actor(
            email=physio_email,
            password=physio_password,
            role="physiotherapist",
            actor_id=pt.id,
        )

        if reset_password:
            for acct, raw_pw in ((pat_acct, patient_password), (pt_acct, physio_password)):
                row = db.get(UserAccount, acct.id)
                if row is not None:
                    row.password_hash = hash_password(raw_pw)
            db.commit()

        return {
            "patient": {
                "email": pat_acct.email,
                "patient_id": str(pat.id),
                "patient_code": pat.patient_code,
            },
            "physiotherapist": {
                "email": pt_acct.email,
                "physiotherapist_id": str(pt.id),
                "reference_code": pt.reference_code,
            },
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed development auth accounts (dev-only)")
    parser.add_argument(
        "--patient-email",
        default=os.environ.get("KNEEPULSE_DEV_PATIENT_EMAIL", "patient@kneepulse.dev"),
    )
    parser.add_argument(
        "--patient-password",
        default=os.environ.get("KNEEPULSE_DEV_PATIENT_PASSWORD", "PatientDemo123!"),
    )
    parser.add_argument(
        "--physio-email",
        default=os.environ.get("KNEEPULSE_DEV_PHYSIO_EMAIL", "physio@kneepulse.dev"),
    )
    parser.add_argument(
        "--physio-password",
        default=os.environ.get("KNEEPULSE_DEV_PHYSIO_PASSWORD", "PhysioDemo123!"),
    )
    parser.add_argument("--reset-password", action="store_true")
    args = parser.parse_args()

    info = seed_dev_accounts(
        patient_email=args.patient_email,
        patient_password=args.patient_password,
        physio_email=args.physio_email,
        physio_password=args.physio_password,
        reset_password=args.reset_password,
    )
    print("Development accounts ready (password hashes stored via Argon2id):")
    print(f"  Patient login:         {info['patient']['email']} (code={info['patient']['patient_code']})")
    print(f"  Physiotherapist login: {info['physiotherapist']['email']} (ref={info['physiotherapist']['reference_code']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
