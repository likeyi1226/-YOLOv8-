from __future__ import annotations

import threading

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.detectors.pipeline import DetectionPipeline
from app.schemas import FrameResult, HealthResponse

settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="PPE 防护装备检测 + 人员检测（COCO）推理服务",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

_pipeline: DetectionPipeline | None = None
_pipeline_lock = threading.Lock()


def get_pipeline() -> DetectionPipeline:
    global _pipeline
    if _pipeline is None:
        with _pipeline_lock:
            if _pipeline is None:
                _pipeline = DetectionPipeline(settings)
    return _pipeline


@app.get("/", tags=["系统"], summary="服务入口")
def root() -> dict:
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health", response_model=HealthResponse, tags=["系统"], summary="健康检查")
def health() -> HealthResponse:
    return get_pipeline().health()


@app.post("/detect/image", response_model=FrameResult, tags=["检测"], summary="图片检测")
async def detect_image(
    file: UploadFile = File(...),
    conf_ppe: float | None = Form(None, ge=0.05, le=1.0),
    conf_person: float | None = Form(None, ge=0.05, le=1.0),
    include_ppe: bool = Form(True),
    include_person: bool = Form(True),
) -> FrameResult:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传文件为空")
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="图片不能超过 20MB")
    image = cv2.imdecode(np.frombuffer(content, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(status_code=400, detail="无法解析图片，请上传 jpg/png 等格式")
    try:
        return await run_in_threadpool(
            get_pipeline().detect_frame,
            image,
            conf_ppe=conf_ppe,
            conf_person=conf_person,
            include_ppe=include_ppe,
            include_person=include_person,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"检测失败: {exc}") from exc
