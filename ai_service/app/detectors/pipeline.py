from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

from app.config import Settings, get_settings
from app.detectors.person_detector import PersonDetector
from app.detectors.ppe_detector import PPEDetector
from app.schemas import Detection, FrameResult, HealthResponse, ModelInfo
from app.utils.device import resolve_device


def load_image(source: Any) -> np.ndarray:
    """读取图片路径或直接使用 numpy 图像（BGR）。"""
    if isinstance(source, np.ndarray):
        return source
    path = Path(source)
    if not path.exists():
        raise FileNotFoundError(f"图片不存在: {path}")
    import cv2

    # Windows 下 cv2.imread 不支持含中文的路径；用 np.fromfile + imdecode 兼容
    try:
        buffer = np.fromfile(str(path), dtype=np.uint8)
        image = cv2.imdecode(buffer, cv2.IMREAD_COLOR) if buffer.size else None
    except Exception:
        image = None
    if image is None:
        image = cv2.imread(str(path))
    if image is None:
        raise ValueError(f"无法读取图片: {path}")
    return image


class DetectionPipeline:
    """双模型检测流水线：PPE 模型 + COCO 人员模型。"""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        ppe_detector: Any | None = None,
        person_detector: Any | None = None,
        auto_load: bool = False,
    ) -> None:
        self.settings = settings or get_settings()
        self._ppe_detector = ppe_detector
        self._person_detector = person_detector
        self._lock = threading.Lock()
        if auto_load:
            self.ensure_loaded()

    @property
    def loaded(self) -> bool:
        return self._ppe_detector is not None and self._person_detector is not None

    def ensure_loaded(self) -> None:
        if self._ppe_detector is None:
            self._ppe_detector = PPEDetector(self.settings)
        if self._person_detector is None:
            self._person_detector = PersonDetector(self.settings)

    def health(self) -> HealthResponse:
        return HealthResponse(
            status="ok",
            app=self.settings.app_name,
            version=self.settings.app_version,
            device=str(resolve_device(self.settings.device)),
            models=[
                ModelInfo(
                    name="ppe",
                    path=str(self.settings.ppe_model_path),
                    exists=self.settings.ppe_model_path.exists(),
                    loaded=self._ppe_detector is not None,
                ),
                ModelInfo(
                    name="person",
                    path=str(self.settings.person_model_path),
                    exists=self.settings.person_model_path.exists(),
                    loaded=self._person_detector is not None,
                ),
            ],
        )

    def detect_frame(
        self,
        image: Any,
        *,
        conf_ppe: float | None = None,
        conf_person: float | None = None,
        include_ppe: bool = True,
        include_person: bool = True,
    ) -> FrameResult:
        """对单帧图片执行检测，返回统一格式结果。"""
        frame = load_image(image)
        height, width = frame.shape[:2]
        started = time.perf_counter()
        detections: list[Detection] = []
        with self._lock:
            if include_ppe or include_person:
                self.ensure_loaded()
            if include_person and self._person_detector is not None:
                detections.extend(
                    self._person_detector.predict(frame, conf=conf_person)
                )
            if include_ppe and self._ppe_detector is not None:
                detections.extend(self._ppe_detector.predict(frame, conf=conf_ppe))
        detections.sort(key=lambda item: item.confidence, reverse=True)
        person_count = sum(1 for item in detections if item.model == "person")
        ppe_count = len(detections) - person_count
        return FrameResult(
            width=width,
            height=height,
            person_count=person_count,
            ppe_count=ppe_count,
            detections=detections,
            elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
        )
