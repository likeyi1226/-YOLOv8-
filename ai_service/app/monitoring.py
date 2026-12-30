"""摄像头/视频实时监控会话：逐帧检测 + 规则引擎 + MJPEG 输出。"""
from __future__ import annotations

import json
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import AI_DIR, get_settings
from app.detectors.pipeline import DetectionPipeline
from app.rules.intrusion_rule import IntrusionRuleEngine
from app.rules.ppe_rule import PPERuleEngine, RuleConfig
from app.reporting import ViolationReporter
from app.rules.access_rule import AccessRuleEngine
from app.utils.annotate import annotate_frame, draw_danger_zone


_NETWORK_SOURCE_PREFIXES = (
    "rtsp://",
    "rtsps://",
    "http://",
    "https://",
    "file://",
)


def validate_monitor_source(source_type: str, stream_url: str) -> None:
    """启动会话前校验源类型和地址，避免本地文件误配 RTSP 时静默卡在重连。"""
    url = (stream_url or "").strip()
    if not url:
        raise ValueError("视频源地址不能为空")
    lowered = url.lower()
    if source_type == "rtsp":
        if not lowered.startswith(("rtsp://", "rtsps://")):
            raise ValueError(
                "源类型为 RTSP 时，视频源地址必须以 rtsp:// 或 rtsps:// 开头"
            )
        return
    if lowered.startswith(_NETWORK_SOURCE_PREFIXES):
        raise ValueError(
            "本地视频源必须是本地文件路径，不能填写网络地址；"
            "网络摄像头请将源类型改为 RTSP"
        )


class MonitorStartRequest(BaseModel):
    camera_id: int
    lab_id: int | None = None
    stream_url: str = Field(min_length=1)
    source_type: Literal["file", "rtsp"] = "file"
    loop: bool = True
    rule: dict[str, Any] = Field(default_factory=dict)
    check_access: bool = False


class MonitorStartResponse(BaseModel):
    status: str
    camera_id: int
    stream_path: str
    events_path: str
    status_path: str
    snapshot_path: str


