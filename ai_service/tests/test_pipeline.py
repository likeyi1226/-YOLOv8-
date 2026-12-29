import json

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.detectors.pipeline import DetectionPipeline, load_image
from app.schemas import Detection, FrameResult
from app.rules.ppe_rule import PPERuleEngine, RuleConfig
from app.utils.annotate import annotate_frame
from app.utils.video import analyze_video


class FakeDetector:
    def __init__(self, detections):
        self._detections = detections
        self.calls = []

    def predict(self, image, *, conf=None):
        self.calls.append(conf)
        return list(self._detections)


def _detection(model, class_name, confidence, bbox):
    return Detection(
        model=model,
        class_id=0,
        class_name=class_name,
        confidence=confidence,
        bbox=bbox,
    )


def test_pipeline_combines_models_and_sorts_by_confidence():
    ppe = FakeDetector(
        [
            _detection("ppe", "no_goggles", 0.9, (1, 2, 30, 40)),
            _detection("ppe", "goggles", 0.6, (5, 5, 20, 20)),
        ]
    )
    person = FakeDetector([_detection("person", "person", 0.8, (0, 0, 100, 100))])
    pipeline = DetectionPipeline(
        Settings(), ppe_detector=ppe, person_detector=person
    )
    image = np.zeros((120, 160, 3), dtype=np.uint8)

    result = pipeline.detect_frame(image)

    assert result.width == 160
    assert result.height == 120
    assert result.person_count == 1
    assert result.ppe_count == 2
    assert [item.confidence for item in result.detections] == [0.9, 0.8, 0.6]
    assert result.elapsed_ms is not None
    assert pipeline.loaded


def test_pipeline_model_switches():
    ppe = FakeDetector([_detection("ppe", "no_goggles", 0.9, (1, 2, 30, 40))])
    person = FakeDetector([_detection("person", "person", 0.8, (0, 0, 100, 100))])
    pipeline = DetectionPipeline(
        Settings(), ppe_detector=ppe, person_detector=person
    )
    image = np.zeros((64, 64, 3), dtype=np.uint8)

    no_person = pipeline.detect_frame(image, include_person=False)
    assert no_person.person_count == 0
    assert len(no_person.detections) == 1
    assert person.calls == []

    no_ppe = pipeline.detect_frame(image, include_ppe=False)
    assert no_ppe.ppe_count == 0
    assert no_ppe.person_count == 1
    assert len(ppe.calls) == 1


def test_annotate_frame_changes_pixels():
    image = np.zeros((100, 100, 3), dtype=np.uint8)
    detection = _detection("ppe", "no_goggles", 0.87, (10, 10, 60, 60))
    annotated = annotate_frame(image, [detection])
    assert annotated.shape == image.shape
    assert np.any(annotated != image)
    assert not np.any(image)  # 原图不被修改


def test_detect_frame_json_serializable():
    pipeline = DetectionPipeline(
        Settings(),
        ppe_detector=FakeDetector(
            [_detection("ppe", "no_goggles", 0.9, (1, 2, 30, 40))]
        ),
        person_detector=FakeDetector([]),
    )
    result = pipeline.detect_frame(np.zeros((32, 32, 3), dtype=np.uint8))
    text = json.dumps(result.model_dump(mode="json"))
    assert "no_goggles" in text


def test_load_image_with_unicode_path(tmp_path):
    path = tmp_path / "测试图片.jpg"
    image = np.zeros((12, 20, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    path.write_bytes(encoded.tobytes())
    loaded = load_image(path)
    assert loaded.shape == (12, 20, 3)


def test_video_analysis_and_annotated_video(tmp_path):
    video_path = tmp_path / "sample.mp4"
    writer = cv2.VideoWriter(
        str(video_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        10.0,
        (64, 64),
    )
    if not writer.isOpened():
        pytest.skip("当前 OpenCV 环境没有可用的 mp4v 编码器")
    for index in range(8):
        frame = np.full((64, 64, 3), index * 20, dtype=np.uint8)
        writer.write(frame)
    writer.release()

    class StubPipeline:
        def detect_frame(self, image, **kwargs):
            return FrameResult(
                width=64,
                height=64,
                person_count=1,
                ppe_count=1,
                detections=[
                    _detection("person", "person", 0.9, (0, 0, 32, 64)),
                    _detection("ppe", "no_goggles", 0.8, (4, 4, 20, 20)),
                ],
            )

    output_video = tmp_path / "annotated.mp4"
    engine = PPERuleEngine(
        RuleConfig(
            required_ppe=["goggles"],
            confirm_frames=2,
            cooldown_sec=0,
        )
    )
    result = analyze_video(
        StubPipeline(),
        video_path,
        sample_every=2,
        save_video=output_video,
        rule_engine=engine,
    )
    assert result["processed_frames"] == 4
    assert len(result["frames"]) == 4
    assert result["class_counts"] == {
        "person:person": 4,
        "ppe:no_goggles": 4,
    }
    assert output_video.exists()
    assert output_video.stat().st_size > 0
    assert result["event_count"] == 3
    assert result["events"][0]["violation_type"] == "no_goggles"


def test_http_detect_image_and_health(monkeypatch):
    import app.main as main_module

    pipeline = DetectionPipeline(
        Settings(),
        ppe_detector=FakeDetector(
            [_detection("ppe", "no_goggles", 0.9, (1, 2, 30, 40))]
        ),
        person_detector=FakeDetector(
            [_detection("person", "person", 0.8, (0, 0, 30, 40))]
        ),
    )
    monkeypatch.setattr(main_module, "_pipeline", pipeline)
    client = TestClient(main_module.app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    ok, encoded = cv2.imencode(".jpg", np.zeros((40, 30, 3), dtype=np.uint8))
    assert ok
    response = client.post(
        "/detect/image",
        files={"file": ("test.jpg", encoded.tobytes(), "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["person_count"] == 1
    assert body["ppe_count"] == 1
    assert body["detections"][0]["class_name"] == "no_goggles"
