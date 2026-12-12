from datetime import UTC, datetime

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import __version__
from app.core.config import get_settings
from app.db.session import DbSession
from app.services.health_service import check_database

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    timestamp: datetime


class ReadinessResponse(BaseModel):
    status: str
    database: dict


@router.get("/health", response_model=HealthResponse, summary="Liveness probe")
def health() -> HealthResponse:
    s = get_settings()
    return HealthResponse(
        status="ok",
        service=s.app_name,
        version=__version__,
        environment=s.app_env,
        timestamp=datetime.now(UTC),
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Readiness probe (checks database connectivity)",
    responses={503: {"model": ReadinessResponse}},
)
def readiness(db: DbSession):
    status = check_database(db)
    body = ReadinessResponse(
        status="ready" if status.ok else "unavailable",
        database={
            "ok": status.ok,
            "dialect": status.dialect,
            "latency_ms": status.latency_ms,
            "error": status.error,
        },
    )
    if not status.ok:
        return JSONResponse(status_code=503, content=body.model_dump())
    return body
