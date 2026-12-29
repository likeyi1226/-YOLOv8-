from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import RectificationLog, RectificationOrder, ViolationRecord


def generate_order_no(now: datetime | None = None) -> str:
    now = now or datetime.now()
    return f"ZG{now:%Y%m%d}-{uuid4().hex[:8].upper()}"


def ensure_rectification_order(
    db: Session,
    violation: ViolationRecord,
    operator_id: int | None = None,
) -> RectificationOrder:
    """确认违规时调用：没有整改单则创建，待处理状态下同步责任人。"""
    order = db.scalar(
        select(RectificationOrder).where(
            RectificationOrder.violation_id == violation.id
        )
    )
    if order is not None:
        if order.status == "pending" and violation.user_id is not None:
            order.assignee_id = violation.user_id
        return order
    now = datetime.now()
    deadline_days = max(1, get_settings().rectification_deadline_days)
    order = RectificationOrder(
        violation_id=violation.id,
        order_no=generate_order_no(now),
        assignee_id=violation.user_id,
        status="pending",
        deadline=now + timedelta(days=deadline_days),
        created_at=now,
        updated_at=now,
    )
    db.add(order)
    db.flush()
    db.add(
        RectificationLog(
            order_id=order.id,
            from_status=None,
            to_status="pending",
            operator_id=operator_id,
            action="create",
            remark="违规确认后自动生成整改单",
            created_at=now,
        )
    )
    return order
