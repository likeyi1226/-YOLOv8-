from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.v1.violations import build_violation_out
from app.core.deps import require_internal_token
from app.db.session import get_db
from app.models import Camera, Lab, ViolationRecord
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
