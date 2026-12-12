"""Health / readiness business logic (kept out of the route layer)."""

import time
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass
class DatabaseStatus:
    ok: bool
    dialect: str
    latency_ms: float | None
    error: str | None = None


def check_database(db: Session) -> DatabaseStatus:
    dialect = db.get_bind().dialect.name
    start = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
        return DatabaseStatus(True, dialect, round((time.perf_counter() - start) * 1000, 2))
    except Exception as exc:  # noqa: BLE001 - report any connectivity failure
        return DatabaseStatus(False, dialect, None, type(exc).__name__)
