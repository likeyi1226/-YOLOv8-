"""导出全部 ORM 模型，保证 Base.metadata 能发现所有表。"""
from app.models.access import AccessRegistration
from app.models.camera import Camera
from app.models.lab import Lab
from app.models.notification import Notification
from app.models.points import PointLog, PointRule
from app.models.rectification import RectificationLog, RectificationOrder
from app.models.rule import DetectRule
from app.models.user import User
from app.models.violation import ViolationRecord

__all__ = [
    "AccessRegistration",
    "Camera",
    "DetectRule",
    "Lab",
    "Notification",
    "PointLog",
    "PointRule",
    "RectificationLog",
    "RectificationOrder",
    "User",
    "ViolationRecord",
]
