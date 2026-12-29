"""把确认后的违规事件抓拍存档并上报给后端。"""
from __future__ import annotations

import json
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

from app.config import Settings
from app.rules.ppe_rule import ViolationEvent


class ViolationReporter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._last_error: str | None = None

    @property
    def last_error(self) -> str | None:
        return self._last_error

    def save_snapshot(self, jpeg_bytes: bytes, event: ViolationEvent) -> str:
        occurred = event.occurred_at or datetime.now()
        date_dir = occurred.strftime("%Y%m%d")
        time_text = occurred.strftime("%H%M%S")
        safe_type = event.violation_type.replace("/", "_").replace("\\", "_")
        camera_part = event.camera_id if event.camera_id is not None else "x"
        filename = (
            f"{time_text}_cam{camera_part}_{safe_type}_{uuid.uuid4().hex[:8]}.jpg"
        )
        relative = Path("snapshots") / date_dir / filename
        target = self.settings.storage_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(jpeg_bytes)
        return relative.as_posix()

    def report_event(self, event: ViolationEvent, jpeg_bytes: bytes) -> str:
        if event.snapshot_path is None:
            event.snapshot_path = self.save_snapshot(jpeg_bytes, event)
        if event.lab_id is None:
            raise ValueError("违规事件缺少 lab_id，无法上报后端")
        payload = {
            "lab_id": event.lab_id,
            "camera_id": event.camera_id,
            "type": event.violation_type,
            "confidence": event.confidence,
            "source": event.source,
            "snapshot_path": event.snapshot_path,
            "occurred_at": event.occurred_at.isoformat(timespec="seconds"),
        }
        request = urllib.request.Request(
            f"{self.settings.backend_url}/api/v1/internal/violations",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-Internal-Token": self.settings.internal_api_token,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                response.read()
            self._last_error = None
        except Exception as exc:  # noqa: BLE001
            self._last_error = str(exc)
            raise
        return event.snapshot_path
