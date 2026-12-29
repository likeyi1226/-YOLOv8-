"""轻量人员跟踪：按 IoU 做逐帧贪心匹配，给连续帧的同一人一个稳定 ID。"""
from __future__ import annotations

from dataclasses import dataclass

BBox = tuple[float, float, float, float]


def iou(box_a: BBox, box_b: BBox) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter_w, inter_h = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    intersection = inter_w * inter_h
    if intersection <= 0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - intersection
    return intersection / union if union > 0 else 0.0


@dataclass
class Track:
    track_id: int
    bbox: BBox
    last_frame: int


class PersonTracker:
    def __init__(self, iou_threshold: float = 0.3, max_age: int = 15) -> None:
        self.iou_threshold = iou_threshold
        self.max_age = max_age
        self._tracks: dict[int, Track] = {}
        self._next_id = 1

    def update(
        self, boxes: list[BBox], frame_index: int
    ) -> list[tuple[int, BBox]]:
        """用当前帧人员框更新跟踪器，返回与输入顺序一致的 (track_id, bbox)。"""
        self._tracks = {
            track_id: track
            for track_id, track in self._tracks.items()
            if frame_index - track.last_frame <= self.max_age
        }
        pairs: list[tuple[float, int, int]] = []
        for track_id, track in self._tracks.items():
            for box_index, box in enumerate(boxes):
                score = iou(track.bbox, box)
                if score >= self.iou_threshold:
                    pairs.append((score, track_id, box_index))
        pairs.sort(reverse=True)

        assigned_tracks: set[int] = set()
        assigned_boxes: dict[int, int] = {}
        results: dict[int, tuple[int, BBox]] = {}
        for _, track_id, box_index in pairs:
            if track_id in assigned_tracks or box_index in assigned_boxes:
                continue
            assigned_tracks.add(track_id)
            assigned_boxes[box_index] = track_id
            track = self._tracks[track_id]
            track.bbox = boxes[box_index]
            track.last_frame = frame_index
            results[box_index] = (track_id, boxes[box_index])

        for box_index, box in enumerate(boxes):
            if box_index in assigned_boxes:
                continue
            track_id = self._next_id
            self._next_id += 1
            self._tracks[track_id] = Track(
                track_id=track_id, bbox=box, last_frame=frame_index
            )
            results[box_index] = (track_id, box)

        return [results[index] for index in range(len(boxes))]
