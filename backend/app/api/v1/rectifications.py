from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models import (
    Camera,
    Lab,
    RectificationLog,
    RectificationOrder,
    User,
    ViolationRecord,
)
from app.schemas.common import Page
from app.schemas.rectification import (
    RectificationAssignRequest,
    RectificationDetailOut,
    RectificationLogOut,
    RectificationOut,
    RectificationReviewRequest,
    RectificationStartRequest,
    RectificationSubmitRequest,
)
from app.services.notifications import (
    create_notification,
    notify_lab_managers,
    violation_type_label,
)
from app.services.permissions import ensure_lab_manageable, managed_lab_ids

router = APIRouter(prefix="/rectifications", tags=["整改复查"])


def _get_order(db: Session, order_id: int) -> tuple[RectificationOrder, ViolationRecord]:
    order = db.get(RectificationOrder, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="整改单不存在")
    violation = db.get(ViolationRecord, order.violation_id)
    if violation is None:
        raise HTTPException(status_code=404, detail="整改单关联的违规记录不存在")
    return order, violation


def _check_access(
    db: Session, user: User, order: RectificationOrder, violation: ViolationRecord
) -> None:
    if user.role == "student":
        if order.assignee_id != user.id:
            raise HTTPException(status_code=403, detail="无权访问该整改单")
        return
    ensure_lab_manageable(db, user, violation.lab_id)


def _build_outs(
    db: Session, orders: list[RectificationOrder], *, detail: bool = False
) -> list:
    if not orders:
        return []
    violation_ids = {order.violation_id for order in orders}
    violations = {
        violation.id: violation
        for violation in db.scalars(
            select(ViolationRecord).where(ViolationRecord.id.in_(violation_ids))
        ).all()
    }
    user_ids: set[int] = set()
    for order in orders:
        if order.assignee_id:
            user_ids.add(order.assignee_id)
        if order.reviewer_id:
            user_ids.add(order.reviewer_id)
    for violation in violations.values():
        if violation.confirmed_by:
            user_ids.add(violation.confirmed_by)

    logs_by_order: dict[int, list[RectificationLog]] = {}
    if detail:
        order_ids = [order.id for order in orders]
        logs = db.scalars(
            select(RectificationLog)
            .where(RectificationLog.order_id.in_(order_ids))
            .order_by(RectificationLog.id.asc())
        ).all()
        for log in logs:
            logs_by_order.setdefault(log.order_id, []).append(log)
            if log.operator_id:
                user_ids.add(log.operator_id)

    lab_ids = {violation.lab_id for violation in violations.values()}
    camera_ids = {
        violation.camera_id
        for violation in violations.values()
        if violation.camera_id
    }
    lab_names = (
        dict(db.execute(select(Lab.id, Lab.name).where(Lab.id.in_(lab_ids))).all())
        if lab_ids
        else {}
    )
    camera_names = (
        dict(
            db.execute(
                select(Camera.id, Camera.name).where(Camera.id.in_(camera_ids))
            ).all()
        )
        if camera_ids
        else {}
    )
    user_names: dict[int, str] = {}
    if user_ids:
        rows = db.execute(
            select(User.id, User.real_name, User.username).where(
                User.id.in_(user_ids)
            )
        ).all()
        user_names = {
            user_id: real_name or username
            for user_id, real_name, username in rows
        }

    results = []
    for order in orders:
        violation = violations.get(order.violation_id)
        if violation is None:
            continue
        overdue = bool(
            order.deadline is not None
            and order.status != "reviewed"
            and datetime.now() > order.deadline
        )
        base = RectificationOut(
            id=order.id,
            order_no=order.order_no,
            violation_id=order.violation_id,
            violation_type=violation.type,
            lab_id=violation.lab_id,
            lab_name=lab_names.get(violation.lab_id),
            camera_id=violation.camera_id,
            camera_name=(
                camera_names.get(violation.camera_id)
                if violation.camera_id
                else None
            ),
            snapshot_url=(
                f"/media/{violation.snapshot_path}"
                if violation.snapshot_path
                else None
            ),
            occurred_at=violation.occurred_at,
            assignee_id=order.assignee_id,
            assignee_name=(
                user_names.get(order.assignee_id) if order.assignee_id else None
            ),
            status=order.status,
            deadline=order.deadline,
            overdue=overdue,
            measures=order.measures,
            reviewer_id=order.reviewer_id,
            reviewer_name=(
                user_names.get(order.reviewer_id) if order.reviewer_id else None
            ),
            review_comment=order.review_comment,
            started_at=order.started_at,
            rectified_at=order.rectified_at,
            reviewed_at=order.reviewed_at,
            created_at=order.created_at,
            updated_at=order.updated_at,
        )
        if not detail:
            results.append(base)
            continue
        logs = logs_by_order.get(order.id, [])
        results.append(
            RectificationDetailOut(
                **base.model_dump(),
                logs=[
                    RectificationLogOut(
                        id=log.id,
                        order_id=log.order_id,
                        from_status=log.from_status,
                        to_status=log.to_status,
                        operator_id=log.operator_id,
                        operator_name=(
                            user_names.get(log.operator_id)
                            if log.operator_id
                            else None
                        ),
                        action=log.action,
                        remark=log.remark,
                        created_at=log.created_at,
                    )
                    for log in logs
                ],
                violation_remark=violation.remark,
                confirmed_by=violation.confirmed_by,
                confirmer_name=(
                    user_names.get(violation.confirmed_by)
                    if violation.confirmed_by
                    else None
                ),
                confirmed_at=violation.confirmed_at,
            )
        )
    return results


