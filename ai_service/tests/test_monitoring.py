import time
import json
import urllib.request
from dataclasses import replace

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.monitoring import MonitorSession, MonitorStartRequest
from app.schemas import Detection, FrameResult

ZONE = [[0.1, 0.5], [0.9, 0.5], [0.9, 0.95], [0.1, 0.95]]


class StubPipeline:
    def detect_frame(self, image, **kwargs):
        return FrameResult(
            width=64,
            height=64,
            person_count=1,
            ppe_count=0,
            detections=[
                Detection(
                    model="person",
                    class_id=0,
                    class_name="person",
                    confidence=0.9,
                    bbox=(8, 8, 56, 56),
                )
            ],
        )


def _make_video(tmp_path, frames=30):
    path = tmp_path / "monitor.mp4"
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        20.0,
        (64, 64),
    )
    if not writer.isOpened():
        pytest.skip("当前 OpenCV 环境没有可用的 mp4v 编码器")
    for index in range(frames):
        writer.write(np.full((64, 64, 3), index * 5 % 255, dtype=np.uint8))
    writer.release()
    return path


def _rule():
    return {
        "id": 1,
        "camera_id": 880,
        "required_ppe": ["goggles", "glove"],
        "conf_threshold": 0.5,
        "confirm_frames": 2,
        "cooldown_sec": 30,
        "danger_zone_json": ZONE,
        "intrusion_enabled": True,
    }


def _request(video_path):
    return MonitorStartRequest(
        camera_id=880,
        lab_id=1,
        stream_url=str(video_path),
        source_type="file",
        loop=True,
        rule=_rule(),
    )


def test_monitor_session_produces_frames_events_and_snapshot(tmp_path):
    video_path = _make_video(tmp_path)
    session = MonitorSession(_request(video_path), pipeline=StubPipeline())
    try:
        session.start()
        deadline = time.time() + 6
        while session.event_count() == 0 and time.time() < deadline:
            time.sleep(0.05)
        assert session.frame_count > 0
        assert session.event_count() >= 1
        events = session.events()
        assert events[0]["violation_type"] == "intrusion"
        assert events[0]["camera_id"] == 880
        snapshot = session.snapshot()
        assert snapshot is not None
        assert snapshot.startswith(b"\xff\xd8")
        status = session.status()
        assert status["running"] is True
        assert status["frame_count"] > 0
    finally:
        session.stop()
    assert session.running is False


def test_monitor_rejects_source_type_mismatch():
    with pytest.raises(ValueError, match="rtsp://"):
        MonitorSession(
            MonitorStartRequest(
                camera_id=882,
                stream_url="storage/sample.mp4",
                source_type="rtsp",
                rule=_rule(),
            ),
            pipeline=StubPipeline(),
        )
    with pytest.raises(ValueError):
        MonitorSession(
            MonitorStartRequest(
                camera_id=883,
                stream_url="rtsp://127.0.0.1:554/live",
                source_type="file",
                rule=_rule(),
            ),
            pipeline=StubPipeline(),
        )
    with pytest.raises(ValueError, match="不能为空"):
        MonitorSession(
            MonitorStartRequest(
                camera_id=884,
                stream_url="   ",
                source_type="file",
                rule=_rule(),
            ),
            pipeline=StubPipeline(),
        )


def test_monitor_rtsp_connection_failure_is_reported(monkeypatch):
    class FailingCapture:
        def __init__(self, *args, **kwargs):
            pass

        def isOpened(self):
            return False

        def release(self):
            pass

    monkeypatch.setattr(cv2, "VideoCapture", FailingCapture)
    request = MonitorStartRequest(
        camera_id=885,
        stream_url="rtsp://user:secret@127.0.0.1:554/live",
        source_type="rtsp",
        rule=_rule(),
    )
    session = MonitorSession(request, pipeline=StubPipeline())
    try:
        session.start()
        deadline = time.time() + 3
        while time.time() < deadline and not session.status().get("error"):
            time.sleep(0.05)
        status = session.status()
        assert status["error"] is not None
        assert "RTSP" in status["error"]
        # 错误信息不能泄露 RTSP 地址中的用户名/密码
        assert "secret" not in status["error"]
        assert "127.0.0.1" not in status["error"]
        assert status["running"] is True
    finally:
        session.stop()


