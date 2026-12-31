"""站内通知：创建、按实验室通知管理员、违规/整改/超期事件通知。"""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Lab,
    Notification,
    RectificationOrder,
    User,
    ViolationRecord,
)

VIOLATION_TYPE_LABELS = {
    "intrusion": "危险区域入侵",
    "no_goggles": "未佩戴护目镜",
    "no_glove": "未佩戴手套",
    "no_mask": "未佩戴口罩",
    "no_shoes": "未穿防护鞋",
    "no_helmet": "未佩戴安全帽",
    "no_coat": "未穿实验服",
    "unauthorized_entry": "未登记进入实验室",
}


def violation_type_label(code: str) -> str:
    return VIOLATION_TYPE_LABELS.get(code, code)


def _format_time(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M") if value else "未设置"


def create_notification(
    db: Session,
    *,
    user_id: int | None,
    title: str,
    content: str,
    type: str = "system",
    biz_id: str | None = None,
) -> Notification | None:
    """写入一条站内通知（不提交事务，由调用方统一 commit）。"""
    if user_id is None:
        return None
    notification = Notification(
        user_id=user_id,
        title=title,
        content=content,
        type=type,
        biz_id=biz_id,
    )
    db.add(notification)
    return notification


def _notification_exists(
    db: Session, *, user_id: int, biz_id: str, title: str | None = None
) -> bool:
    conditions = [
        Notification.user_id == user_id,
        Notification.biz_id == biz_id,
    ]
    if title:
        conditions.append(Notification.title == title)
    return db.scalar(select(Notification.id).where(*conditions)) is not None


def notify_lab_managers(
    db: Session,
    lab_id: int,
    *,
    title: str,
    content: str,
    type: str = "rectification",
    biz_id: str | None = None,
    exclude_user_id: int | None = None,
    skip_existing: bool = False,
) -> list[Notification]:
    """通知该实验室负责人与系统管理员；可选排除操作人自己。"""
    lab = db.get(Lab, lab_id)
    receiver_ids: set[int] = set()
    if lab is not None and lab.manager_id:
        receiver_ids.add(lab.manager_id)
    admin_ids = db.scalars(
        select(User.id).where(
            User.role == "admin", User.is_active.is_(True)
        )
    ).all()
    receiver_ids.update(admin_ids)
    receiver_ids.discard(exclude_user_id)
    created: list[Notification] = []
    for user_id in sorted(receiver_ids):
        if (
            skip_existing
            and biz_id
            and _notification_exists(db, user_id=user_id, biz_id=biz_id)
        ):
            continue
        notice = create_notification(
            db,
            user_id=user_id,
            title=title,
            content=content,
            type=type,
            biz_id=biz_id,
        )
        if notice is not None:
            created.append(notice)
    return created


def notify_violation_confirmed(
    db: Session,
    violation: ViolationRecord,
    order: RectificationOrder,
    *,
    deducted_points: int = 0,
    actor_id: int | None = None,
) -> None:
    """违规确认并绑定责任人后，通知责任人并提醒实验室管理员跟进。"""
    if violation.user_id is None:
        return
    lab = db.get(Lab, violation.lab_id)
    lab_name = lab.name if lab is not None else f"实验室#{violation.lab_id}"
    label = violation_type_label(violation.type)
    deduct_text = (
        f"，已扣除安全积分 {deducted_points} 分" if deducted_points > 0 else ""
    )
    create_notification(
        db,
        user_id=violation.user_id,
        title="违规确认通知",
        content=(
            f"您在「{lab_name}」的「{label}」行为已被确认"
            f"（违规#{violation.id}）{deduct_text}。"
            "请及时登录系统查看并按要求完成整改。"
        ),
        type="violation",
        biz_id=f"violation:{violation.id}",
    )
    create_notification(
        db,
        user_id=violation.user_id,
        title="新的整改任务",
        content=(
            f"整改单 {order.order_no} 已生成（{label}），"
            f"请于 {_format_time(order.deadline)} 前完成整改并提交复核。"
        ),
        type="rectification",
        biz_id=f"rectification:{order.id}",
    )
    assignee = db.get(User, violation.user_id)
    assignee_name = (
        (assignee.real_name or assignee.username) if assignee else "责任人"
    )
    notify_lab_managers(
        db,
        violation.lab_id,
        title="违规告警：待跟进整改",
        content=(
            f"实验室「{lab_name}」新增已确认违规（违规#{violation.id}，{label}），"
            f"责任人：{assignee_name}，已自动生成整改单 {order.order_no}，"
            "请及时跟进整改与复核。"
        ),
        type="violation",
        biz_id=f"violation:{violation.id}",
        exclude_user_id=actor_id,
    )


def notify_rectification_overdue_orders(db: Session) -> int:
    """扫描逾期未闭环整改单，为责任人/管理员写入一次性逾期通知。"""
    now = datetime.now()
    orders = db.scalars(
        select(RectificationOrder).where(
            RectificationOrder.status.in_(["pending", "processing", "rectified"]),
            RectificationOrder.deadline.is_not(None),
            RectificationOrder.deadline < now,
            RectificationOrder.assignee_id.is_not(None),
        )
    ).all()
    notified = 0
    for order in orders:
        biz_id = f"overdue:order:{order.id}"
        violation = db.get(ViolationRecord, order.violation_id)
        label = (
            violation_type_label(violation.type)
            if violation is not None
            else "违规整改"
        )
        lab_id = violation.lab_id if violation is not None else None
        lab = db.get(Lab, lab_id) if lab_id is not None else None
        lab_name = lab.name if lab is not None else "实验室"
        deadline_text = _format_time(order.deadline)
        if order.assignee_id and not _notification_exists(
            db, user_id=order.assignee_id, biz_id=biz_id
        ):
            create_notification(
                db,
                user_id=order.assignee_id,
                title="整改单已逾期",
                content=(
                    f"您在「{lab_name}」的整改单 {order.order_no}（{label}）"
                    f"已超过截止时间 {deadline_text}，请尽快完成整改并提交复核。"
                ),
                type="rectification",
                biz_id=biz_id,
            )
            notified += 1
        if lab_id is not None:
            managers = notify_lab_managers(
                db,
                lab_id,
                title="整改单逾期提醒",
                content=(
                    f"实验室「{lab_name}」的整改单 {order.order_no}（{label}）"
                    f"已超过截止时间 {deadline_text}，责任人尚未完成闭环。"
                ),
                type="rectification",
                biz_id=biz_id,
                exclude_user_id=order.assignee_id,
                skip_existing=True,
            )
            notified += len(managers)
        db.flush()
    return notified
