from fastapi import APIRouter

from app.api.routes import (
    analytics,
    assignments,
    auth,
    devices,
    health,
    live,
    patients,
    physiotherapists,
    plans,
    reports,
    samples,
    sessions,
    symptoms,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(patients.router)
api_router.include_router(physiotherapists.router)
api_router.include_router(assignments.router)
api_router.include_router(plans.router)
api_router.include_router(devices.router)
api_router.include_router(sessions.router)
api_router.include_router(samples.router)
api_router.include_router(analytics.router)
api_router.include_router(reports.router)
api_router.include_router(symptoms.router)
api_router.include_router(live.router)
