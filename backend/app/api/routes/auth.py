"""Role-based authentication endpoints (Argon2id accounts, login, registration, logout, recovery)."""

from fastapi import APIRouter, status

from app.core.config import get_settings
from app.core.exceptions import AuthorizationError, ValidationDomainError
from app.core.security import CurrentPrincipal, create_access_token
from app.db.session import DbSession
from app.schemas.auth import (
    AuthSessionResponse,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LogoutResponse,
    PatientRegisterRequest,
    PrincipalRead,
    TokenRequest,
    TokenResponse,
)
from app.services.auth_service import AuthService
from app.services.patient_service import PatientService
from app.services.physiotherapist_service import PhysiotherapistService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register/patient",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new patient account (public self-registration is patient-only)",
)
def register_patient(payload: PatientRegisterRequest, db: DbSession) -> AuthSessionResponse:
    return AuthService(db).register_patient(payload)


@router.post("/login", response_model=AuthSessionResponse, summary="Email + password sign-in")
def login(payload: LoginRequest, db: DbSession) -> AuthSessionResponse:
    return AuthService(db).login(payload)


@router.post("/logout", response_model=LogoutResponse, summary="Revoke current Bearer token")
def logout(principal: CurrentPrincipal, db: DbSession) -> LogoutResponse:
    AuthService(db).logout(principal)
    return LogoutResponse()


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    summary="Non-enumerating password reset request",
)
def forgot_password(payload: ForgotPasswordRequest, db: DbSession) -> ForgotPasswordResponse:
    return AuthService(db).request_password_reset(payload)


@router.post("/token", response_model=TokenResponse, summary="Development-only scoped token issuer")
def issue_dev_token(payload: TokenRequest, db: DbSession) -> TokenResponse:
    """Issue a scoped development Bearer token (disabled outside APP_ENV=development)."""
    settings = get_settings()
    if settings.app_env != "development":
        raise AuthorizationError("Development token endpoint is disabled outside development.")

    if payload.role in ("patient", "physiotherapist") and payload.actor_id is None:
        raise ValidationDomainError(f"Role '{payload.role}' requires a valid actor_id.")

    if payload.role == "patient" and payload.actor_id is not None:
        PatientService(db).get_patient(payload.actor_id)
    elif payload.role == "physiotherapist" and payload.actor_id is not None:
        PhysiotherapistService(db).get_physiotherapist(payload.actor_id)

    token, expires_in = create_access_token(role=payload.role, actor_id=payload.actor_id)
    return TokenResponse(
        access_token=token,
        role=payload.role,
        actor_id=payload.actor_id,
        expires_in_seconds=expires_in,
    )


@router.get("/me", response_model=PrincipalRead, summary="Inspect current authenticated principal")
def read_current_principal(principal: CurrentPrincipal, db: DbSession) -> PrincipalRead:
    email, display_name = AuthService(db).resolve_principal_profile(principal)
    return PrincipalRead(
        role=principal.role,
        actor_id=principal.actor_id,
        user_id=principal.user_id,
        email=email,
        display_name=display_name,
        subject=principal.subject,
        auth_enforced=get_settings().auth_enforce,
    )
