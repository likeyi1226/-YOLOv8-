from app.rules.intrusion_rule import IntrusionRuleEngine, point_in_polygon
from app.rules.ppe_rule import RuleConfig
from app.schemas import Detection, FrameResult

ZONE = [[0.1, 0.5], [0.9, 0.5], [0.9, 0.95], [0.1, 0.95]]


def _person(bbox, confidence=0.9):
    return Detection(
        model="person",
        class_id=0,
        class_name="person",
        confidence=confidence,
        bbox=bbox,
    )


def _frame(persons, width=100, height=100):
    return FrameResult(
        width=width,
        height=height,
        person_count=len(persons),
        ppe_count=0,
        detections=list(persons),
    )


def _config(**overrides):
    data = {
        "intrusion_enabled": True,
        "danger_zone_json": ZONE,
        "confirm_frames": 1,
        "cooldown_sec": 0,
        "required_ppe": ["goggles", "glove"],
    }
    data.update(overrides)
    return RuleConfig(**data)


def test_point_in_polygon():
    square = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
    assert point_in_polygon(0.5, 0.5, square)
    assert not point_in_polygon(0.05, 0.5, square)
    assert not point_in_polygon(0.5, 0.95, square)
    assert not point_in_polygon(0.5, 0.5, [[0, 0], [1, 1]])


def test_intrusion_config_from_backend_dict():
    config = RuleConfig.from_backend_dict(
        {
            "id": 3,
            "lab_id": 2,
            "camera_id": 4,
            "required_ppe": ["goggles"],
            "conf_threshold": 0.4,
            "confirm_frames": 4,
            "cooldown_sec": 20,
            "danger_zone_json": ZONE,
            "intrusion_enabled": True,
        }
    )
    assert config.intrusion_enabled is True
    assert config.danger_zone_json == ZONE
    assert config.rule_id == 3
    assert config.camera_id == 4


def test_intrusion_confirmation_and_cooldown():
    config = _config(confirm_frames=2, cooldown_sec=5)
    engine = IntrusionRuleEngine(config)
    inside = _frame([_person((20, 20, 80, 80))])
    assert engine.process_frame(inside, timestamp=0.0) == []
    events = engine.process_frame(inside, timestamp=0.5)
    assert len(events) == 1
    event = events[0]
    assert event.violation_type == "intrusion"
    assert event.ppe_code is None
    assert event.source == "intrusion"
    assert event.track_id == 1
    assert event.person_bbox == (20, 20, 80, 80)
    assert event.timestamp_sec == 0.5

    assert engine.process_frame(inside, timestamp=1.0) == []
    assert engine.process_frame(inside, timestamp=5.4) == []
    assert len(engine.process_frame(inside, timestamp=5.5)) == 1


def test_intrusion_point_mode_switch():
    zone = [[0.0, 0.5], [1.0, 0.5], [1.0, 1.0], [0.0, 1.0]]
    config = _config(danger_zone_json=zone)
    frame = _frame([_person((20, 20, 80, 60))])  # 底部中心 (0.5,0.6) 在区内，中心 (0.5,0.4) 在外
    assert len(IntrusionRuleEngine(config).process_frame(frame, timestamp=0)) == 1
    assert (
        IntrusionRuleEngine(config, point_mode="center").process_frame(
            frame, timestamp=0
        )
        == []
    )


def test_intrusion_disabled_or_without_zone():
    frame = _frame([_person((20, 20, 80, 80))])
    assert (
        IntrusionRuleEngine(_config(intrusion_enabled=False)).process_frame(
            frame, timestamp=0
        )
        == []
    )
    assert (
        IntrusionRuleEngine(_config(danger_zone_json=None)).process_frame(
            frame, timestamp=0
        )
        == []
    )
    assert IntrusionRuleEngine(_config()).process_frame(_frame([]), timestamp=0) == []


def test_intrusion_resets_when_person_leaves_zone():
    config = _config(confirm_frames=2, cooldown_sec=0)
    engine = IntrusionRuleEngine(config)
    inside = _frame([_person((20, 20, 80, 80))])
    outside = _frame([_person((20, 20, 80, 40))])
    assert engine.process_frame(inside, timestamp=0) == []
    assert engine.process_frame(outside, timestamp=0.1) == []
    assert engine.process_frame(inside, timestamp=0.2) == []
    events = engine.process_frame(inside, timestamp=0.3)
    assert len(events) == 1


def test_intrusion_two_people_independent():
    config = _config(confirm_frames=1, cooldown_sec=0)
    engine = IntrusionRuleEngine(config)
    frame = _frame(
        [
            _person((10, 20, 40, 80)),
            _person((60, 20, 90, 80)),
        ]
    )
    events = engine.process_frame(frame, timestamp=0)
    assert len(events) == 2
    assert {event.track_id for event in events} == {1, 2}
