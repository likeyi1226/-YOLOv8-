"""未登记进入规则：结合实验室准入状态与人员检测，产出 unauthorized_entry 事件。"""
from __future__ import annotations

import time
from dataclasses import dataclass

from app.rules.ppe_rule import RuleConfig, ViolationEvent
from app.rules.tracking import PersonTracker
from app.schemas import FrameResult


@dataclass
class _AccessState:
    streak: int = 0
    last_confirmed: float | None = None


class AccessRuleEngine:
    def __init__(
        self, config: RuleConfig, *, tracker: PersonTracker | None = None
    ) -> None:
        self.config = config
        self.tracker = tracker or PersonTracker()
        self.access_allowed = True
        self._states: dict[int, _AccessState] = {}
        self._step = 0

    def update_access(self, allowed: bool) -> None:
        self.access_allowed = bool(allowed)

    def reset(self) -> None:
        self._states.clear()
        self._step = 0
        self.access_allowed = True
        self.tracker = PersonTracker(
            iou_threshold=self.tracker.iou_threshold, max_age=self.tracker.max_age
        )

    def process_frame(
        self,
        result: FrameResult,
        *,
        frame_index: int | None = None,
        timestamp: float | None = None,
    ) -> list[ViolationEvent]:
        step = self._step
        self._step += 1
        if frame_index is None:
            frame_index = step
        if timestamp is None:
            timestamp = time.time()
        person_detections = [
            detection
            for detection in result.detections
            if detection.model == "person"
        ]
        tracked = self.tracker.update(
            [detection.bbox for detection in person_detections], step
        )
        if self.access_allowed:
            for state in self._states.values():
                state.streak = 0
            return []
        inside = {track_id for track_id, _ in tracked}
        for track_id, state in self._states.items():
            if track_id not in inside:
                state.streak = 0
        detections_by_track = {
            track_id: detection
            for (track_id, _), detection in zip(tracked, person_detections)
        }
        events: list[ViolationEvent] = []
        for track_id in inside:
            state = self._states.setdefault(track_id, _AccessState())
            state.streak = min(self.config.confirm_frames, state.streak + 1)
            if state.streak < self.config.confirm_frames:
                continue
            if (
                state.last_confirmed is not None
                and timestamp - state.last_confirmed < self.config.cooldown_sec
            ):
                continue
            detection = detections_by_track[track_id]
            events.append(
                ViolationEvent(
                    violation_type="unauthorized_entry",
                    ppe_code=None,
                    confidence=detection.confidence,
                    bbox=detection.bbox,
                    person_bbox=detection.bbox,
                    track_id=track_id,
                    frame_index=frame_index,
                    timestamp_sec=timestamp,
                    rule_id=self.config.rule_id,
                    lab_id=self.config.lab_id,
                    camera_id=self.config.camera_id,
                    source="access",
                )
            )
            state.last_confirmed = timestamp
        return events
