from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(tags=["系统"])
settings = get_settings()


@router.get("/health", summary="健康检查")
def health_check(db: Session = Depends(get_db)) -> dict:
    """检查后端与数据库连接是否正常，供前端首页与部署检查使用。"""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="数据库连接失败") from exc
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "database": "ok",
        "server_time": datetime.now().isoformat(timespec="seconds"),
    }