def _detail(db: Session, order: RectificationOrder) -> RectificationDetailOut:
    return _build_outs(db, [order], detail=True)[0]


def _notification_context(
    db: Session, order: RectificationOrder, violation: ViolationRecord
) -> tuple[str, str, str]:
    """返回（实验室名称、违规类型中文、责任人名称）供通知文案使用。"""
    lab = db.get(Lab, violation.lab_id)
    lab_name = lab.name if lab is not None else f"实验室#{violation.lab_id}"
    label = violation_type_label(violation.type)
    assignee = db.get(User, order.assignee_id) if order.assignee_id else None
    assignee_name = (
        (assignee.real_name or assignee.username) if assignee is not None else "责任人"
    )
    return lab_name, label, assignee_name


@router.get("", response_model=Page[RectificationOut], summary="整改单列表")
def list_rectifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    status_filter: str | None = Query(None, alias="status"),
    lab_id: int | None = None,
    assignee_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("admin", "lab_admin", "student")
    ),
) -> Page[RectificationOut]:
    conditions = []
    if current_user.role == "student":
        conditions.append(RectificationOrder.assignee_id == current_user.id)
    elif current_user.role == "lab_admin":
        ids = managed_lab_ids(db, current_user)
        if not ids:
            return Page(items=[], total=0, page=page, page_size=page_size)
        conditions.append(ViolationRecord.lab_id.in_(ids))
    if status_filter:
        conditions.append(RectificationOrder.status == status_filter)
    if lab_id is not None:
        conditions.append(ViolationRecord.lab_id == lab_id)
    if assignee_id is not None:
        conditions.append(RectificationOrder.assignee_id == assignee_id)
    total = db.scalar(
        select(func.count(RectificationOrder.id))
        .select_from(RectificationOrder)
        .join(
            ViolationRecord,
            RectificationOrder.violation_id == ViolationRecord.id,
        )
        .where(*conditions)
    ) or 0
    orders = db.scalars(
        select(RectificationOrder)
        .join(
            ViolationRecord,
            RectificationOrder.violation_id == ViolationRecord.id,
        )
        .where(*conditions)
        .order_by(
            RectificationOrder.created_at.desc(), RectificationOrder.id.desc()
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=_build_outs(db, list(orders)),
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{order_id}", response_model=RectificationDetailOut, summary="整改单详情")
def get_rectification(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("admin", "lab_admin", "student")
    ),
) -> RectificationDetailOut:
    order, violation = _get_order(db, order_id)
    _check_access(db, current_user, order, violation)
    return _detail(db, order)


@router.put("/{order_id}/assign", response_model=RectificationDetailOut, summary="指派责任人与截止时间")
def assign_rectification(
    order_id: int,
    payload: RectificationAssignRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> RectificationDetailOut:
    order, violation = _get_order(db, order_id)
    ensure_lab_manageable(db, current_user, violation.lab_id)
    if order.status == "reviewed":
        raise HTTPException(status_code=400, detail="已复核通过的整改单不能修改")
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="没有需要更新的内容")
    old_assignee_id = order.assignee_id
    old_deadline = order.deadline
    remark_parts = []
    action = "assign"
    if "assignee_id" in data:
        assignee_id = data["assignee_id"]
        if assignee_id is not None:
            assignee = db.get(User, assignee_id)
            if assignee is None or assignee.role != "student":
                raise HTTPException(status_code=400, detail="责任人必须是学生账号")
        order.assignee_id = assignee_id
        remark_parts.append(
            f"指派责任人ID={assignee_id}" if assignee_id else "取消责任人"
        )
    if "deadline" in data:
        order.deadline = data["deadline"]
        remark_parts.append("更新截止时间")
        if "assignee_id" not in data:
            action = "update_deadline"
    db.add(
        RectificationLog(
            order_id=order.id,
            from_status=order.status,
            to_status=order.status,
            operator_id=current_user.id,
            action=action,
            remark="；".join(remark_parts) or None,
        )
    )
    if order.assignee_id is not None:
        lab_name, label, assignee_name = _notification_context(
            db, order, violation
        )
        deadline_text = (
            order.deadline.strftime("%Y-%m-%d %H:%M")
            if order.deadline
            else "未设置"
        )
        if order.assignee_id != old_assignee_id:
            create_notification(
                db,
                user_id=order.assignee_id,
                title="新的整改任务",
                content=(
                    f"您有新的整改任务：整改单 {order.order_no}"
                    f"（{label}，实验室「{lab_name}」），"
                    f"请于 {deadline_text} 前完成整改并提交复核。"
                ),
                type="rectification",
                biz_id=f"rectification:{order.id}",
            )
        elif (
            order.deadline != old_deadline
            and order.assignee_id != current_user.id
        ):
            create_notification(
                db,
                user_id=order.assignee_id,
                title="整改截止时间调整",
                content=(
                    f"整改单 {order.order_no}（{label}）的截止时间"
                    f"已调整为 {deadline_text}，请及时处理。"
                ),
                type="rectification",
                biz_id=f"rectification:{order.id}",
            )
    db.commit()
    db.refresh(order)
    return _detail(db, order)


@router.post("/{order_id}/start", response_model=RectificationDetailOut, summary="开始处理")
def start_rectification(
    order_id: int,
    payload: RectificationStartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("admin", "lab_admin", "student")
    ),
) -> RectificationDetailOut:
    order, violation = _get_order(db, order_id)
    _check_access(db, current_user, order, violation)
    if order.status != "pending":
        raise HTTPException(status_code=400, detail="只有待处理的整改单可以开始处理")
    order.status = "processing"
    order.started_at = datetime.now()
    db.add(
        RectificationLog(
            order_id=order.id,
            from_status="pending",
            to_status="processing",
            operator_id=current_user.id,
            action="start",
            remark=payload.remark,
        )
    )
    lab_name, label, assignee_name = _notification_context(db, order, violation)
    notify_lab_managers(
        db,
        violation.lab_id,
        title="整改已开始处理",
        content=(
            f"整改单 {order.order_no}（{label}，实验室「{lab_name}」）"
            f"已由 {assignee_name} 开始处理。"
        ),
        type="rectification",
        biz_id=f"rectification:{order.id}",
        exclude_user_id=current_user.id,
    )
    db.commit()
    db.refresh(order)
    return _detail(db, order)