class MonitorSession:
    def __init__(
        self,
        request: MonitorStartRequest,
        *,
        pipeline: DetectionPipeline | None = None,
        report_violations: bool | None = None,
    ) -> None:
        self.request = request
        self.camera_id = request.camera_id
        self.lab_id = request.lab_id
        self.stream_url = request.stream_url.strip()
        self.source_type = request.source_type
        self.loop = request.loop
        validate_monitor_source(self.source_type, self.stream_url)

        rule_payload = dict(request.rule or {})
        if "id" not in rule_payload and "rule_id" in rule_payload:
            rule_payload["id"] = rule_payload["rule_id"]
        rule_payload.setdefault("camera_id", self.camera_id)
        if self.lab_id is not None:
            rule_payload.setdefault("lab_id", self.lab_id)
        self.config = RuleConfig.from_backend_dict(rule_payload)
        self.pipeline = pipeline or DetectionPipeline()
        self.settings = getattr(self.pipeline, "settings", None) or get_settings()
        if report_violations is None:
            report_violations = self.settings.report_violations
        self.reporter = ViolationReporter(self.settings) if report_violations else None
        self._report_errors = 0
        self._last_report_error: str | None = None
        self.ppe_engine = PPERuleEngine(self.config)
        self.intrusion_engine = IntrusionRuleEngine(self.config)
        self.access_engine = (
            AccessRuleEngine(self.config) if request.check_access else None
        )
        self._access_allowed = True
        self._access_reason = ""
        self._access_error: str | None = None
        self._access_last_check = 0.0
        self._source = self._resolve_source()

        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._cond = threading.Condition()
        self._events_lock = threading.Lock()
        self._events: list[dict] = []
        self._latest_jpeg: bytes | None = None
        self._latest_raw_jpeg: bytes | None = None
        self._version = 0
        self._running = False
        self._started_at: float | None = None
        self._last_frame_at: float | None = None
        self._frame_count = 0
        self._fps = 0.0
        self._error: str | None = None

    def _resolve_source(self) -> str:
        if self.source_type == "rtsp":
            return self.stream_url
        path = Path(self.stream_url)
        candidates = (
            [path]
            if path.is_absolute()
            else [Path.cwd() / path, AI_DIR.parent / path, AI_DIR / path, path]
        )
        for candidate in candidates:
            if candidate.exists():
                return str(candidate)
        raise FileNotFoundError(
            f"视频源不存在: {self.stream_url}（已尝试 {AI_DIR.parent / path} 等路径）"
        )

    @property
    def running(self) -> bool:
        return self._running

    @property
    def error(self) -> str | None:
        return self._error

    @property
    def frame_count(self) -> int:
        return self._frame_count

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._error = None
        self._started_at = time.time()
        self._running = True
        self._thread = threading.Thread(
            target=self._run,
            name=f"monitor-camera-{self.camera_id}",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
        with self._cond:
            self._running = False
            self._cond.notify_all()

    def _run(self) -> None:
        try:
            if self.source_type == "rtsp":
                self._run_source(reconnect=True)
            else:
                self._run_source(reconnect=False)
        except Exception as exc:  # noqa: BLE001
            self._error = str(exc)
            with self._cond:
                self._running = False
                self._cond.notify_all()

    def _run_source(self, *, reconnect: bool) -> None:
        import cv2

        frame_index = 0
        while not self._stop_event.is_set():
            capture = cv2.VideoCapture(self._source)
            if not capture.isOpened():
                capture.release()
                if reconnect:
                    self._error = "RTSP 视频源连接失败，请检查地址、网络和摄像头状态"
                    self._stop_event.wait(2.0)
                    continue
                raise RuntimeError(f"无法打开视频源: {self._source}")
            fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
            self._fps = min(max(fps, 1.0), 30.0) if fps else (15.0 if reconnect else 10.0)
            interval = 1.0 / self._fps
            try:
                while not self._stop_event.is_set():
                    started = time.perf_counter()
                    ok, frame = capture.read()
                    if not ok:
                        if reconnect:
                            self._error = "RTSP 视频流中断，正在尝试重连"
                            break
                        if not self.loop:
                            return
                        capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        ok, frame = capture.read()
                        if not ok:
                            return
                    self._process_frame(frame, frame_index)
                    frame_index += 1
                    remaining = interval - (time.perf_counter() - started)
                    if remaining > 0:
                        self._stop_event.wait(remaining)
            finally:
                capture.release()
            if not reconnect:
                return
            if not self._stop_event.is_set():
                self._stop_event.wait(1.0)

    def _process_frame(self, frame, frame_index: int) -> None:
        import cv2

        if (
            self.access_engine is not None
            and time.time() - self._access_last_check >= 1.0
        ):
            self._refresh_access_status()
            self._access_last_check = time.time()
        raw_ok, raw_buffer = cv2.imencode(
            ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80]
        )
        result = self.pipeline.detect_frame(frame)
        annotated = draw_danger_zone(frame, self.config.danger_zone_json)
        annotated = annotate_frame(annotated, result.detections)

        timestamp = (
            time.time() - self._started_at if self._started_at is not None else 0.0
        )
        new_events = []
        new_events.extend(
            self.ppe_engine.process_frame(
                result, frame_index=frame_index, timestamp=timestamp
            )
        )
        new_events.extend(
            self.intrusion_engine.process_frame(
                result, frame_index=frame_index, timestamp=timestamp
            )
        )
        if self.access_engine is not None:
            new_events.extend(
                self.access_engine.process_frame(
                    result, frame_index=frame_index, timestamp=timestamp
                )
            )
        ok, buffer = cv2.imencode(
            ".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 80]
        )
        if not ok:
            return
        if new_events:
            jpeg_bytes = buffer.tobytes()
            for event in new_events:
                if self.reporter is not None:
                    try:
                        self.reporter.report_event(event, jpeg_bytes)
                    except Exception as exc:  # noqa: BLE001
                        self._report_errors += 1
                        self._last_report_error = str(exc)
            with self._events_lock:
                self._events.extend(
                    event.model_dump(mode="json") for event in new_events
                )
                if len(self._events) > 500:
                    self._events = self._events[-500:]
        with self._cond:
            self._error = None
            self._latest_jpeg = buffer.tobytes()
            if raw_ok:
                self._latest_raw_jpeg = raw_buffer.tobytes()
            self._version += 1
            self._frame_count += 1
            self._last_frame_at = time.time()
            self._cond.notify_all()

    def _refresh_access_status(self) -> None:
        if self.access_engine is None:
            return
        if self.lab_id is None:
            self._access_allowed = True
            self._access_reason = "未提供实验室ID，暂不判定未登记进入"
            self._access_error = None
            self.access_engine.update_access(True)
            return
        url = (
            f"{self.settings.backend_url}/api/v1/internal/labs/"
            f"{self.lab_id}/access-status"
        )
        try:
            request = urllib.request.Request(
                url,
                headers={"X-Internal-Token": self.settings.internal_api_token},
            )
            with urllib.request.urlopen(request, timeout=2) as response:
                payload = json.loads(response.read().decode("utf-8"))
            self._access_allowed = bool(payload.get("allowed", True))
            self._access_reason = str(payload.get("reason", ""))
            self._access_error = None
        except Exception as exc:  # noqa: BLE001
            # 查询失败时按“允许”处理，避免后端不可达导致误报
            self._access_allowed = True
            self._access_reason = "准入状态查询失败，暂不判定未登记进入"
            self._access_error = str(exc)
        self.access_engine.update_access(self._access_allowed)

    def wait_for_frame(
        self, last_version: int, timeout: float = 2.0
    ) -> tuple[int, bytes | None]:
        with self._cond:
            if self._version == last_version:
                self._cond.wait(timeout=timeout)
            if self._version == last_version:
                return last_version, None
            return self._version, self._latest_jpeg

    def snapshot(self) -> bytes | None:
        with self._cond:
            return self._latest_raw_jpeg

    def events(self, limit: int = 200) -> list[dict]:
        with self._events_lock:
            return list(reversed(self._events[-limit:]))

    def event_count(self) -> int:
        with self._events_lock:
            return len(self._events)

    def status(self) -> dict:
        return {
            "exists": True,
            "camera_id": self.camera_id,
            "lab_id": self.lab_id,
            "running": self._running,
            "frame_count": self._frame_count,
            "fps": self._fps,
            "event_count": self.event_count(),
            "report_errors": self._report_errors,
            "last_report_error": self._last_report_error,
            "access_allowed": self._access_allowed,
            "access_reason": self._access_reason,
            "access_error": self._access_error,
            "error": self._error,
            "started_at": (
                datetime.fromtimestamp(self._started_at).isoformat(timespec="seconds")
                if self._started_at
                else None
            ),
            "last_frame_at": (
                datetime.fromtimestamp(self._last_frame_at).isoformat(timespec="seconds")
                if self._last_frame_at
                else None
            ),
        }


class MonitorManager:
    def __init__(self) -> None:
        self._sessions: dict[int, MonitorSession] = {}
        self._lock = threading.Lock()

    def start(
        self,
        request: MonitorStartRequest,
        *,
        pipeline: DetectionPipeline | None = None,
    ) -> MonitorSession:
        session = MonitorSession(request, pipeline=pipeline)
        with self._lock:
            old = self._sessions.get(request.camera_id)
            if old is not None:
                old.stop()
            self._sessions[request.camera_id] = session
        session.start()
        return session

    def stop(self, camera_id: int) -> bool:
        with self._lock:
            session = self._sessions.pop(camera_id, None)
        if session is not None:
            session.stop()
            return True
        return False

    def get(self, camera_id: int) -> MonitorSession | None:
        with self._lock:
            return self._sessions.get(camera_id)

    def stop_all(self) -> None:
        with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()
        for session in sessions:
            session.stop()


monitor_manager = MonitorManager()
