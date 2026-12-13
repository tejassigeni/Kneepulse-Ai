"""Data access repository for UserAccounts and RevokedTokens."""

import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import RevokedToken, UserAccount, utc_now


class AuthRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_email(self, email: str) -> UserAccount | None:
        normalized = email.strip().lower()
        return self.db.scalar(select(UserAccount).where(UserAccount.email == normalized))

    def get_by_id(self, user_id: uuid.UUID) -> UserAccount | None:
        return self.db.get(UserAccount, user_id)

    def get_by_actor(self, role: str, actor_id: uuid.UUID) -> UserAccount | None:
        if role == "patient":
            return self.db.scalar(select(UserAccount).where(UserAccount.patient_id == actor_id))
        if role == "physiotherapist":
            return self.db.scalar(
                select(UserAccount).where(UserAccount.physiotherapist_id == actor_id)
            )
        return None

    def add_account(self, account: UserAccount) -> UserAccount:
        self.db.add(account)
        self.db.flush()
        return account

    def is_token_revoked(self, jti: str) -> bool:
        return self.db.get(RevokedToken, jti) is not None

    def revoke_token(self, jti: str, expires_at: datetime) -> None:
        now = utc_now()
        # Opportunistically clean expired revocations to keep table compact.
        self.db.execute(delete(RevokedToken).where(RevokedToken.expires_at < now))
        if self.db.get(RevokedToken, jti) is None:
            self.db.add(RevokedToken(jti=jti, revoked_at=now, expires_at=expires_at))
        self.db.flush()
