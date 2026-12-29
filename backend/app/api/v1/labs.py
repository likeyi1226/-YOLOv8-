from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models import Lab, User
from app.schemas.common import Message, Page
from app.schemas.lab import LabCreate, LabOut, LabUpdate
from app.services.permissions import ensure_lab_manageable

router = APIRouter(prefix="/labs", tags=["实验室管理"])


def _lab_out(lab: Lab, manager_name: str | None = None) -> LabOut:
    return LabOut(
        id=lab.id,
        name=lab.name,
        location=lab.location,
        manager_id=lab.manager_id,
        manager_name=manager_name,
        open_start=lab.open_start,
        open_end=lab.open_end,
        status=lab.status,
        description=lab.description,
        created_at=lab.created_at,
        updated_at=lab.updated_at,
    )


def _ensure_manager(db: Session, manager_id: int | None) -> User | None:
    if manager_id is None:
        return None
    manager = db.get(User, manager_id)
    if manager is None or manager.role not in ("admin", "lab_admin"):
        raise HTTPException(
            status_code=400, detail="负责人必须是一个实验室管理员或系统管理员"
        )
    return manager


@router.get("", response_model=Page[LabOut], summary="实验室列表")
def list_labs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Page[LabOut]:
    conditions = []
    if current_user.role == "student":
        conditions.append(Lab.status == "active")
    elif status_filter:
        conditions.append(Lab.status == status_filter)
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        conditions.append(or_(Lab.name.like(kw), Lab.location.like(kw)))
    total = db.scalar(select(func.count(Lab.id)).where(*conditions)) or 0
    labs = db.scalars(
        select(Lab)
        .where(*conditions)
        .order_by(Lab.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    manager_ids = {lab.manager_id for lab in labs if lab.manager_id}
    manager_names = (
        dict(
            db.execute(
                select(User.id, User.real_name).where(User.id.in_(manager_ids))
            ).all()
        )
        if manager_ids
        else {}
    )
    return Page(
        items=[_lab_out(lab, manager_names.get(lab.manager_id)) for lab in labs],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=LabOut, status_code=status.HTTP_201_CREATED, summary="新增实验室")
def create_lab(
    payload: LabCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> LabOut:
    manager = _ensure_manager(db, payload.manager_id)
    lab = Lab(**payload.model_dump())
    db.add(lab)
    db.commit()
    db.refresh(lab)
    return _lab_out(lab, manager.real_name if manager else None)


@router.put("/{lab_id}", response_model=LabOut, summary="修改实验室")
def update_lab(
    lab_id: int,
    payload: LabUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LabOut:
    if current_user.role not in ("admin", "lab_admin"):
        raise HTTPException(status_code=403, detail="当前角色无权修改实验室")
    lab = ensure_lab_manageable(db, current_user, lab_id)
    data = payload.model_dump(exclude_unset=True)
    if current_user.role != "admin" and "manager_id" in data:
        raise HTTPException(status_code=403, detail="仅系统管理员可更换实验室负责人")
    manager: User | None = None
    if "manager_id" in data:
        manager = _ensure_manager(db, data["manager_id"])
    new_open = data.get("open_start", lab.open_start)
    new_close = data.get("open_end", lab.open_end)
    if new_open >= new_close:
        raise HTTPException(status_code=400, detail="开放开始时间必须早于结束时间")
    for field, value in data.items():
        if value is None and field in (
            "name",
            "location",
            "open_start",
            "open_end",
            "status",
        ):
            continue
        setattr(lab, field, value)
    db.commit()
    db.refresh(lab)
    if "manager_id" in data:
        manager_name = manager.real_name if manager else None
    else:
        manager_name = None
        if lab.manager_id:
            row = db.execute(
                select(User.real_name).where(User.id == lab.manager_id)
            ).first()
            manager_name = row[0] if row else None
    return _lab_out(lab, manager_name)


@router.delete("/{lab_id}", response_model=Message, summary="停用实验室")
def disable_lab(
    lab_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> Message:
    lab = db.get(Lab, lab_id)
    if lab is None:
        raise HTTPException(status_code=404, detail="实验室不存在")
    lab.status = "disabled"
    db.commit()
    return Message(message="实验室已停用")
