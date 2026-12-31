from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.db.session import get_db
from app.models import AccessRegistration, Lab, User
from app.schemas.access import AccessCreate, AccessOut, AccessReviewRequest
from app.schemas.common import Page
from app.services.permissions import ensure_lab_manageable, managed_lab_ids

router = APIRouter(prefix="/access-registrations", tags=["准入登记"])


def build_access_outs(
    db: Session, records: list[AccessRegistration]
) -> list[AccessOut]:
    if not records:
        return []
    user_ids = {record.user_id for record in records}
    user_ids.update(
        record.approver_id for record in records if record.approver_id
    )
    lab_ids = {record.lab_id for record in records}
    user_rows = db.execute(
        select(User.id, User.real_name, User.username, User.student_no).where(
            User.id.in_(user_ids)
        )
    ).all()
    users = {
        user_id: (real_name, username, student_no)
        for user_id, real_name, username, student_no in user_rows
    }
    lab_names = (
        dict(db.execute(select(Lab.id, Lab.name).where(Lab.id.in_(lab_ids))).all())
        if lab_ids
        else {}
    )
    results = []
    for record in records:
        user_info = users.get(record.user_id, ("", "", None))
        approver_info = users.get(record.approver_id, ("", "", None))
        results.append(
            AccessOut(
                id=record.id,
                user_id=record.user_id,
                user_name=user_info[0] or user_info[1],
                username=user_info[1],
                student_no=user_info[2],
                lab_id=record.lab_id,
                lab_name=lab_names.get(record.lab_id),
                purpose=record.purpose,
                start_time=record.start_time,
                end_time=record.end_time,
                status=record.status,
                approver_id=record.approver_id,
                approver_name=(
                    (approver_info[0] or approver_info[1])
                    if record.approver_id
                    else None
                ),
                approved_at=record.approved_at,
                checkin_time=record.checkin_time,
                checkout_time=record.checkout_time,
                created_at=record.created_at,
                updated_at=record.updated_at,
            )
        )
    return results


def _get_record(db: Session, record_id: int) -> AccessRegistration:
    record = db.get(AccessRegistration, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="准入登记记录不存在")
    return record


@router.get("", response_model=Page[AccessOut], summary="准入登记列表")
def list_access_registrations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    status_filter: str | None = Query(None, alias="status"),
    lab_id: int | None = None,
    user_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("admin", "lab_admin", "student")
    ),
) -> Page[AccessOut]:
    conditions = []
    if current_user.role == "student":
        conditions.append(AccessRegistration.user_id == current_user.id)
    else:
        if current_user.role == "lab_admin":
            ids = managed_lab_ids(db, current_user)
            if not ids:
                return Page(items=[], total=0, page=page, page_size=page_size)
            conditions.append(AccessRegistration.lab_id.in_(ids))
        if user_id is not None:
            conditions.append(AccessRegistration.user_id == user_id)
    if status_filter:
        conditions.append(AccessRegistration.status == status_filter)
    if lab_id is not None:
        conditions.append(AccessRegistration.lab_id == lab_id)
    total = db.scalar(
        select(func.count(AccessRegistration.id)).where(*conditions)
    ) or 0
    records = db.scalars(
        select(AccessRegistration)
        .where(*conditions)
        .order_by(
            AccessRegistration.start_time.desc(), AccessRegistration.id.desc()
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=build_access_outs(db, list(records)),
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "",
    response_model=AccessOut,
    status_code=201,
    summary="学生提交准入申请",
)
def create_access_registration(
    payload: AccessCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("student")),
) -> AccessOut:
    lab = db.get(Lab, payload.lab_id)
    if lab is None:
        raise HTTPException(status_code=404, detail="实验室不存在")
    if lab.status != "active":
        raise HTTPException(status_code=400, detail="实验室当前未启用")
    record = AccessRegistration(
        user_id=current_user.id,
        lab_id=payload.lab_id,
        purpose=payload.purpose,
        start_time=payload.start_time,
        end_time=payload.end_time,
        status="pending",
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return build_access_outs(db, [record])[0]


@router.post(
    "/{record_id}/review",
    response_model=AccessOut,
    summary="审批准入申请",
)
def review_access_registration(
    record_id: int,
    payload: AccessReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> AccessOut:
    record = _get_record(db, record_id)
    ensure_lab_manageable(db, current_user, record.lab_id)
    if record.status != "pending":
        raise HTTPException(status_code=400, detail="该申请已经处理过")
    lab = db.get(Lab, record.lab_id)
    if payload.approved and (lab is None or lab.status != "active"):
        raise HTTPException(
            status_code=400, detail="实验室当前未启用，不能通过准入申请"
        )
    record.status = "approved" if payload.approved else "rejected"
    record.approver_id = current_user.id
    record.approved_at = datetime.now()
    db.commit()
    db.refresh(record)
    return build_access_outs(db, [record])[0]


@router.post(
    "/{record_id}/cancel",
    response_model=AccessOut,
    summary="取消准入申请",
)
def cancel_access_registration(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("student")),
) -> AccessOut:
    record = _get_record(db, record_id)
    if record.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权操作该准入申请")
    if record.status not in ("pending", "approved"):
        raise HTTPException(status_code=400, detail="当前状态不能取消")
    record.status = "cancelled"
    db.commit()
    db.refresh(record)
    return build_access_outs(db, [record])[0]


@router.post(
    "/{record_id}/checkin",
    response_model=AccessOut,
    summary="预约签到",
)
def checkin_access_registration(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("student")),
) -> AccessOut:
    record = _get_record(db, record_id)
    if record.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权操作该准入申请")
    if record.status != "approved":
        raise HTTPException(status_code=400, detail="只有已通过的预约可以签到")
    lab = db.get(Lab, record.lab_id)
    if lab is None or lab.status != "active":
        raise HTTPException(status_code=400, detail="实验室当前未启用，不能签到")
    now = datetime.now()
    if not (record.start_time <= now <= record.end_time):
        raise HTTPException(status_code=400, detail="不在有效预约时段内")
    record.status = "checked_in"
    record.checkin_time = now
    db.commit()
    db.refresh(record)
    return build_access_outs(db, [record])[0]


@router.post(
    "/{record_id}/checkout",
    response_model=AccessOut,
    summary="预约签退",
)
def checkout_access_registration(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("student")),
) -> AccessOut:
    record = _get_record(db, record_id)
    if record.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权操作该准入申请")
    if record.status != "checked_in":
        raise HTTPException(status_code=400, detail="当前状态不能签退")
    record.status = "checked_out"
    record.checkout_time = datetime.now()
    db.commit()
    db.refresh(record)
    return build_access_outs(db, [record])[0]
