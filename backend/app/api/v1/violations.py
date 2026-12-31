from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.db.session import get_db
from app.models import Camera, Lab, User, ViolationRecord
from app.schemas.common import Page
from app.schemas.violation import ViolationConfirm, ViolationIgnore, ViolationOut
from app.services.permissions import ensure_lab_manageable, managed_lab_ids
from app.services.points import apply_violation_deduction
from app.services.rectifications import ensure_rectification_order
from app.services.notifications import notify_violation_confirmed

router = APIRouter(prefix="/violations", tags=["违规记录"])


def build_violation_outs(
    db: Session, records: list[ViolationRecord]
) -> list[ViolationOut]:
    if not records:
        return []
    lab_ids = {record.lab_id for record in records}
    camera_ids = {record.camera_id for record in records if record.camera_id}
    user_ids = set()
    for record in records:
        if record.user_id:
            user_ids.add(record.user_id)
        if record.confirmed_by:
            user_ids.add(record.confirmed_by)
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
    return [
        ViolationOut(
            id=record.id,
            lab_id=record.lab_id,
            lab_name=lab_names.get(record.lab_id),
            camera_id=record.camera_id,
            camera_name=(
                camera_names.get(record.camera_id) if record.camera_id else None
            ),
            user_id=record.user_id,
            user_name=user_names.get(record.user_id) if record.user_id else None,
            type=record.type,
            confidence=record.confidence,
            source=record.source,
            snapshot_path=record.snapshot_path,
            snapshot_url=(
                f"/media/{record.snapshot_path}" if record.snapshot_path else None
            ),
            occurred_at=record.occurred_at,
            status=record.status,
            confirmed_by=record.confirmed_by,
            confirmer_name=(
                user_names.get(record.confirmed_by) if record.confirmed_by else None
            ),
            confirmed_at=record.confirmed_at,
            remark=record.remark,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )
        for record in records
    ]


def build_violation_out(db: Session, record: ViolationRecord) -> ViolationOut:
    return build_violation_outs(db, [record])[0]


@router.get("", response_model=Page[ViolationOut], summary="违规记录列表")
def list_violations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    lab_id: int | None = None,
    camera_id: int | None = None,
    type: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    source: str | None = None,
    user_id: int | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> Page[ViolationOut]:
    conditions = []
    if current_user.role == "lab_admin":
        ids = managed_lab_ids(db, current_user)
        if not ids:
            return Page(items=[], total=0, page=page, page_size=page_size)
        conditions.append(ViolationRecord.lab_id.in_(ids))
    if lab_id is not None:
        conditions.append(ViolationRecord.lab_id == lab_id)
    if camera_id is not None:
        conditions.append(ViolationRecord.camera_id == camera_id)
    if type:
        conditions.append(ViolationRecord.type == type)
    if status_filter:
        conditions.append(ViolationRecord.status == status_filter)
    if source:
        conditions.append(ViolationRecord.source == source)
    if user_id is not None:
        conditions.append(ViolationRecord.user_id == user_id)
    if start_time is not None:
        conditions.append(ViolationRecord.occurred_at >= start_time)
    if end_time is not None:
        conditions.append(ViolationRecord.occurred_at <= end_time)
    total = db.scalar(
        select(func.count(ViolationRecord.id)).where(*conditions)
    ) or 0
    records = db.scalars(
        select(ViolationRecord)
        .where(*conditions)
        .order_by(ViolationRecord.occurred_at.desc(), ViolationRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=build_violation_outs(db, list(records)),
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{violation_id}", response_model=ViolationOut, summary="违规记录详情")
def get_violation(
    violation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> ViolationOut:
    record = db.get(ViolationRecord, violation_id)
    if record is None:
        raise HTTPException(status_code=404, detail="违规记录不存在")
    ensure_lab_manageable(db, current_user, record.lab_id)
    return build_violation_out(db, record)


@router.put("/{violation_id}/confirm", response_model=ViolationOut, summary="确认违规并绑定责任人")
def confirm_violation(
    violation_id: int,
    payload: ViolationConfirm,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> ViolationOut:
    record = db.get(ViolationRecord, violation_id)
    if record is None:
        raise HTTPException(status_code=404, detail="违规记录不存在")
    ensure_lab_manageable(db, current_user, record.lab_id)
    if record.status == "ignored":
        raise HTTPException(status_code=400, detail="已忽略的违规不能确认")
    data = payload.model_dump(exclude_unset=True)
    old_status = record.status
    old_user_id = record.user_id
    new_user_id = data["user_id"] if "user_id" in data else record.user_id
    if (
        old_status == "confirmed"
        and old_user_id is not None
        and new_user_id != old_user_id
    ):
        raise HTTPException(
            status_code=400, detail="已确认违规不能更换责任人，仅可修改备注"
        )
    if "user_id" in data:
        user_id = data["user_id"]
        if user_id is not None:
            student = db.get(User, user_id)
            if student is None or student.role != "student":
                raise HTTPException(status_code=400, detail="责任人必须是学生账号")
        record.user_id = user_id
    if "remark" in data:
        record.remark = data["remark"]
    record.status = "confirmed"
    record.confirmed_by = current_user.id
    record.confirmed_at = datetime.now()
    order = ensure_rectification_order(db, record, current_user.id)
    point_log = apply_violation_deduction(db, record, current_user.id)
    should_notify = (
        record.user_id is not None
        and (
            old_status != "confirmed"
            or (old_user_id is None and record.user_id is not None)
        )
    )
    if should_notify and order.assignee_id == record.user_id:
        notify_violation_confirmed(
            db,
            record,
            order,
            deducted_points=abs(point_log.change_value) if point_log else 0,
            actor_id=current_user.id,
        )
    db.commit()
    db.refresh(record)
    return build_violation_out(db, record)


@router.put("/{violation_id}/ignore", response_model=ViolationOut, summary="忽略违规记录")
def ignore_violation(
    violation_id: int,
    payload: ViolationIgnore,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> ViolationOut:
    record = db.get(ViolationRecord, violation_id)
    if record is None:
        raise HTTPException(status_code=404, detail="违规记录不存在")
    ensure_lab_manageable(db, current_user, record.lab_id)
    if record.status == "confirmed":
        raise HTTPException(status_code=400, detail="已确认的违规不能忽略")
    data = payload.model_dump(exclude_unset=True)
    if "remark" in data:
        record.remark = data["remark"]
    record.status = "ignored"
    record.confirmed_by = current_user.id
    record.confirmed_at = datetime.now()
    db.commit()
    db.refresh(record)
    return build_violation_out(db, record)
