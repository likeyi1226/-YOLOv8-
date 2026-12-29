from app.config import Settings, get_settings
from app.detectors.yolo_detector import YoloDetector


class PPEDetector(YoloDetector):
    """PPE 检测器：10 类防护装备 + 未佩戴负类，权重来自自训练 best.pt。"""

    def __init__(self, settings: Settings | None = None) -> None:
        settings = settings or get_settings()
        super().__init__(
            settings.ppe_model_path,
            name="ppe",
            conf=settings.ppe_conf,
            imgsz=settings.ppe_imgsz,
            device=settings.device,
        )
