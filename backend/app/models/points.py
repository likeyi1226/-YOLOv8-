from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.base import TimestampMixin


class PointRule(TimestampMixin, Base):
    __tablename__ = "point_rule"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    violation_type: Mapped[str] = mapped_column(
        String(30), nullable=False, unique=True
    )
    deduct_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overdue_extra_points: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    description: Mapped[str] = mapped_column(
        String(200), nullable=False, default=""
    )


class PointLog(Base):
    __tablename__ = "point_log"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("sys_user.id", ondelete="CASCADE"), nullable=False, index=True
    )
    change_value: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    violation_id: Mapped[int | None] = mapped_column(
        ForeignKey("violation_record.id", ondelete="SET NULL"), nullable=True
    )
    order_id: Mapped[int | None] = mapped_column(
        ForeignKey("rectification_order.id", ondelete="SET NULL"), nullable=True
    )
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    operator_id: Mapped[int | None] = mapped_column(
        ForeignKey("sys_user.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.now
    )
