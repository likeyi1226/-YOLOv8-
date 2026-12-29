from __future__ import annotations

from pathlib import Path
from typing import Any

from app.schemas import Detection
from app.utils.device import resolve_device


class YoloDetector:
    """YOLO 检测器封装：把 ultralytics 结果统一成 Detection 列表。"""

    def __init__(
        self,
        model_path: str | Path,
        *,
        name: str,
        conf: float = 0.5,
        imgsz: int = 640,
        device: str = "auto",
        classes: list[int] | None = None,
    ) -> None:
        from ultralytics import YOLO

        path = Path(model_path)
        if not path.exists():
            raise FileNotFoundError(f"模型文件不存在: {path}")
        self.model_path = path
        self.name = name
        self.conf = conf
        self.imgsz = imgsz
        self.device = resolve_device(device)
        self.classes = classes
        self.model = YOLO(str(path), task="detect")
        self.loaded = True

    def predict(
        self,
        image: Any,
        *,
        conf: float | None = None,
        imgsz: int | None = None,
    ) -> list[Detection]:
        results = self.model.predict(
            source=image,
            conf=self.conf if conf is None else conf,
            imgsz=self.imgsz if imgsz is None else imgsz,
            device=self.device,
            classes=self.classes,
            verbose=False,
        )
        if not results:
            return []
        result = results[0]
        names = getattr(result, "names", None) or getattr(self.model, "names", None) or {}
        boxes = getattr(result, "boxes", None)
        if boxes is None:
            return []
        detections: list[Detection] = []
        for index in range(len(boxes)):
            class_id = int(boxes.cls[index].item())
            confidence = float(boxes.conf[index].item())
            x1, y1, x2, y2 = (float(v) for v in boxes.xyxy[index].tolist())
            class_name = names[class_id] if isinstance(names, dict) else names[class_id]
            detections.append(
                Detection(
                    model=self.name,
                    class_id=class_id,
                    class_name=str(class_name),
                    confidence=confidence,
                    bbox=(x1, y1, x2, y2),
                )
            )
        return detections
