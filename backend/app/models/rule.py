from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.base import TimestampMixin


class DetectRule(TimestampMixin, Base):
    __tablename__ = "detect_rule"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    lab_id: Mapped[int] = mapped_column(
        ForeignKey("lab.id", ondelete="CASCADE"), nullable=False, index=True
    )
    camera_id: Mapped[int | None] = mapped_column(
        ForeignKey("camera.id", ondelete="CASCADE"), nullable=True, unique=True
    )
    name: Mapped[str] = mapped_column(
        String(100), nullable=False, default="默认规则"
    )
    required_ppe: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    conf_threshold: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.5
    )
    confirm_frames: Mapped[int] = mapped_column(
        Integer, nullable=False, default=5
    )
    cooldown_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    danger_zone_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    intrusion_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
