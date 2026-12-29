"""危险区域入侵检测规则引擎：人员中心点/底部中心点 + 多边形围栏 + 连续帧/冷却。"""
from __future__ import annotations

import time
from dataclasses import dataclass

from app.rules.ppe_rule import RuleConfig, ViolationEvent
from app.rules.tracking import PersonTracker
from app.schemas import FrameResult


def point_in_polygon(x: float, y: float, polygon: list[list[float]]) -> bool:
    """射线法判断点是否在多边形内；多边形不足 3 点返回 False。"""
    if not polygon or len(polygon) < 3:
        return False
    inside = False
    n = len(polygon)
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i][0], polygon[i][1]
        xj, yj = polygon[j][0], polygon[j][1]
        if ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / (yj - yi) + xi
        ):
            inside = not inside
        j = i
    return inside


@dataclass
class _IntrusionState:
    streak: int = 0
    last_confirmed: float | None = None


class IntrusionRuleEngine:
    def __init__(
        self,
        config: RuleConfig,
        *,
        tracker: PersonTracker | None = None,
        point_mode: str = "bottom_center",
    ) -> None:
        if point_mode not in ("bottom_center", "center"):
            raise ValueError("point_mode 必须是 bottom_center 或 center")
        self.config = config
        self.point_mode = point_mode
        self.tracker = tracker or PersonTracker()
        self._states: dict[int, _IntrusionState] = {}
        self._step = 0

    @property
    def enabled(self) -> bool:
        zone = self.config.danger_zone_json
        return bool(
            self.config.intrusion_enabled and zone and len(zone) >= 3
        )

    def reset(self) -> None:
        self._states.clear()
        self._step = 0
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
        if not self.enabled:
            return []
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
        zone = self.config.danger_zone_json or []
        width = max(1, result.width)
        height = max(1, result.height)
        inside_keys: set[int] = set()
        detections_by_track = {
            track_id: detection
            for (track_id, _), detection in zip(tracked, person_detections)
        }
        for track_id, (x1, y1, x2, y2) in tracked:
            if self.point_mode == "center":
                px, py = (x1 + x2) / 2, (y1 + y2) / 2
            else:
                px, py = (x1 + x2) / 2, y2
            if point_in_polygon(px / width, py / height, zone):
                inside_keys.add(track_id)

        for track_id, state in self._states.items():
            if track_id not in inside_keys:
                state.streak = 0

        events: list[ViolationEvent] = []
        for track_id in inside_keys:
            state = self._states.setdefault(track_id, _IntrusionState())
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
                    violation_type="intrusion",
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
                    source="intrusion",
                )
            )
            state.last_confirmed = timestamp
        return events
