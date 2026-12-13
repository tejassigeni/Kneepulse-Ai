"""Rehabilitation session business logic."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.db.models import RehabilitationSession, utc_now
from app.repositories.device_repo import DeviceRepository
from app.repositories.patient_repo import PatientRepository
from app.repositories.plan_repo import ExercisePlanRepository
from app.repositories.session_repo import SessionRepository
from app.schemas.session import SessionCreate, SessionUpdate


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


class SessionService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = SessionRepository(db)
        self.patient_repo = PatientRepository(db)
        self.device_repo = DeviceRepository(db)
        self.plan_repo = ExercisePlanRepository(db)

    def create_session(self, payload: SessionCreate) -> RehabilitationSession:
        if self.patient_repo.get_by_id(payload.patient_id) is None:
            raise NotFoundError(f"Patient '{payload.patient_id}' not found.")
        if payload.device_id is not None:
            device = self.device_repo.get_by_id(payload.device_id)
            if device is None:
                raise NotFoundError(f"Device '{payload.device_id}' not found.")
            if device.status == "retired":
                raise ConflictError(f"Device '{payload.device_id}' is retired.")
        if payload.exercise_plan_id is not None:
            plan = self.plan_repo.get_by_id(payload.exercise_plan_id)
            if plan is None:
                raise NotFoundError(f"Exercise plan '{payload.exercise_plan_id}' not found.")
            if plan.patient_id != payload.patient_id:
                raise ConflictError(
                    "Exercise plan does not belong to the specified patient."
                )

        session_obj = RehabilitationSession(
            patient_id=payload.patient_id,
            device_id=payload.device_id,
            exercise_plan_id=payload.exercise_plan_id,
            exercise_type=payload.exercise_type,
            affected_limb=payload.affected_limb,
            started_at=payload.started_at or utc_now(),
            data_source=payload.data_source,
            status="active",
            notes=payload.notes,
        )
        self.repo.add(session_obj)
        self.db.commit()
        self.db.refresh(session_obj)
        return session_obj

    def get_session(self, session_id: uuid.UUID) -> RehabilitationSession:
        session_obj = self.repo.get_by_id(session_id)
        if session_obj is None:
            raise NotFoundError(f"Rehabilitation session '{session_id}' not found.")
        return session_obj

    def list_sessions(
        self,
        *,
        limit: int,
        offset: int,
        patient_id: uuid.UUID | None = None,
        allowed_patient_ids: list[uuid.UUID] | None = None,
        status: str | None = None,
        data_source: str | None = None,
    ) -> tuple[list[RehabilitationSession], int]:
        return self.repo.list_paginated(
            limit=limit,
            offset=offset,
            patient_id=patient_id,
            allowed_patient_ids=allowed_patient_ids,
            status=status,
            data_source=data_source,
        )

    def list_patient_sessions(
        self, *, patient_id: uuid.UUID, limit: int, offset: int
    ) -> tuple[list[RehabilitationSession], int]:
        if self.patient_repo.get_by_id(patient_id) is None:
            raise NotFoundError(f"Patient '{patient_id}' not found.")
        return self.repo.list_paginated(limit=limit, offset=offset, patient_id=patient_id)

    def update_session(
        self, session_id: uuid.UUID, payload: SessionUpdate
    ) -> RehabilitationSession:
        session_obj = self.get_session(session_id)

        if payload.device_id is not None and payload.device_id != session_obj.device_id:
            if session_obj.status != "active":
                raise ConflictError("Cannot change device_id on a closed session.")
            if self.device_repo.get_by_id(payload.device_id) is None:
                raise NotFoundError(f"Device '{payload.device_id}' not found.")
            session_obj.device_id = payload.device_id

        if payload.status is not None and payload.status != session_obj.status:
            if session_obj.status != "active":
                raise ConflictError(
                    f"Cannot transition closed session from '{session_obj.status}' to '{payload.status}'."
                )
            session_obj.status = payload.status
            if payload.status in {"completed", "cancelled"} and payload.ended_at is None:
                session_obj.ended_at = utc_now()

        if payload.ended_at is not None:
            if _as_utc(payload.ended_at) < _as_utc(session_obj.started_at):
                raise ValidationDomainError("Session ended_at cannot be earlier than started_at.")
            session_obj.ended_at = payload.ended_at

        if payload.notes is not None:
            session_obj.notes = payload.notes

        self.db.commit()
        self.db.refresh(session_obj)
        return session_obj
