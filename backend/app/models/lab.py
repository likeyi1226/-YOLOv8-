from datetime import time

from sqlalchemy import ForeignKey, String, Time
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.base import TimestampMixin


class Lab(TimestampMixin, Base):
    __tablename__ = "lab"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    location: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    manager_id: Mapped[int | None] = mapped_column(
        ForeignKey("sys_user.id", ondelete="SET NULL"), nullable=True
    )
    open_start: Mapped[time] = mapped_column(
        Time, nullable=False, default=time(8, 0)
    )
    open_end: Mapped[time] = mapped_column(
        Time, nullable=False, default=time(22, 0)
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active"
    )
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
