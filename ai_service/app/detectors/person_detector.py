from app.config import Settings, get_settings
from app.detectors.yolo_detector import YoloDetector


class PersonDetector(YoloDetector):
    """人员检测器：使用 COCO 预训练 yolov8n.pt，仅保留 person 类（class 0）。"""

    def __init__(self, settings: Settings | None = None) -> None:
        settings = settings or get_settings()
        super().__init__(
            settings.person_model_path,
            name="person",
            conf=settings.person_conf,
            imgsz=settings.person_imgsz,
            device=settings.device,
            classes=[settings.person_class_id],
        )
