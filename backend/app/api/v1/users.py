from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.core.security import hash_password
from app.db.session import get_db
from app.models import User
from app.schemas.common import Message, Page
from app.schemas.user import UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/users", tags=["用户管理"])


@router.get("", response_model=Page[UserOut], summary="用户列表")
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    role: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "lab_admin")),
) -> Page[UserOut]:
    conditions = []
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        conditions.append(
            or_(
                User.username.like(kw),
                User.real_name.like(kw),
                User.student_no.like(kw),
            )
        )
    if role:
        conditions.append(User.role == role)
    total = db.scalar(select(func.count(User.id)).where(*conditions)) or 0
    users = db.scalars(
        select(User)
        .where(*conditions)
        .order_by(User.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=[UserOut.model_validate(user) for user in users],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED, summary="新增用户")
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> UserOut:
    if db.scalar(select(User).where(User.username == payload.username)):
        raise HTTPException(status_code=409, detail="用户名已存在")
    if payload.student_no and db.scalar(
        select(User).where(User.student_no == payload.student_no)
    ):
        raise HTTPException(status_code=409, detail="学号已存在")
    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        real_name=payload.real_name,
        role=payload.role,
        student_no=payload.student_no,
        phone=payload.phone,
        points_balance=100,
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="用户名或学号已存在") from exc
    db.refresh(user)
    return UserOut.model_validate(user)


@router.put("/{user_id}", response_model=UserOut, summary="修改用户")
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
) -> UserOut:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    data = payload.model_dump(exclude_unset=True)
    for key in ("role", "is_active", "real_name"):
        if key in data and data[key] is None:
            data.pop(key)
    if "password" in data:
        password = data.pop("password")
        if password:
            user.password_hash = hash_password(password)
    if data.get("student_no"):
        duplicate = db.scalar(
            select(User).where(
                User.student_no == data["student_no"], User.id != user_id
            )
        )
        if duplicate:
            raise HTTPException(status_code=409, detail="学号已存在")
    new_role = data.get("role", user.role)
    new_active = data.get("is_active", user.is_active)
    if user.id == current_user.id and new_active is False:
        raise HTTPException(status_code=400, detail="不能禁用当前登录账号")
    if user.role == "admin" and (new_role != "admin" or not new_active):
        other_admins = db.scalar(
            select(func.count(User.id)).where(
                User.role == "admin",
                User.is_active.is_(True),
                User.id != user.id,
            )
        ) or 0
        if other_admins == 0:
            raise HTTPException(status_code=400, detail="至少保留一个可用的系统管理员")
    for field, value in data.items():
        setattr(user, field, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="用户名或学号已存在") from exc
    db.refresh(user)
    return UserOut.model_validate(user)


@router.delete("/{user_id}", response_model=Message, summary="禁用用户")
def disable_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
) -> Message:
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="不能禁用当前登录账号")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.role == "admin":
        other_admins = db.scalar(
            select(func.count(User.id)).where(
                User.role == "admin",
                User.is_active.is_(True),
                User.id != user.id,
            )
        ) or 0
        if other_admins == 0:
            raise HTTPException(status_code=400, detail="至少保留一个可用的系统管理员")
    if user.is_active:
        user.is_active = False
        db.commit()
    return Message(message="用户已禁用")
