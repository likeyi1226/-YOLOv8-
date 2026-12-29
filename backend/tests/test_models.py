from sqlalchemy import func, select

from app.db.base import Base
from app.db.session import SessionLocal
from app.models import Lab, PointRule, User
from app.scripts.seed import seed_database

EXPECTED_TABLES = {
    "sys_user",
    "lab",
    "camera",
    "detect_rule",
    "access_registration",
    "violation_record",
    "rectification_order",
    "rectification_log",
    "point_rule",
    "point_log",
    "notification",
}


def test_all_tables_registered():
    assert EXPECTED_TABLES <= set(Base.metadata.tables.keys())


def test_seed_database_is_idempotent():
    with SessionLocal() as db:
        first = seed_database(db)
        assert first == {"users": 3, "labs": 1, "point_rules": 8}

        second = seed_database(db)
        assert second == {"users": 0, "labs": 0, "point_rules": 0}

        assert db.scalar(select(func.count()).select_from(User)) == 3
        assert db.scalar(select(func.count()).select_from(Lab)) == 1
        assert db.scalar(select(func.count()).select_from(PointRule)) == 8

        student = db.scalar(select(User).where(User.username == "student"))
        assert student is not None
        assert student.real_name == "李培强"
        assert student.student_no == "2428624077"
        assert student.role == "student"
        assert student.points_balance == 100
