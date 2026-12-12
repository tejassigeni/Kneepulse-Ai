"""Physiotherapist business logic."""

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.db.models import Physiotherapist
from app.repositories.physiotherapist_repo import PhysiotherapistRepository
from app.schemas.physiotherapist import PhysiotherapistCreate


class PhysiotherapistService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = PhysiotherapistRepository(db)

    def create_physiotherapist(self, payload: PhysiotherapistCreate) -> Physiotherapist:
        if (
            payload.reference_code is not None
            and self.repo.get_by_reference_code(payload.reference_code) is not None
        ):
            raise ConflictError(
                f"Physiotherapist reference code '{payload.reference_code}' already exists."
            )
        physio = Physiotherapist(
            display_name=payload.display_name,
            reference_code=payload.reference_code,
        )
        self.repo.add(physio)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Physiotherapist reference code already exists.") from exc
        self.db.refresh(physio)
        return physio

    def get_physiotherapist(self, physio_id: uuid.UUID) -> Physiotherapist:
        physio = self.repo.get_by_id(physio_id)
        if physio is None:
            raise NotFoundError(f"Physiotherapist '{physio_id}' not found.")
        return physio

    def list_physiotherapists(self, *, limit: int, offset: int) -> tuple[list[Physiotherapist], int]:
        return self.repo.list_paginated(limit=limit, offset=offset)
