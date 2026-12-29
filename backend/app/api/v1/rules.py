from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.db.session import get_db
from app.models import Camera, DetectRule, Lab, User
from app.schemas.common import Message, Page
from app.schemas.rule import DetectRuleCreate, DetectRuleOut, DetectRuleUpdate
from app.services.permissions import ensure_lab_manageable, managed_lab_ids

router = APIRouter(prefix="/detect-rules", tags=["检测规则"])


def _rule_out(
    rule: DetectRule,
    lab_name: str | None = None,
    camera_name: str | None = None,
) -> DetectRuleOut:
    return DetectRuleOut(
        id=rule.id,
        lab_id=rule.lab_id,
        lab_name=lab_name,
        camera_id=rule.camera_id,
        camera_name=camera_name,
        name=rule.name,
        required_ppe=rule.required_ppe or [],
        conf_threshold=rule.conf_threshold,
        confirm_frames=rule.confirm_frames,
        cooldown_sec=rule.cooldown_sec,
        danger_zone_json=rule.danger_zone_json,
        intrusion_enabled=rule.intrusion_enabled,
        created_at=rule.created_at,
        updated_at=rule.updated_at,
    )


def _check_camera(db: Session, camera_id: int, lab_id: int) -> Camera:
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise HTTPException(status_code=404, detail="摄像头不存在")
    if camera.lab_id != lab_id:
        raise HTTPException(status_code=400, detail="摄像头不属于该实验室")
    return camera


def _check_camera_rule_unique(
    db: Session, camera_id: int | None, exclude_rule_id: int | None = None
) -> None:
    if camera_id is None:
        return
    stmt = select(DetectRule).where(DetectRule.camera_id == camera_id)
    if exclude_rule_id is not None:
        stmt = stmt.where(DetectRule.id != exclude_rule_id)
    if db.scalar(stmt):
        raise HTTPException(status_code=409, detail="该摄像头已配置检测规则")


@router.get("", response_model=Page[DetectRuleOut], summary="检测规则列表")
def list_rules(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    lab_id: int | None = None,
    camera_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> Page[DetectRuleOut]:
    conditions = []
    if current_user.role == "lab_admin":
        ids = managed_lab_ids(db, current_user)
        if not ids:
            return Page(items=[], total=0, page=page, page_size=page_size)
        conditions.append(DetectRule.lab_id.in_(ids))
    if lab_id is not None:
        conditions.append(DetectRule.lab_id == lab_id)
    if camera_id is not None:
        conditions.append(DetectRule.camera_id == camera_id)
    total = db.scalar(select(func.count(DetectRule.id)).where(*conditions)) or 0
    rules = db.scalars(
        select(DetectRule)
        .where(*conditions)
        .order_by(DetectRule.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    lab_ids = {rule.lab_id for rule in rules}
    camera_ids = {rule.camera_id for rule in rules if rule.camera_id}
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
    return Page(
        items=[
            _rule_out(
                rule,
                lab_names.get(rule.lab_id),
                camera_names.get(rule.camera_id) if rule.camera_id else None,
            )
            for rule in rules
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=DetectRuleOut, status_code=status.HTTP_201_CREATED, summary="新增检测规则")
def create_rule(
    payload: DetectRuleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> DetectRuleOut:
    lab = ensure_lab_manageable(db, current_user, payload.lab_id)
    camera_name = None
    if payload.camera_id is not None:
        camera = _check_camera(db, payload.camera_id, payload.lab_id)
        _check_camera_rule_unique(db, payload.camera_id)
        camera_name = camera.name
    rule = DetectRule(**payload.model_dump())
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return _rule_out(rule, lab.name, camera_name)


@router.put("/{rule_id}", response_model=DetectRuleOut, summary="修改检测规则")
def update_rule(
    rule_id: int,
    payload: DetectRuleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> DetectRuleOut:
    rule = db.get(DetectRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="检测规则不存在")
    lab = ensure_lab_manageable(db, current_user, rule.lab_id)
    data = payload.model_dump(exclude_unset=True)
    if "lab_id" in data:
        if data["lab_id"] is None:
            data.pop("lab_id")
        elif data["lab_id"] != rule.lab_id:
            lab = ensure_lab_manageable(db, current_user, data["lab_id"])
    target_lab_id = data.get("lab_id", rule.lab_id)
    target_camera_id = (
        data["camera_id"] if "camera_id" in data else rule.camera_id
    )
    camera_name = None
    if target_camera_id is not None:
        camera = _check_camera(db, target_camera_id, target_lab_id)
        _check_camera_rule_unique(db, target_camera_id, exclude_rule_id=rule.id)
        camera_name = camera.name
    for field, value in data.items():
        if value is None and field in (
            "name",
            "required_ppe",
            "conf_threshold",
            "confirm_frames",
            "cooldown_sec",
            "intrusion_enabled",
        ):
            continue
        setattr(rule, field, value)
    db.commit()
    db.refresh(rule)
    lab_name = db.scalar(select(Lab.name).where(Lab.id == rule.lab_id))
    if rule.camera_id is not None and camera_name is None:
        camera_name = db.scalar(
            select(Camera.name).where(Camera.id == rule.camera_id)
        )
    return _rule_out(rule, lab_name, camera_name)


@router.delete("/{rule_id}", response_model=Message, summary="删除检测规则")
def delete_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> Message:
    rule = db.get(DetectRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="检测规则不存在")
    ensure_lab_manageable(db, current_user, rule.lab_id)
    db.delete(rule)
    db.commit()
    return Message(message="检测规则已删除")
