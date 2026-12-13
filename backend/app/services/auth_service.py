"""Business logic for Argon2id user accounts, login, registration, logout, and recovery."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    ValidationDomainError,
)
from app.core.passwords import hash_password, verify_password
from app.core.security import AuthPrincipal, Role, create_access_token
from app.db.models import Patient, Physiotherapist, UserAccount, utc_now
from app.repositories.auth_repo import AuthRepository
from app.repositories.patient_repo import PatientRepository
from app.repositories.physiotherapist_repo import PhysiotherapistRepository
from app.schemas.auth import (
    AuthSessionResponse,
    AuthUserRead,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    PatientRegisterRequest,
)


class AuthService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.auth_repo = AuthRepository(db)
        self.patient_repo = PatientRepository(db)
        self.physio_repo = PhysiotherapistRepository(db)

    def _resolve_display_name(self, acct: UserAccount) -> str:
        if acct.role == "patient" and acct.patient_id is not None:
            p = self.patient_repo.get_by_id(acct.patient_id)
            if p is not None:
                return p.display_name
        if acct.role == "physiotherapist" and acct.physiotherapist_id is not None:
            pt = self.physio_repo.get_by_id(acct.physiotherapist_id)
            if pt is not None:
                return pt.display_name
        return "Administrator"

    def _actor_id_for(self, acct: UserAccount) -> uuid.UUID | None:
        if acct.role == "patient":
            return acct.patient_id
        if acct.role == "physiotherapist":
            return acct.physiotherapist_id
        return None

    def register_patient(self, payload: PatientRegisterRequest) -> AuthSessionResponse:
        if self.auth_repo.get_by_email(payload.email) is not None:
            raise ConflictError("An account with this email address already exists.")

        pw_hash = hash_password(payload.password)
        patient_code = f"PAT-{uuid.uuid4().hex[:8].upper()}"
        while self.patient_repo.get_by_code(patient_code) is not None:
            patient_code = f"PAT-{uuid.uuid4().hex[:8].upper()}"

        patient = Patient(patient_code=patient_code, display_name=payload.display_name)
        self.patient_repo.add(patient)
        self.db.flush()

        acct = UserAccount(
            email=payload.email,
            password_hash=pw_hash,
            role="patient",
            patient_id=patient.id,
            is_active=True,
            last_login_at=utc_now(),
        )
        self.auth_repo.add_account(acct)
        self.db.commit()
        self.db.refresh(acct)

        token, expires_in = create_access_token(
            role="patient",
            actor_id=patient.id,
            user_id=acct.id,
            email=acct.email,
        )
        return AuthSessionResponse(
            access_token=token,
            expires_in_seconds=expires_in,
            user=AuthUserRead(
                user_id=acct.id,
                email=acct.email,
                role="patient",
                actor_id=patient.id,
                display_name=patient.display_name,
            ),
        )

    def provision_account_for_existing_actor(
        self,
        *,
        email: str,
        password: str,
        role: Role,
        actor_id: uuid.UUID | None,
    ) -> UserAccount:
        """Internal/CLI helper linking a separate UserAccount to an existing Patient/Physiotherapist."""
        normalized_email = email.strip().lower()
        existing = self.auth_repo.get_by_email(normalized_email)
        if existing is not None:
            return existing

        if role == "patient":
            if actor_id is None or self.patient_repo.get_by_id(actor_id) is None:
                raise ValidationDomainError("Valid patient_id required for patient account.")
            by_actor = self.auth_repo.get_by_actor("patient", actor_id)
            if by_actor is not None:
                return by_actor
        elif role == "physiotherapist":
            if actor_id is None or self.physio_repo.get_by_id(actor_id) is None:
                raise ValidationDomainError(
                    "Valid physiotherapist_id required for physiotherapist account."
                )
            by_actor = self.auth_repo.get_by_actor("physiotherapist", actor_id)
            if by_actor is not None:
                return by_actor

        acct = UserAccount(
            email=normalized_email,
            password_hash=hash_password(password),
            role=role,
            patient_id=actor_id if role == "patient" else None,
            physiotherapist_id=actor_id if role == "physiotherapist" else None,
            is_active=True,
        )
        self.auth_repo.add_account(acct)
        self.db.commit()
        self.db.refresh(acct)
        return acct

    def login(self, payload: LoginRequest) -> AuthSessionResponse:
        acct = self.auth_repo.get_by_email(payload.email)
        if acct is None or not acct.is_active or not verify_password(acct.password_hash, payload.password):
            raise AuthenticationError("Invalid email or password.")

        if payload.expected_role is not None and acct.role != payload.expected_role:
            portal_label = (
                "Physiotherapist Portal"
                if payload.expected_role == "physiotherapist"
                else "Patient Portal"
            )
            raise AuthorizationError(
                f"This account cannot sign into the {portal_label} (account role: {acct.role})."
            )

        acct.last_login_at = utc_now()
        self.db.commit()

        actor_id = self._actor_id_for(acct)
        display_name = self._resolve_display_name(acct)
        role: Role = acct.role  # type: ignore[assignment]
        token, expires_in = create_access_token(
            role=role,
            actor_id=actor_id,
            user_id=acct.id,
            email=acct.email,
        )
        return AuthSessionResponse(
            access_token=token,
            expires_in_seconds=expires_in,
            user=AuthUserRead(
                user_id=acct.id,
                email=acct.email,
                role=role,
                actor_id=actor_id,
                display_name=display_name,
            ),
        )

    def logout(self, principal: AuthPrincipal) -> None:
        if principal.jti and principal.exp_ts is not None:
            exp_dt = datetime.fromtimestamp(principal.exp_ts, tz=UTC)
            self.auth_repo.revoke_token(principal.jti, exp_dt)
            self.db.commit()

    def request_password_reset(self, payload: ForgotPasswordRequest) -> ForgotPasswordResponse:
        # Uniform response regardless of whether account exists to prevent email enumeration.
        settings = get_settings()
        dev_note = None
        if settings.app_env == "development":
            if payload.role == "physiotherapist":
                dev_note = (
                    "Development environment: email delivery is disabled. Reset clinician credentials "
                    "using tools/demo/seed_dev_accounts.py or contact the clinic administrator."
                )
            else:
                dev_note = (
                    "Development environment: email delivery is disabled. Use "
                    "tools/demo/seed_dev_accounts.py --reset-password to reset local accounts."
                )
        return ForgotPasswordResponse(
            status="accepted",
            message=(
                "If an account matching that email exists, password reset instructions have been issued."
            ),
            development_note=dev_note,
        )

    def resolve_principal_profile(self, principal: AuthPrincipal) -> tuple[str | None, str | None]:
        email = principal.email
        display_name: str | None = None
        if principal.role == "patient" and principal.actor_id is not None:
            p: Patient | None = self.patient_repo.get_by_id(principal.actor_id)
            if p is not None:
                display_name = p.display_name
        elif principal.role == "physiotherapist" and principal.actor_id is not None:
            pt: Physiotherapist | None = self.physio_repo.get_by_id(principal.actor_id)
            if pt is not None:
                display_name = pt.display_name
        elif principal.role == "admin":
            display_name = "Administrator"
        return email, display_name
