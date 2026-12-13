"""Bearer token authentication and role-based access control (RBAC).

Uses HMAC-SHA256 signed JWT-style tokens (stdlib-only) for development and testing.
Replace token issuance with an external OIDC / identity provider before handling real PHI.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, AuthorizationError, NotFoundError
from app.db.models import RehabilitationSession
from app.repositories.assignment_repo import AssignmentRepository
from app.repositories.session_repo import SessionRepository

Role = Literal["patient", "physiotherapist", "admin"]
VALID_ROLES: tuple[Role, ...] = ("patient", "physiotherapist", "admin")


@dataclass(frozen=True)
class AuthPrincipal:
    role: Role
    actor_id: uuid.UUID | None
    subject: str
    is_dev_bypass: bool = False


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    pad = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + pad)


def create_access_token(
    *,
    role: Role,
    actor_id: uuid.UUID | None,
    ttl_minutes: int | None = None,
) -> tuple[str, int]:
    settings = get_settings()
    ttl_sec = (ttl_minutes or settings.auth_token_ttl_minutes) * 60
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    subject = f"{role}:{actor_id}" if actor_id else role
    payload = {
        "sub": subject,
        "role": role,
        "actor_id": str(actor_id) if actor_id else None,
        "iat": now,
        "exp": now + ttl_sec,
    }
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(
        settings.auth_secret_key.encode("utf-8"), signing_input, hashlib.sha256
    ).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}", ttl_sec


def decode_access_token(token: str) -> AuthPrincipal:
    settings = get_settings()
    parts = token.split(".")
    if len(parts) != 3:
        raise AuthenticationError("Invalid bearer token format.")
    h_b64, p_b64, s_b64 = parts
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    expected_sig = hmac.new(
        settings.auth_secret_key.encode("utf-8"), signing_input, hashlib.sha256
    ).digest()
    try:
        actual_sig = _b64url_decode(s_b64)
        payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
    except Exception as exc:
        raise AuthenticationError("Malformed bearer token.") from exc

    if not hmac.compare_digest(expected_sig, actual_sig):
        raise AuthenticationError("Invalid bearer token signature.")

    exp = payload.get("exp")
    if not isinstance(exp, int | float) or time.time() > float(exp):
        raise AuthenticationError("Bearer token has expired.")

    role = payload.get("role")
    if role not in VALID_ROLES:
        raise AuthenticationError("Token carries an unsupported role.")

    raw_actor = payload.get("actor_id")
    actor_uuid: uuid.UUID | None = None
    if raw_actor is not None:
        try:
            actor_uuid = uuid.UUID(str(raw_actor))
        except ValueError as exc:
            raise AuthenticationError("Token contains an invalid actor_id.") from exc

    if role in ("patient", "physiotherapist") and actor_uuid is None:
        raise AuthenticationError(f"Token for role '{role}' requires actor_id.")

    return AuthPrincipal(
        role=role,
        actor_id=actor_uuid,
        subject=str(payload.get("sub") or role),
        is_dev_bypass=False,
    )


def get_current_principal(request: Request) -> AuthPrincipal:
    settings = get_settings()
    auth_header = request.headers.get("authorization")
    if not auth_header:
        if settings.auth_enforce:
            raise AuthenticationError("Missing Authorization Bearer token.")
        return AuthPrincipal(role="admin", actor_id=None, subject="dev-bypass", is_dev_bypass=True)

    scheme, _, token = auth_header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise AuthenticationError("Authorization header must use Bearer scheme.")
    return decode_access_token(token.strip())


CurrentPrincipal = Annotated[AuthPrincipal, Depends(get_current_principal)]


def require_roles(principal: AuthPrincipal, allowed: tuple[Role, ...]) -> None:
    if principal.role not in allowed:
        raise AuthorizationError(
            f"Role '{principal.role}' is not permitted to perform this action."
        )


def assert_patient_access(
    db: Session,
    principal: AuthPrincipal,
    patient_id: uuid.UUID,
) -> None:
    if principal.role == "admin":
        return
    if principal.role == "patient":
        if principal.actor_id != patient_id:
            raise AuthorizationError("Patients may only access their own records.")
        return
    if principal.role == "physiotherapist":
        if principal.actor_id is None or not AssignmentRepository(db).has_active_assignment(
            patient_id, principal.actor_id
        ):
            raise AuthorizationError("Physiotherapist is not actively assigned to this patient.")
        return
    raise AuthorizationError("Access denied.")


def assert_session_access(
    db: Session,
    principal: AuthPrincipal,
    session_id: uuid.UUID,
) -> RehabilitationSession:
    ses = SessionRepository(db).get_by_id(session_id)
    if ses is None:
        raise NotFoundError(f"Rehabilitation session '{session_id}' not found.")
    assert_patient_access(db, principal, ses.patient_id)
    return ses


def assert_physiotherapist_access(
    principal: AuthPrincipal,
    physiotherapist_id: uuid.UUID,
) -> None:
    if principal.role == "admin":
        return
    if principal.role == "physiotherapist" and principal.actor_id == physiotherapist_id:
        return
    raise AuthorizationError("Not permitted to access this physiotherapist caseload.")
