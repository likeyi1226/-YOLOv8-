from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.violations import build_violation_out
from app.core.deps import require_internal_token
from app.db.session import get_db
from app.models import AccessRegistration, Camera, Lab, ViolationRecord
from app.schemas.access import AccessStatusOut
from app.schemas.violation import ViolationInternalCreate, ViolationOut

router = APIRouter(prefix="/internal", tags=["内部接口"])

ALLOWED_VIOLATION_TYPES = {
    "no_goggles",
    "no_glove",
    "no_mask",
    "no_shoes",
    "no_helmet",
    "no_coat",
    "intrusion",
    "unauthorized_entry",
}


@router.post(
    "/violations",
    response_model=ViolationOut,
    status_code=status.HTTP_201_CREATED,
    summary="AI 服务上报违规记录",
)
def create_violation_internal(
    payload: ViolationInternalCreate,
    db: Session = Depends(get_db),
    _: None = Depends(require_internal_token),
) -> ViolationOut:
    lab = db.get(Lab, payload.lab_id)
    if lab is None:
        raise HTTPException(status_code=404, detail="实验室不存在")
    if payload.camera_id is not None:
        camera = db.get(Camera, payload.camera_id)
        if camera is None:
            raise HTTPException(status_code=404, detail="摄像头不存在")
        if camera.lab_id != payload.lab_id:
            raise HTTPException(status_code=400, detail="摄像头不属于该实验室")
    if payload.type not in ALLOWED_VIOLATION_TYPES:
        raise HTTPException(status_code=400, detail="不支持的违规类型")
    record = ViolationRecord(
        lab_id=payload.lab_id,
        camera_id=payload.camera_id,
        type=payload.type,
        confidence=payload.confidence,
        source=payload.source,
        snapshot_path=payload.snapshot_path,
        occurred_at=payload.occurred_at or datetime.now(),
        status="pending",
        remark=payload.remark,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return build_violation_out(db, record)


@router.get(
    "/labs/{lab_id}/access-status",
    response_model=AccessStatusOut,
    summary="查询实验室当前准入状态（供 AI 服务判断未登记进入）",
)
def get_access_status(
    lab_id: int,
    db: Session = Depends(get_db),
    _: None = Depends(require_internal_token),
) -> AccessStatusOut:
    lab = db.get(Lab, lab_id)
    if lab is None:
        raise HTTPException(status_code=404, detail="实验室不存在")
    now = datetime.now()
    now_time = now.time()
    if lab.status != "active":
        lab_open = False
    elif lab.open_start <= lab.open_end:
        lab_open = lab.open_start <= now_time <= lab.open_end
    else:
        lab_open = now_time >= lab.open_start or now_time <= lab.open_end
    valid_count = db.scalar(
        select(func.count(AccessRegistration.id)).where(
            AccessRegistration.lab_id == lab_id,
            AccessRegistration.status.in_(["approved", "checked_in"]),
            AccessRegistration.start_time <= now,
            AccessRegistration.end_time >= now,
        )
    ) or 0
    checked_in_count = db.scalar(
        select(func.count(AccessRegistration.id)).where(
            AccessRegistration.lab_id == lab_id,
            AccessRegistration.status == "checked_in",
            AccessRegistration.end_time >= now,
        )
    ) or 0
    allowed = bool(lab_open and valid_count > 0)
    if lab.status != "active":
        reason = "实验室当前未启用"
    elif not lab_open:
        reason = "实验室当前不在开放时段"
    elif valid_count == 0:
        reason = "当前没有有效的准入预约"
    else:
        reason = "存在有效预约"
    return AccessStatusOut(
        lab_id=lab.id,
        lab_name=lab.name,
        allowed=allowed,
        lab_open=lab_open,
        valid_registration_count=valid_count,
        checked_in_count=checked_in_count,
        current_time=now,
        open_start=lab.open_start,
        open_end=lab.open_end,
        reason=reason,
    )
