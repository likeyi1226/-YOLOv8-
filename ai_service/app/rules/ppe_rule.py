"""穿戴违规规则引擎：负类检测 + 连续帧确认 + 冷却去重 + 轻量人员跟踪。"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.rules.tracking import BBox, PersonTracker, iou
from app.schemas import Detection, FrameResult

PPECode = Literal["goggles", "glove", "mask", "shoes", "helmet", "coat"]

# 必戴装备代码 -> 数据集中的“未佩戴”负类名称
PPE_NEGATIVE_MAP: dict[str, str] = {
    "goggles": "no_goggles",
    "glove": "no_glove",
    "mask": "no_mask",
    "shoes": "no_shoes",
    "helmet": "no_helmet",
    "coat": "no_coat",
}


class RuleConfig(BaseModel):
    """可由后端 detect_rule 一条规则转换而来。"""

    rule_id: int | None = None
    lab_id: int | None = None
    camera_id: int | None = None
    required_ppe: list[PPECode] = Field(default_factory=list)
    conf_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    confirm_frames: int = Field(default=5, ge=1)
    cooldown_sec: float = Field(default=30.0, ge=0.0)
    associate_person: bool = True
    danger_zone_json: list[list[float]] | None = None
    intrusion_enabled: bool = False

    @field_validator("danger_zone_json")
    @classmethod
    def _validate_zone(cls, value):
        if value is None:
            return value
        if 0 < len(value) < 3:
            raise ValueError("危险区域至少需要 3 个顶点")
        for point in value:
            if len(point) != 2:
                raise ValueError("危险区域坐标应为 [x, y]")
            if not (0 <= point[0] <= 1 and 0 <= point[1] <= 1):
                raise ValueError("危险区域坐标应在 0–1 之间（归一化坐标）")
        return value

    @property
    def negative_class_map(self) -> dict[str, str]:
        """返回 {负类名: 必戴装备代码}；未配置 required_ppe 时使用全部支持的装备。"""
        codes = self.required_ppe or list(PPE_NEGATIVE_MAP)
        return {
            PPE_NEGATIVE_MAP[code]: code
            for code in codes
            if code in PPE_NEGATIVE_MAP
        }

    @classmethod
    def from_backend_dict(cls, data: dict) -> "RuleConfig":
        return cls(
            rule_id=data.get("id"),
            lab_id=data.get("lab_id"),
            camera_id=data.get("camera_id"),
            required_ppe=data.get("required_ppe") or [],
            conf_threshold=float(data.get("conf_threshold", 0.5)),
            confirm_frames=int(data.get("confirm_frames", 5)),
            cooldown_sec=float(data.get("cooldown_sec", 30.0)),
            danger_zone_json=data.get("danger_zone_json"),
            intrusion_enabled=bool(data.get("intrusion_enabled", False)),
        )


class ViolationEvent(BaseModel):
    violation_type: str
    ppe_code: str | None = None
    confidence: float
    bbox: tuple[float, float, float, float]
    person_bbox: tuple[float, float, float, float] | None = None
    track_id: int | None = None
    frame_index: int | None = None
    timestamp_sec: float | None = None
    rule_id: int | None = None
    lab_id: int | None = None
    camera_id: int | None = None
    source: str = "ppe"
    snapshot_path: str | None = None
    occurred_at: datetime = Field(default_factory=datetime.now)


@dataclass
class _ViolationState:
    streak: int = 0
    last_confirmed: float | None = None


class PPERuleEngine:
    """逐帧消费 FrameResult，产出确认后的穿戴违规事件。"""

    def __init__(
        self,
        config: RuleConfig | None = None,
        *,
        tracker: PersonTracker | None = None,
    ) -> None:
        self.config = config or RuleConfig()
        self.tracker = tracker or PersonTracker()
        self._states: dict[tuple[int, str], _ViolationState] = {}
        self._step = 0

    @property
    def negative_class_map(self) -> dict[str, str]:
        return self.config.negative_class_map

    def reset(self) -> None:
        self._states.clear()
        self._step = 0
        self.tracker = PersonTracker(
            iou_threshold=self.tracker.iou_threshold, max_age=self.tracker.max_age
        )

    @staticmethod
    def _associate(bbox: BBox, tracked: list[tuple[int, BBox]]) -> int | None:
        x1, y1, x2, y2 = bbox
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        containing: list[tuple[float, int]] = []
        for track_id, person_box in tracked:
            px1, py1, px2, py2 = person_box
            if px1 <= cx <= px2 and py1 <= cy <= py2:
                area = max(0.0, px2 - px1) * max(0.0, py2 - py1)
                containing.append((area, track_id))
        if containing:
            return min(containing)[1]
        best_id, best_score = None, 0.0
        for track_id, person_box in tracked:
            score = iou(bbox, person_box)
            if score > best_score:
                best_id, best_score = track_id, score
        return best_id if best_score >= 0.05 else None

    def process_frame(
        self,
        result: FrameResult,
        *,
        frame_index: int | None = None,
        timestamp: float | None = None,
    ) -> list[ViolationEvent]:
        """处理一帧并返回本帧新确认的违规事件。"""
        step = self._step
        self._step += 1
        if frame_index is None:
            frame_index = step
        if timestamp is None:
            timestamp = time.time()

        tracked: list[tuple[int, BBox]] = []
        if self.config.associate_person:
            person_boxes = [
                detection.bbox
                for detection in result.detections
                if detection.model == "person"
            ]
            tracked = self.tracker.update(person_boxes, step)

        class_map = self.negative_class_map
        selected: dict[tuple[int, str], Detection] = {}
        for detection in result.detections:
            if detection.model != "ppe":
                continue
            if detection.class_name not in class_map:
                continue
            if detection.confidence < self.config.conf_threshold:
                continue
            track_id = None
            if self.config.associate_person and tracked:
                track_id = self._associate(detection.bbox, tracked)
            key = (track_id if track_id is not None else 0, detection.class_name)
            current = selected.get(key)
            if current is None or detection.confidence > current.confidence:
                selected[key] = detection

        for key, state in self._states.items():
            if key not in selected:
                state.streak = 0

        tracked_by_id = {track_id: bbox for track_id, bbox in tracked}
        events: list[ViolationEvent] = []
        for key, detection in selected.items():
            state = self._states.setdefault(key, _ViolationState())
            state.streak = min(self.config.confirm_frames, state.streak + 1)
            if state.streak < self.config.confirm_frames:
                continue
            if (
                state.last_confirmed is not None
                and timestamp - state.last_confirmed < self.config.cooldown_sec
            ):
                continue
            track_id = key[0] if key[0] != 0 else None
            events.append(
                ViolationEvent(
                    violation_type=detection.class_name,
                    ppe_code=class_map[detection.class_name],
                    confidence=detection.confidence,
                    bbox=detection.bbox,
                    person_bbox=tracked_by_id.get(track_id) if track_id else None,
                    track_id=track_id,
                    frame_index=frame_index,
                    timestamp_sec=timestamp,
                    rule_id=self.config.rule_id,
                    lab_id=self.config.lab_id,
                    camera_id=self.config.camera_id,
                )
            )
            state.last_confirmed = timestamp
        return events
