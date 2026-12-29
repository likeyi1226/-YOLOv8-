from __future__ import annotations

from typing import Iterable

import numpy as np

from app.schemas import Detection


def _color_for(detection: Detection) -> tuple[int, int, int]:
    if detection.model == "person":
        return (76, 175, 80)  # green
    if detection.class_name.startswith("no_"):
        return (0, 0, 255)  # red
    return (0, 165, 255)  # orange


def annotate_frame(image: np.ndarray, detections: Iterable[Detection]) -> np.ndarray:
    """在帧上绘制检测框与标签，返回新图像（BGR）。"""
    import cv2

    canvas = image.copy()
    for detection in detections:
        x1, y1, x2, y2 = (int(round(v)) for v in detection.bbox)
        color = _color_for(detection)
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
        label = f"{detection.class_name} {detection.confidence:.2f}"
        (text_w, text_h), _ = cv2.getTextSize(
            label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
        )
        label_y = max(0, y1 - text_h - 6)
        cv2.rectangle(
            canvas,
            (x1, label_y),
            (x1 + text_w + 4, label_y + text_h + 6),
            color,
            -1,
        )
        cv2.putText(
            canvas,
            label,
            (x1 + 2, label_y + text_h + 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
    return canvas
