from fastapi import APIRouter

from app.api.v1 import auth, cameras, health, labs, rules, users

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(labs.router)
api_router.include_router(cameras.router)
api_router.include_router(rules.router)