def test_monitor_session_saves_snapshot_and_reports(monkeypatch, tmp_path):
    video_path = _make_video(tmp_path)
    stub = StubPipeline()
    stub.settings = replace(
        get_settings(),
        storage_dir=tmp_path,
        backend_url="http://backend.test",
        internal_api_token="secret-token",
        report_violations=True,
    )
    captured = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"{}"

    def fake_urlopen(request, timeout=None):
        captured.append(
            {
                "url": request.full_url,
                "body": json.loads(request.data.decode("utf-8")),
            }
        )
        return FakeResponse()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    session = MonitorSession(
        _request(video_path), pipeline=stub, report_violations=True
    )
    try:
        session.start()
        deadline = time.time() + 6
        while session.event_count() == 0 and time.time() < deadline:
            time.sleep(0.05)
        assert session.event_count() >= 1
        event = session.events()[0]
        assert event["snapshot_path"].startswith("snapshots/")
        assert (tmp_path / event["snapshot_path"]).exists()
        assert captured, "expected backend report"
        assert captured[0]["url"] == "http://backend.test/api/v1/internal/violations"
        assert captured[0]["body"]["type"] == "intrusion"
        assert captured[0]["body"]["lab_id"] == 1
        assert captured[0]["body"]["camera_id"] == 880
    finally:
        session.stop()


def test_monitor_api_end_to_end(monkeypatch, tmp_path):
    import app.main as main_module
    from app.monitoring import monitor_manager

    video_path = _make_video(tmp_path)
    monkeypatch.setattr(main_module, "get_pipeline", lambda: StubPipeline())
    client = TestClient(main_module.app)
    payload = _request(video_path).model_dump()
    try:
        started = client.post("/monitor/start", json=payload)
        assert started.status_code == 200, started.text
        body = started.json()
        assert body["status"] == "started"
        assert body["camera_id"] == 880

        deadline = time.time() + 6
        events_payload = None
        while time.time() < deadline:
            response = client.get("/monitor/events/880")
            events_payload = response.json()
            if events_payload["event_count"] >= 1:
                break
            time.sleep(0.05)
        assert events_payload is not None
        assert events_payload["event_count"] >= 1
        assert events_payload["events"][0]["violation_type"] == "intrusion"

        status_response = client.get("/monitor/status/880")
        assert status_response.status_code == 200
        assert status_response.json()["exists"] is True

        snapshot_response = client.get("/monitor/snapshot/880")
        assert snapshot_response.status_code == 200
        assert snapshot_response.headers["content-type"].startswith("image/jpeg")
        assert snapshot_response.content.startswith(b"\xff\xd8")
    finally:
        stop_response = client.post("/monitor/stop/880")
        assert stop_response.status_code == 200
        assert monitor_manager.get(880) is None


def test_monitor_start_rejects_missing_file():
    request = MonitorStartRequest(
        camera_id=881,
        stream_url="storage/does-not-exist.mp4",
        source_type="file",
        rule=_rule(),
    )
    with pytest.raises(FileNotFoundError):
        MonitorSession(request, pipeline=StubPipeline())


def test_monitor_access_check_emits_unauthorized_entry(monkeypatch, tmp_path):
    video_path = _make_video(tmp_path)
    request = _request(video_path).model_copy(update={"check_access": True})

    class FakeAccessResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {"allowed": False, "reason": "当前没有有效的准入预约"}
            ).encode("utf-8")

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda request, timeout=None: FakeAccessResponse(),
    )
    session = MonitorSession(request, pipeline=StubPipeline())
    try:
        session.start()
        deadline = time.time() + 6
        while session.event_count() == 0 and time.time() < deadline:
            time.sleep(0.05)
        assert session.event_count() >= 1
        events = session.events()
        assert events[0]["violation_type"] == "unauthorized_entry"
        assert events[0]["source"] == "access"
        status = session.status()
        assert status["access_allowed"] is False
        assert status["access_reason"] == "当前没有有效的准入预约"
    finally:
        session.stop()
