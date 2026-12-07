from fastapi import APIRouter

from app.api.v1 import admin, assets, auth, intelligence, overview, reports, tasks, telemetry, twin, vision

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(overview.router)
api_router.include_router(assets.router)
api_router.include_router(vision.router)
api_router.include_router(telemetry.router)
api_router.include_router(tasks.router)
api_router.include_router(intelligence.router)
api_router.include_router(reports.router)
api_router.include_router(twin.router)
api_router.include_router(admin.router)
