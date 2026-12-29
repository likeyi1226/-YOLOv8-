import pytest
from pydantic import ValidationError

from app.rules.ppe_rule import PPERuleEngine, RuleConfig
from app.rules.tracking import PersonTracker
from app.schemas import Detection, FrameResult


def _det(model, class_name, confidence, bbox):
    return Detection(
        model=model,
        class_id=0,
        class_name=class_name,
        confidence=confidence,
        bbox=bbox,
    )


def _frame(person_boxes=(), ppe_detections=()):
    detections = [
        _det("person", "person", 0.9, box) for box in person_boxes
    ] + list(ppe_detections)
    return FrameResult(
        width=640,
        height=480,
        person_count=len(person_boxes),
        ppe_count=len(ppe_detections),
        detections=detections,
    )


def test_rule_config_negative_class_mapping():
    default_map = RuleConfig().negative_class_map
    assert default_map["no_goggles"] == "goggles"
    assert default_map["no_glove"] == "glove"
    assert default_map["no_mask"] == "mask"
    assert len(default_map) == 6

    selected = RuleConfig(required_ppe=["goggles", "glove"]).negative_class_map
    assert selected == {"no_goggles": "goggles", "no_glove": "glove"}

    with pytest.raises(ValidationError):
        RuleConfig(required_ppe=["unknown"])

    backend_config = RuleConfig.from_backend_dict(
        {
            "id": 7,
            "lab_id": 1,
            "camera_id": 2,
            "required_ppe": ["goggles"],
            "conf_threshold": 0.4,
            "confirm_frames": 3,
            "cooldown_sec": 12,
        }
    )
    assert backend_config.rule_id == 7
    assert backend_config.conf_threshold == 0.4
    assert backend_config.confirm_frames == 3
    assert backend_config.cooldown_sec == 12.0


def test_confirm_frames_and_cooldown():
    config = RuleConfig(
        required_ppe=["goggles"],
        conf_threshold=0.5,
        confirm_frames=3,
        cooldown_sec=5,
    )
    engine = PPERuleEngine(config)
    person = (100, 100, 300, 500)
    violation = _det("ppe", "no_goggles", 0.9, (180, 120, 230, 170))
    frame = _frame([person], [violation])

    assert engine.process_frame(frame, timestamp=0.0) == []
    assert engine.process_frame(frame, timestamp=0.5) == []
    events = engine.process_frame(frame, timestamp=1.0)
    assert len(events) == 1
    assert events[0].violation_type == "no_goggles"
    assert events[0].ppe_code == "goggles"
    assert events[0].track_id == 1
    assert events[0].person_bbox == person
    assert events[0].confidence == 0.9

    # 冷却期内持续违规不重复记事件
    assert engine.process_frame(frame, timestamp=1.5) == []
    assert engine.process_frame(frame, timestamp=2.0) == []
    assert engine.process_frame(frame, timestamp=5.9) == []
    # 冷却结束仍在违规 -> 再记一次
    events_again = engine.process_frame(frame, timestamp=6.0)
    assert len(events_again) == 1
    assert events_again[0].violation_type == "no_goggles"


def test_streak_resets_when_violation_disappears():
    config = RuleConfig(
        required_ppe=["goggles"], confirm_frames=3, cooldown_sec=0
    )
    engine = PPERuleEngine(config)
    person = (100, 100, 300, 500)
    violation = _det("ppe", "no_goggles", 0.9, (180, 120, 230, 170))
    with_violation = _frame([person], [violation])
    clean = _frame([person], [])

    assert engine.process_frame(with_violation, timestamp=0) == []
    assert engine.process_frame(with_violation, timestamp=0.1) == []
    assert engine.process_frame(clean, timestamp=0.2) == []
    assert engine.process_frame(with_violation, timestamp=0.3) == []
    assert engine.process_frame(with_violation, timestamp=0.4) == []
    events = engine.process_frame(with_violation, timestamp=0.5)
    assert len(events) == 1


def test_required_ppe_and_confidence_filters():
    config = RuleConfig(
        required_ppe=["goggles"],
        conf_threshold=0.7,
        confirm_frames=1,
        cooldown_sec=0,
    )
    engine = PPERuleEngine(config)
    person = (100, 100, 300, 500)
    ignored = _frame(
        [person],
        [
            _det("ppe", "no_glove", 0.95, (180, 200, 220, 240)),
            _det("ppe", "no_goggles", 0.6, (180, 120, 230, 170)),
        ],
    )
    assert engine.process_frame(ignored, timestamp=0) == []

    accepted = _frame(
        [person],
        [_det("ppe", "no_goggles", 0.8, (180, 120, 230, 170))],
    )
    events = engine.process_frame(accepted, timestamp=1)
    assert len(events) == 1
    assert events[0].confidence == 0.8


def test_two_people_are_tracked_separately():
    config = RuleConfig(
        required_ppe=["goggles"], confirm_frames=2, cooldown_sec=10
    )
    engine = PPERuleEngine(config)
    person_a = (0, 0, 200, 300)
    person_b = (400, 0, 600, 300)
    frame = _frame(
        [person_a, person_b],
        [
            _det("ppe", "no_goggles", 0.8, (80, 20, 120, 60)),
            _det("ppe", "no_goggles", 0.85, (480, 20, 520, 60)),
        ],
    )
    assert engine.process_frame(frame, timestamp=0) == []
    events = engine.process_frame(frame, timestamp=0.5)
    assert len(events) == 2
    assert {event.track_id for event in events} == {1, 2}
    assert len({event.person_bbox for event in events}) == 2


def test_unassigned_detection_without_person():
    config = RuleConfig(
        required_ppe=["glove"], confirm_frames=1, cooldown_sec=0
    )
    engine = PPERuleEngine(config)
    frame = _frame(
        [],
        [_det("ppe", "no_glove", 0.8, (50, 50, 100, 100))],
    )
    events = engine.process_frame(frame, timestamp=0)
    assert len(events) == 1
    assert events[0].track_id is None
    assert events[0].person_bbox is None


def test_person_tracker_keeps_id_and_expires():
    tracker = PersonTracker(iou_threshold=0.3, max_age=2)
    box = (0, 0, 100, 200)
    assert tracker.update([box], 0)[0][0] == 1
    assert tracker.update([(2, 2, 102, 202)], 1)[0][0] == 1
    assert tracker.update([], 2) == []
    assert tracker.update([box], 4)[0][0] == 2


def test_rule_engine_reset():
    config = RuleConfig(
        required_ppe=["goggles"], confirm_frames=1, cooldown_sec=30
    )
    engine = PPERuleEngine(config)
    frame = _frame(
        [(0, 0, 100, 200)],
        [_det("ppe", "no_goggles", 0.9, (20, 20, 60, 60))],
    )
    assert len(engine.process_frame(frame, timestamp=0)) == 1
    assert engine.process_frame(frame, timestamp=1) == []
    engine.reset()
    events = engine.process_frame(frame, timestamp=2)
    assert len(events) == 1
    assert events[0].track_id == 1  # 重置后 track_id 也重新开始
