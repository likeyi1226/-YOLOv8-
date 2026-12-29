import json
import urllib.request
from dataclasses import replace
from datetime import datetime

import pytest

from app.config import get_settings
from app.reporting import ViolationReporter
from app.rules.ppe_rule import ViolationEvent


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return b"{}"


def _event():
    return ViolationEvent(
        violation_type="intrusion",
        ppe_code=None,
        confidence=0.87,
        bbox=(10, 20, 110, 220),
        person_bbox=(10, 20, 110, 220),
        track_id=2,
        frame_index=4,
        timestamp_sec=1.2,
        rule_id=1,
        lab_id=1,
        camera_id=1,
        source="intrusion",
        occurred_at=datetime(2026, 12, 29, 17, 30, 0),
    )


def test_report_event_saves_snapshot_and_posts(monkeypatch, tmp_path):
    settings = replace(
        get_settings(),
        storage_dir=tmp_path,
        backend_url="http://backend.test",
        internal_api_token="secret-token",
        report_violations=True,
    )
    reporter = ViolationReporter(settings)
    captured = {}

    def fake_urlopen(request, timeout=None):
        captured["url"] = request.full_url
        captured["headers"] = {
            key.lower(): value for key, value in request.header_items()
        }
        captured["body"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    event = _event()
    relative_path = reporter.report_event(event, b"\xff\xd8fake-jpeg")

    assert relative_path.startswith("snapshots/20261229/")
    assert relative_path.endswith(".jpg")
    assert event.snapshot_path == relative_path
    assert (tmp_path / relative_path).read_bytes() == b"\xff\xd8fake-jpeg"
    assert captured["url"] == "http://backend.test/api/v1/internal/violations"
    assert captured["headers"]["x-internal-token"] == "secret-token"
    assert captured["body"] == {
        "lab_id": 1,
        "camera_id": 1,
        "type": "intrusion",
        "confidence": 0.87,
        "source": "intrusion",
        "snapshot_path": relative_path,
        "occurred_at": "2026-12-29T17:30:00",
    }
    assert reporter.last_error is None


def test_report_event_requires_lab_id(monkeypatch, tmp_path):
    settings = replace(
        get_settings(),
        storage_dir=tmp_path,
        backend_url="http://backend.test",
        internal_api_token="secret-token",
        report_violations=True,
    )
    reporter = ViolationReporter(settings)
    event = _event()
    event.lab_id = None
    with pytest.raises(ValueError, match="缺少 lab_id"):
        reporter.report_event(event, b"jpeg-bytes")
    assert event.snapshot_path is not None
    assert (tmp_path / event.snapshot_path).exists()
