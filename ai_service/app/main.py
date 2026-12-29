from __future__ import annotations

import threading

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.detectors.pipeline import DetectionPipeline
from app.monitoring import (
    MonitorStartRequest,
    MonitorStartResponse,
    monitor_manager,
)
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


@app.post("/monitor/start", response_model=MonitorStartResponse, tags=["监控"], summary="开始实时监控")
def monitor_start(payload: MonitorStartRequest) -> MonitorStartResponse:
    try:
        session = monitor_manager.start(payload, pipeline=get_pipeline())
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return MonitorStartResponse(
        status="started",
        camera_id=session.camera_id,
        stream_path=f"/monitor/stream/{session.camera_id}",
        events_path=f"/monitor/events/{session.camera_id}",
        status_path=f"/monitor/status/{session.camera_id}",
        snapshot_path=f"/monitor/snapshot/{session.camera_id}",
    )


@app.get("/monitor/stream/{camera_id}", tags=["监控"], summary="MJPEG 实时画面")
def monitor_stream(camera_id: int) -> StreamingResponse:
    session = monitor_manager.get(camera_id)
    if session is None:
        raise HTTPException(status_code=404, detail="监控会话不存在")

    def frame_stream():
        last_version = -1
        while True:
            version, jpeg = session.wait_for_frame(last_version, timeout=2.0)
            if jpeg is None:
                if not session.running:
                    break
                continue
            last_version = version
            yield (
                b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                + str(len(jpeg)).encode("ascii")
                + b"\r\n\r\n"
                + jpeg
                + b"\r\n"
            )

    return StreamingResponse(
        frame_stream(), media_type="multipart/x-mixed-replace; boundary=frame"
    )


@app.get("/monitor/snapshot/{camera_id}", tags=["监控"], summary="监控快照")
def monitor_snapshot(camera_id: int) -> Response:
    session = monitor_manager.get(camera_id)
    if session is None:
        raise HTTPException(status_code=404, detail="监控会话不存在")
    jpeg = session.snapshot()
    if jpeg is None:
        raise HTTPException(status_code=404, detail="尚无监控画面，请稍候")
    return Response(
        content=jpeg,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/monitor/status/{camera_id}", tags=["监控"], summary="监控状态")
def monitor_status(camera_id: int) -> dict:
    session = monitor_manager.get(camera_id)
    if session is None:
        return {
            "exists": False,
            "camera_id": camera_id,
            "running": False,
            "frame_count": 0,
            "event_count": 0,
            "events": [],
        }
    return session.status()


@app.get("/monitor/events/{camera_id}", tags=["监控"], summary="监控违规事件")
def monitor_events(camera_id: int) -> dict:
    session = monitor_manager.get(camera_id)
    if session is None:
        return {
            "exists": False,
            "camera_id": camera_id,
            "running": False,
            "event_count": 0,
            "events": [],
        }
    return {
        "exists": True,
        "camera_id": camera_id,
        "running": session.running,
        "event_count": session.event_count(),
        "events": session.events(),
    }


@app.post("/monitor/stop/{camera_id}", tags=["监控"], summary="停止实时监控")
def monitor_stop(camera_id: int) -> dict:
    stopped = monitor_manager.stop(camera_id)
    return {
        "status": "stopped" if stopped else "not_found",
        "camera_id": camera_id,
    }
