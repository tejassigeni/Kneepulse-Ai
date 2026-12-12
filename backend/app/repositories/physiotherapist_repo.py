"""Physiotherapist repository."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Physiotherapist


class PhysiotherapistRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, physio: Physiotherapist) -> Physiotherapist:
        self.db.add(physio)
        return physio

    def get_by_id(self, physio_id: uuid.UUID) -> Physiotherapist | None:
        return self.db.get(Physiotherapist, physio_id)

    def get_by_reference_code(self, reference_code: str) -> Physiotherapist | None:
        stmt = select(Physiotherapist).where(Physiotherapist.reference_code == reference_code)
        return self.db.scalar(stmt)

    def list_paginated(self, *, limit: int, offset: int) -> tuple[list[Physiotherapist], int]:
        total = self.db.scalar(select(func.count()).select_from(Physiotherapist)) or 0
        stmt = (
            select(Physiotherapist)
            .order_by(Physiotherapist.created_at.desc(), Physiotherapist.display_name.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self.db.scalars(stmt).all())
        return items, total
