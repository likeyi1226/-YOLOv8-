from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models import PointLog, PointRule, User
from app.schemas.common import Page
from app.schemas.points import (
    MyPointsOut,
    PointLogOut,
    PointRuleOut,
    PointRuleUpdate,
    PointsSummaryOut,
    StudentPointsOut,
)
from app.services.points import settle_overdue_points

router = APIRouter(prefix="/points", tags=["安全积分"])


def _build_log_outs(db: Session, logs: list[PointLog]) -> list[PointLogOut]:
    if not logs:
        return []
    user_ids = {log.user_id for log in logs}
    user_ids.update(log.operator_id for log in logs if log.operator_id)
    rows = db.execute(
        select(User.id, User.real_name, User.username).where(
            User.id.in_(user_ids)
        )
    ).all()
    names = {
        user_id: real_name or username
        for user_id, real_name, username in rows
    }
    return [
        PointLogOut(
            id=log.id,
            user_id=log.user_id,
            user_name=names.get(log.user_id),
            change_value=log.change_value,
            reason=log.reason,
            violation_id=log.violation_id,
            order_id=log.order_id,
            balance_after=log.balance_after,
            operator_id=log.operator_id,
            operator_name=(
                names.get(log.operator_id) if log.operator_id else None
            ),
            created_at=log.created_at,
        )
        for log in logs
    ]


@router.get(
    "/rules",
    response_model=list[PointRuleOut],
    summary="积分规则列表",
)
def list_point_rules(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "lab_admin")),
) -> list[PointRuleOut]:
    rules = db.scalars(select(PointRule).order_by(PointRule.id)).all()
    return [PointRuleOut.model_validate(rule) for rule in rules]


@router.put(
    "/rules/{rule_id}",
    response_model=PointRuleOut,
    summary="修改积分规则",
)
def update_point_rule(
    rule_id: int,
    payload: PointRuleUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> PointRuleOut:
    rule = db.get(PointRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="积分规则不存在")
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        if value is None:
            continue
        setattr(rule, field, value)
    db.commit()
    db.refresh(rule)
    return PointRuleOut.model_validate(rule)


@router.get(
    "/students",
    response_model=Page[StudentPointsOut],
    summary="学生积分列表",
)
def list_student_points(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    low_only: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "lab_admin")),
) -> Page[StudentPointsOut]:
    threshold = get_settings().low_points_threshold
    conditions = [User.role == "student"]
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        conditions.append(
            or_(
                User.username.like(kw),
                User.real_name.like(kw),
                User.student_no.like(kw),
            )
        )
    if low_only:
        conditions.append(User.points_balance < threshold)
    total = db.scalar(select(func.count(User.id)).where(*conditions)) or 0
    users = db.scalars(
        select(User)
        .where(*conditions)
        .order_by(User.points_balance.desc(), User.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=[
            StudentPointsOut(
                id=user.id,
                username=user.username,
                real_name=user.real_name,
                student_no=user.student_no,
                points_balance=user.points_balance,
                low=user.points_balance < threshold,
                is_active=user.is_active,
            )
            for user in users
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/summary",
    response_model=PointsSummaryOut,
    summary="积分概况",
)
def points_summary(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "lab_admin")),
) -> PointsSummaryOut:
    threshold = get_settings().low_points_threshold
    student_count = db.scalar(
        select(func.count(User.id)).where(User.role == "student")
    ) or 0
    low_count = db.scalar(
        select(func.count(User.id)).where(
            User.role == "student", User.points_balance < threshold
        )
    ) or 0
    return PointsSummaryOut(
        threshold=threshold,
        student_count=student_count,
        low_count=low_count,
    )


@router.get(
    "/ledger",
    response_model=Page[PointLogOut],
    summary="积分台账",
)
def point_ledger(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user_id: int | None = None,
    violation_id: int | None = None,
    order_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("admin", "lab_admin", "student")
    ),
) -> Page[PointLogOut]:
    conditions = []
    if current_user.role == "student":
        conditions.append(PointLog.user_id == current_user.id)
    elif user_id is not None:
        conditions.append(PointLog.user_id == user_id)
    if violation_id is not None:
        conditions.append(PointLog.violation_id == violation_id)
    if order_id is not None:
        conditions.append(PointLog.order_id == order_id)
    total = db.scalar(
        select(func.count(PointLog.id)).where(*conditions)
    ) or 0
    logs = db.scalars(
        select(PointLog)
        .where(*conditions)
        .order_by(PointLog.created_at.desc(), PointLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=_build_log_outs(db, list(logs)),
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/me",
    response_model=MyPointsOut,
    summary="我的积分",
)
def my_points(
    current_user: User = Depends(get_current_user),
) -> MyPointsOut:
    threshold = get_settings().low_points_threshold
    return MyPointsOut(
        user_id=current_user.id,
        username=current_user.username,
        real_name=current_user.real_name,
        student_no=current_user.student_no,
        points_balance=current_user.points_balance,
        threshold=threshold,
        low=current_user.points_balance < threshold,
    )


@router.post(
    "/settle-overdue",
    summary="结算逾期整改追加扣分",
)
def settle_overdue(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> dict:
    return settle_overdue_points(db)
