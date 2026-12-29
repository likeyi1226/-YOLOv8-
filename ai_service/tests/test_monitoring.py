import time

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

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
