"""Development token issuance and principal inspection routes (Phase 7 RBAC)."""

import uuid

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.exceptions import ValidationDomainError
from app.core.security import CurrentPrincipal, Role, create_access_token
from app.db.session import DbSession
from app.services.patient_service import PatientService
from app.services.physiotherapist_service import PhysiotherapistService

router = APIRouter(prefix="/auth", tags=["auth"])


class TokenRequest(BaseModel):
    role: Role
    actor_id: uuid.UUID | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Role
    actor_id: uuid.UUID | None
    expires_in_seconds: int


class PrincipalRead(BaseModel):
    role: Role
    actor_id: uuid.UUID | None
    subject: str
    auth_enforced: bool


@router.post("/token", response_model=TokenResponse)
def issue_dev_token(payload: TokenRequest, db: DbSession) -> TokenResponse:
    """Issue a scoped development Bearer token (replace with OIDC/IdP before real PHI)."""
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


@router.get("/me", response_model=PrincipalRead)
def read_current_principal(principal: CurrentPrincipal) -> PrincipalRead:
    return PrincipalRead(
        role=principal.role,
        actor_id=principal.actor_id,
        subject=principal.subject,
        auth_enforced=get_settings().auth_enforce,
    )