@router.post("/{order_id}/submit", response_model=RectificationDetailOut, summary="提交整改措施")
def submit_rectification(
    order_id: int,
    payload: RectificationSubmitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("admin", "lab_admin", "student")
    ),
) -> RectificationDetailOut:
    order, violation = _get_order(db, order_id)
    _check_access(db, current_user, order, violation)
    if order.status != "processing":
        raise HTTPException(status_code=400, detail="只有处理中的整改单可以提交整改")
    measures = payload.measures.strip()
    if not measures:
        raise HTTPException(status_code=400, detail="整改措施不能为空")
    order.measures = measures
    order.status = "rectified"
    order.rectified_at = datetime.now()
    db.add(
        RectificationLog(
            order_id=order.id,
            from_status="processing",
            to_status="rectified",
            operator_id=current_user.id,
            action="rectify",
            remark=payload.remark,
        )
    )
    lab_name, label, assignee_name = _notification_context(db, order, violation)
    notify_lab_managers(
        db,
        violation.lab_id,
        title="整改待复核",
        content=(
            f"整改单 {order.order_no}（{label}，实验室「{lab_name}」）"
            f"已由 {assignee_name} 提交整改措施，请及时复核。"
        ),
        type="rectification",
        biz_id=f"rectification:{order.id}",
        exclude_user_id=current_user.id,
    )
    db.commit()
    db.refresh(order)
    return _detail(db, order)


@router.post("/{order_id}/review", response_model=RectificationDetailOut, summary="复核整改")
def review_rectification(
    order_id: int,
    payload: RectificationReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> RectificationDetailOut:
    order, violation = _get_order(db, order_id)
    ensure_lab_manageable(db, current_user, violation.lab_id)
    if order.status != "rectified":
        raise HTTPException(status_code=400, detail="只有已整改的整改单可以复核")
    order.reviewer_id = current_user.id
    order.review_comment = payload.comment
    if payload.approved:
        order.status = "reviewed"
        order.reviewed_at = datetime.now()
        action = "review_pass"
        target_status = "reviewed"
    else:
        order.status = "processing"
        order.rectified_at = None
        order.reviewed_at = None
        action = "review_reject"
        target_status = "processing"
    db.add(
        RectificationLog(
            order_id=order.id,
            from_status="rectified",
            to_status=target_status,
            operator_id=current_user.id,
            action=action,
            remark=payload.comment,
        )
    )
    if order.assignee_id is not None and order.assignee_id != current_user.id:
        lab_name, label, assignee_name = _notification_context(
            db, order, violation
        )
        comment_text = (
            f"复核意见：{payload.comment}。" if payload.comment else ""
        )
        if payload.approved:
            create_notification(
                db,
                user_id=order.assignee_id,
                title="整改复核通过",
                content=(
                    f"整改单 {order.order_no}（{label}，实验室「{lab_name}」）"
                    f"已复核通过，感谢配合。{comment_text}"
                ),
                type="rectification",
                biz_id=f"rectification:{order.id}",
            )
        else:
            create_notification(
                db,
                user_id=order.assignee_id,
                title="整改复核驳回",
                content=(
                    f"整改单 {order.order_no}（{label}，实验室「{lab_name}」）"
                    f"复核未通过，请修改整改措施后重新提交。{comment_text}"
                ),
                type="rectification",
                biz_id=f"rectification:{order.id}",
            )
    db.commit()
    db.refresh(order)
    return _detail(db, order)
