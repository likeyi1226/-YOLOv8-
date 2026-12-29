"""按实验室负责关系判断管理权限。"""
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Lab, User


def managed_lab_ids(db: Session, user: User) -> list[int]:
    """实验室管理员负责的实验室 id 列表；其他角色返回空列表。"""
    if user.role != "lab_admin":
        return []
    return list(db.scalars(select(Lab.id).where(Lab.manager_id == user.id)).all())


def ensure_lab_manageable(db: Session, user: User, lab_id: int) -> Lab:
    """确认用户可管理该实验室：系统管理员全部可管，实验室管理员只能管自己负责的。"""
    lab = db.get(Lab, lab_id)
    if lab is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="实验室不存在")
    if user.role == "admin":
        return lab
    if user.role == "lab_admin" and lab.manager_id == user.id:
        return lab
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN, detail="无权管理该实验室"
    )
