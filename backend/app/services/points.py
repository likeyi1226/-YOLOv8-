from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    Notification,
    PointLog,
    PointRule,
    RectificationOrder,
    User,
    ViolationRecord,
)
from app.services.notifications import notify_rectification_overdue_orders


def _maybe_notify_low_points(
    db: Session,
    user: User,
    before: int,
    after: int,
    biz_id: str,
    reason_text: str,
) -> None:
    threshold = get_settings().low_points_threshold
    if after < threshold <= before:
        db.add(
            Notification(
                user_id=user.id,
                title="安全积分预警",
                content=(
                    f"您的安全积分已从 {before} 分降至 {after} 分"
                    f"（预警线 {threshold} 分）。原因：{reason_text}。"
                    "请及时整改并遵守实验室安全规范。"
                ),
                type="points",
                biz_id=biz_id,
            )
        )


def apply_violation_deduction(
    db: Session,
    violation: ViolationRecord,
    operator_id: int | None = None,
) -> PointLog | None:
    """违规确认并绑定责任人时扣分；同一违规同一责任人只扣一次。"""
    if violation.user_id is None:
        return None
    user = db.get(User, violation.user_id)
    if user is None:
        return None
    existing = db.scalar(
        select(PointLog).where(
            PointLog.violation_id == violation.id,
            PointLog.user_id == user.id,
            PointLog.order_id.is_(None),
            PointLog.change_value < 0,
        )
    )
    if existing is not None:
        return None
    rule = db.scalar(
        select(PointRule).where(
            PointRule.violation_type == violation.type,
            PointRule.enabled.is_(True),
        )
    )
    if rule is None or rule.deduct_points <= 0:
        return None
    before = user.points_balance
    after = before - rule.deduct_points
    user.points_balance = after
    description = rule.description or violation.type
    log = PointLog(
        user_id=user.id,
        change_value=-rule.deduct_points,
        reason=f"违规扣分：{description}（违规#{violation.id}）",
        violation_id=violation.id,
        order_id=None,
        balance_after=after,
        operator_id=operator_id,
    )
    db.add(log)
    db.flush()
    _maybe_notify_low_points(
        db,
        user,
        before,
        after,
        f"violation:{violation.id}",
        f"违规#{violation.id} {description}",
    )
    return log


def settle_overdue_points(db: Session) -> dict:
    """对逾期未复核通过的整改单追加扣分；同一整改单只追加一次。"""
    now = datetime.now()
    orders = db.scalars(
        select(RectificationOrder).where(
            RectificationOrder.status.in_(["pending", "processing", "rectified"]),
            RectificationOrder.deadline.is_not(None),
            RectificationOrder.deadline < now,
            RectificationOrder.assignee_id.is_not(None),
        )
    ).all()
    settled = 0
    skipped = 0
    total_deducted = 0
    for order in orders:
        existing = db.scalar(
            select(PointLog).where(
                PointLog.order_id == order.id,
                PointLog.change_value < 0,
            )
        )
        if existing is not None:
            skipped += 1
            continue
        violation = db.get(ViolationRecord, order.violation_id)
        if violation is None:
            skipped += 1
            continue
        rule = db.scalar(
            select(PointRule).where(
                PointRule.violation_type == violation.type,
                PointRule.enabled.is_(True),
            )
        )
        if rule is None or rule.overdue_extra_points <= 0:
            skipped += 1
            continue
        user = db.get(User, order.assignee_id)
        if user is None:
            skipped += 1
            continue
        before = user.points_balance
        after = before - rule.overdue_extra_points
        user.points_balance = after
        description = rule.description or violation.type
        db.add(
            PointLog(
                user_id=user.id,
                change_value=-rule.overdue_extra_points,
                reason=(
                    f"逾期未整改追加扣分：{description}"
                    f"（整改单 {order.order_no}）"
                ),
                violation_id=violation.id,
                order_id=order.id,
                balance_after=after,
                operator_id=None,
            )
        )
        settled += 1
        total_deducted += rule.overdue_extra_points
        _maybe_notify_low_points(
            db,
            user,
            before,
            after,
            f"order:{order.id}",
            f"整改单 {order.order_no} 逾期未整改（{description}）",
        )
    overdue_notifications = notify_rectification_overdue_orders(db)
    db.commit()
    return {
        "settled_orders": settled,
        "skipped_orders": skipped,
        "deducted_points": total_deducted,
        "overdue_notifications": overdue_notifications,
    }
