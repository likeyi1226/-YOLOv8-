from app.rules.access_rule import AccessRuleEngine
from app.rules.ppe_rule import RuleConfig
from app.schemas import Detection, FrameResult


def _frame(boxes):
    detections = [
        Detection(
            model="person",
            class_id=0,
            class_name="person",
            confidence=0.9,
            bbox=box,
        )
        for box in boxes
    ]
    return FrameResult(
        width=100,
        height=100,
        person_count=len(boxes),
        ppe_count=0,
        detections=detections,
    )


def _engine(**overrides):
    data = {"confirm_frames": 2, "cooldown_sec": 5, "required_ppe": ["goggles"]}
    data.update(overrides)
    return AccessRuleEngine(RuleConfig(**data))


def test_access_allowed_produces_no_events():
    engine = _engine()
    frame = _frame([(10, 10, 50, 80)])
    engine.update_access(True)
    for index in range(5):
        assert engine.process_frame(frame, timestamp=index * 0.5) == []


def test_access_denied_confirm_and_cooldown():
    engine = _engine()
    engine.update_access(False)
    frame = _frame([(10, 10, 50, 80)])
    assert engine.process_frame(frame, timestamp=0) == []
    events = engine.process_frame(frame, timestamp=0.5)
    assert len(events) == 1
    event = events[0]
    assert event.violation_type == "unauthorized_entry"
    assert event.ppe_code is None
    assert event.source == "access"
    assert event.track_id == 1
    assert event.person_bbox == (10, 10, 50, 80)
    assert engine.process_frame(frame, timestamp=1.0) == []
    assert engine.process_frame(frame, timestamp=5.4) == []
    assert len(engine.process_frame(frame, timestamp=5.5)) == 1


def test_access_allowed_resets_streak():
    engine = _engine(confirm_frames=2, cooldown_sec=0)
    frame = _frame([(10, 10, 50, 80)])
    engine.update_access(False)
    assert engine.process_frame(frame, timestamp=0) == []
    engine.update_access(True)
    assert engine.process_frame(frame, timestamp=0.1) == []
    engine.update_access(False)
    assert engine.process_frame(frame, timestamp=0.2) == []
    events = engine.process_frame(frame, timestamp=0.3)
    assert len(events) == 1


def test_access_two_people_independent():
    engine = _engine(confirm_frames=1, cooldown_sec=0)
    engine.update_access(False)
    frame = _frame([(10, 10, 40, 80), (60, 10, 90, 80)])
    events = engine.process_frame(frame, timestamp=0)
    assert len(events) == 2
    assert {event.track_id for event in events} == {1, 2}


def test_access_no_person_no_event():
    engine = _engine()
    engine.update_access(False)
    assert engine.process_frame(_frame([]), timestamp=0) == []
