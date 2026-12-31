from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.core.config import get_settings, validate_runtime_settings


def create_app() -> FastAPI:
    settings = get_settings()
    validate_runtime_settings(settings)
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    (settings.storage_dir / "snapshots").mkdir(parents=True, exist_ok=True)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="基于 YOLOv8 的实验室安全行为智能监测系统后端接口",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    app.mount(
        "/media",
        StaticFiles(directory=str(settings.storage_dir)),
        name="media",
    )

    @app.get("/", tags=["系统"], summary="服务入口")
    def root() -> dict:
        return {
            "app": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": f"{settings.api_v1_prefix}/health",
        }

    return app


app = create_app()
