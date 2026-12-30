from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.db.session import get_db
from app.models import Camera, DetectRule, Lab, User
from app.schemas.camera import (
    CameraCreate,
    CameraOut,
    CameraUpdate,
    validate_camera_source,
)
from app.schemas.common import Message, Page
from app.services.permissions import ensure_lab_manageable, managed_lab_ids

router = APIRouter(prefix="/cameras", tags=["摄像头管理"])


def _camera_out(camera: Camera, lab_name: str | None = None) -> CameraOut:
    return CameraOut(
        id=camera.id,
        lab_id=camera.lab_id,
        lab_name=lab_name,
        name=camera.name,
        stream_url=camera.stream_url,
        source_type=camera.source_type,
        status=camera.status,
        created_at=camera.created_at,
        updated_at=camera.updated_at,
    )


@router.get("", response_model=Page[CameraOut], summary="摄像头列表")
def list_cameras(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    lab_id: int | None = None,
    keyword: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> Page[CameraOut]:
    conditions = []
    if current_user.role == "lab_admin":
        ids = managed_lab_ids(db, current_user)
        if not ids:
            return Page(items=[], total=0, page=page, page_size=page_size)
        conditions.append(Camera.lab_id.in_(ids))
    if lab_id is not None:
        conditions.append(Camera.lab_id == lab_id)
    if keyword and keyword.strip():
        conditions.append(Camera.name.like(f"%{keyword.strip()}%"))
    total = db.scalar(select(func.count(Camera.id)).where(*conditions)) or 0
    cameras = db.scalars(
        select(Camera)
        .where(*conditions)
        .order_by(Camera.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    lab_ids = {camera.lab_id for camera in cameras}
    lab_names = (
        dict(db.execute(select(Lab.id, Lab.name).where(Lab.id.in_(lab_ids))).all())
        if lab_ids
        else {}
    )
    return Page(
        items=[_camera_out(cam, lab_names.get(cam.lab_id)) for cam in cameras],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=CameraOut, status_code=status.HTTP_201_CREATED, summary="新增摄像头")
def create_camera(
    payload: CameraCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> CameraOut:
    lab = ensure_lab_manageable(db, current_user, payload.lab_id)
    try:
        validate_camera_source(payload.source_type, payload.stream_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    camera = Camera(**payload.model_dump())
    db.add(camera)
    db.commit()
    db.refresh(camera)
    return _camera_out(camera, lab.name)


@router.put("/{camera_id}", response_model=CameraOut, summary="修改摄像头")
def update_camera(
    camera_id: int,
    payload: CameraUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> CameraOut:
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise HTTPException(status_code=404, detail="摄像头不存在")
    ensure_lab_manageable(db, current_user, camera.lab_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("lab_id") is not None and data["lab_id"] != camera.lab_id:
        ensure_lab_manageable(db, current_user, data["lab_id"])
    new_source_type = data.get("source_type") or camera.source_type
    new_stream_url = (
        data["stream_url"]
        if data.get("stream_url") is not None
        else camera.stream_url
    )
    try:
        validate_camera_source(new_source_type, new_stream_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    old_lab_id = camera.lab_id
    for field, value in data.items():
        if value is None and field in (
            "lab_id",
            "name",
            "stream_url",
            "source_type",
            "status",
        ):
            continue
        setattr(camera, field, value)
    if camera.lab_id != old_lab_id:
        # 摄像头迁移实验室时，跟随它的检测规则同步归属，避免规则与摄像头实验室不一致。
        rules = db.scalars(
            select(DetectRule).where(DetectRule.camera_id == camera.id)
        ).all()
        for rule in rules:
            rule.lab_id = camera.lab_id
    db.commit()
    db.refresh(camera)
    row = db.execute(select(Lab.name).where(Lab.id == camera.lab_id)).first()
    return _camera_out(camera, row[0] if row else None)


@router.delete("/{camera_id}", response_model=Message, summary="删除摄像头")
def delete_camera(
    camera_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> Message:
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise HTTPException(status_code=404, detail="摄像头不存在")
    ensure_lab_manageable(db, current_user, camera.lab_id)
    db.delete(camera)
    db.commit()
    return Message(message="摄像头已删除")
