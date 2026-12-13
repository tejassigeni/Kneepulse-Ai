"""Rehabilitation session repository."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import RehabilitationSession


class SessionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, session_obj: RehabilitationSession) -> RehabilitationSession:
        self.db.add(session_obj)
        return session_obj

    def get_by_id(self, session_id: uuid.UUID) -> RehabilitationSession | None:
        return self.db.get(RehabilitationSession, session_id)

    def list_paginated(
        self,
        *,
        limit: int,
        offset: int,
        patient_id: uuid.UUID | None = None,
        allowed_patient_ids: list[uuid.UUID] | None = None,
        status: str | None = None,
        data_source: str | None = None,
    ) -> tuple[list[RehabilitationSession], int]:
        base = select(RehabilitationSession)
        count_stmt = select(func.count()).select_from(RehabilitationSession)

        if allowed_patient_ids is not None:
            if not allowed_patient_ids:
                return [], 0
            base = base.where(RehabilitationSession.patient_id.in_(allowed_patient_ids))
            count_stmt = count_stmt.where(RehabilitationSession.patient_id.in_(allowed_patient_ids))
        if patient_id is not None:
            base = base.where(RehabilitationSession.patient_id == patient_id)
            count_stmt = count_stmt.where(RehabilitationSession.patient_id == patient_id)
        if status is not None:
            base = base.where(RehabilitationSession.status == status)
            count_stmt = count_stmt.where(RehabilitationSession.status == status)
        if data_source is not None:
            base = base.where(RehabilitationSession.data_source == data_source)
            count_stmt = count_stmt.where(RehabilitationSession.data_source == data_source)

        total = self.db.scalar(count_stmt) or 0
        stmt = (
            base.order_by(RehabilitationSession.started_at.desc(), RehabilitationSession.id.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self.db.scalars(stmt).all())
        return items, total
