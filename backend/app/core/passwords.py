"""Argon2id password hashing and validation utilities."""

from __future__ import annotations

import re

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.exceptions import ValidationDomainError

# OWASP-aligned Argon2id parameters with interactive local responsiveness.
_HASHER = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)

_HAS_LETTER = re.compile(r"[A-Za-z]")
_HAS_DIGIT = re.compile(r"\d")


def validate_password_strength(password: str) -> None:
    """Enforce baseline password policy before hashing."""
    if len(password) < 8 or len(password) > 128:
        raise ValidationDomainError("Password must be between 8 and 128 characters long.")
    if not _HAS_LETTER.search(password) or not _HAS_DIGIT.search(password):
        raise ValidationDomainError(
            "Password must include at least one letter and one number."
        )


def hash_password(password: str) -> str:
    """Validate and hash password using Argon2id."""
    validate_password_strength(password)
    return _HASHER.hash(password)


def verify_password(password_hash: str, plain_password: str) -> bool:
    """Constant-time Argon2id verification."""
    try:
        return bool(_HASHER.verify(password_hash, plain_password))
    except (VerifyMismatchError, InvalidHashError):
        return False
