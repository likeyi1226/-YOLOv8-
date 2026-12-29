"""初始化种子数据：演示账号、实验室、积分规则。

用法（在 backend 目录下）：
    python -m app.scripts.seed
脚本可重复执行：已存在的数据不会重复创建。
"""
from datetime import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models import Lab, PointRule, User
import app.models  # noqa: F401  # 确保所有模型已注册到 Base.metadata

SEED_USERS = [
    {
        "username": "admin",
        "password": "admin123",
        "real_name": "系统管理员",
        "role": "admin",
        "student_no": None,
    },
    {
        "username": "labadmin",
        "password": "labadmin123",
        "real_name": "实验室管理员",
        "role": "lab_admin",
        "student_no": None,
    },
    {
        "username": "student",
        "password": "student123",
        "real_name": "李培强",
        "role": "student",
        "student_no": "2428624077",
    },
]

SEED_LAB = {
    "name": "明安人工智能实验室",
    "location": "实验楼A301",
    "open_start": time(8, 0),
    "open_end": time(22, 0),
    "description": "毕业设计演示实验室",
}

SEED_POINT_RULES = [
    ("no_goggles", 2, 2, "未佩戴护目镜"),
    ("no_glove", 2, 2, "未佩戴手套"),
    ("no_mask", 2, 2, "未佩戴口罩"),
    ("no_shoes", 2, 2, "未穿防护鞋"),
    ("no_helmet", 2, 2, "未佩戴安全帽"),
    ("no_coat", 3, 2, "未穿实验服"),
    ("intrusion", 5, 5, "未经授权进入危险区域"),
    ("unauthorized_entry", 5, 5, "未登记进入实验室"),
]


def seed_database(db: Session) -> dict[str, int]:
    """写入种子数据并返回本次新建的条目数。"""
    created = {"users": 0, "labs": 0, "point_rules": 0}

    users_by_name: dict[str, User] = {}
    for item in SEED_USERS:
        user = db.scalar(select(User).where(User.username == item["username"]))
        if user is None:
            user = User(
                username=item["username"],
                password_hash=hash_password(item["password"]),
                real_name=item["real_name"],
                role=item["role"],
                student_no=item["student_no"],
                points_balance=100,
                is_active=True,
            )
            db.add(user)
            db.flush()
            created["users"] += 1
        users_by_name[item["username"]] = user

    lab = db.scalar(select(Lab).where(Lab.name == SEED_LAB["name"]))
    if lab is None:
        lab = Lab(
            name=SEED_LAB["name"],
            location=SEED_LAB["location"],
            manager_id=users_by_name["labadmin"].id,
            open_start=SEED_LAB["open_start"],
            open_end=SEED_LAB["open_end"],
            description=SEED_LAB["description"],
        )
        db.add(lab)
        db.flush()
        created["labs"] += 1

    for violation_type, deduct, extra, description in SEED_POINT_RULES:
        exists = db.scalar(
            select(PointRule).where(PointRule.violation_type == violation_type)
        )
        if exists is None:
            db.add(
                PointRule(
                    violation_type=violation_type,
                    deduct_points=deduct,
                    overdue_extra_points=extra,
                    enabled=True,
                    description=description,
                )
            )
            created["point_rules"] += 1

    db.commit()
    return created


def main() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        result = seed_database(db)
    print(
        "Seed 完成："
        f"新建用户 {result['users']} 个，"
        f"新建实验室 {result['labs']} 个，"
        f"新建积分规则 {result['point_rules']} 条"
    )


if __name__ == "__main__":
    main()
