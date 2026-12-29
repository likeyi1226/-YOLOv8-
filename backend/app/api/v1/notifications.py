from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models import Notification, User
from app.schemas.common import Page
from app.schemas.notification import (
    MarkAllReadOut,
    NotificationOut,
    UnreadCountOut,
)

router = APIRouter(prefix="/notifications", tags=["消息通知"])


@router.get("", response_model=Page[NotificationOut], summary="我的通知列表")
def list_notifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    type: str | None = None,
    unread_only: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Page[NotificationOut]:
    conditions = [Notification.user_id == current_user.id]
    if type:
        conditions.append(Notification.type == type)
    if unread_only:
        conditions.append(Notification.read_at.is_(None))
    total = db.scalar(
        select(func.count(Notification.id)).where(*conditions)
    ) or 0
    rows = db.scalars(
        select(Notification)
        .where(*conditions)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=[NotificationOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/unread-count",
    response_model=UnreadCountOut,
    summary="未读通知数量",
)
def unread_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UnreadCountOut:
    count = db.scalar(
        select(func.count(Notification.id)).where(
            Notification.user_id == current_user.id,
            Notification.read_at.is_(None),
        )
    ) or 0
    return UnreadCountOut(unread_count=count)


@router.post(
    "/{notification_id}/read",
    response_model=NotificationOut,
    summary="标记单条通知已读",
)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> NotificationOut:
    notice = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == current_user.id,
        )
    )
    if notice is None:
        raise HTTPException(status_code=404, detail="通知不存在")
    if notice.read_at is None:
        notice.read_at = datetime.now()
        db.commit()
        db.refresh(notice)
    return NotificationOut.model_validate(notice)


@router.post(
    "/read-all",
    response_model=MarkAllReadOut,
    summary="全部标记已读",
)
def mark_all_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MarkAllReadOut:
    result = db.execute(
        update(Notification)
        .where(
            Notification.user_id == current_user.id,
            Notification.read_at.is_(None),
        )
        .values(read_at=datetime.now())
    )
    db.commit()
    return MarkAllReadOut(updated=result.rowcount or 0, unread_count=0)
