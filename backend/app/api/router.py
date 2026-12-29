from fastapi import APIRouter

from app.api.v1 import (
    access_registrations,
    auth,
    cameras,
    health,
    internal,
    labs,
    notifications,
    points,
    rectifications,
    reports,
    rules,
    users,
    violations,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(labs.router)
api_router.include_router(cameras.router)
api_router.include_router(rules.router)
api_router.include_router(violations.router)
api_router.include_router(internal.router)
api_router.include_router(rectifications.router)
api_router.include_router(points.router)
api_router.include_router(access_registrations.router)
api_router.include_router(notifications.router)
api_router.include_router(reports.router)
