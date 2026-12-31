from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import (
    AccessRegistration,
    DetectRule,
    Notification,
    RectificationOrder,
    User,
    ViolationRecord,
)
from app.scripts.seed_demo import (
    DEMO_EVIDENCE_PATH,
    DEMO_EVIDENCE_SOURCE,
    seed_demo_database,
)


def test_seed_demo_creates_dataset_and_is_idempotent():
    with SessionLocal() as db:
        created = seed_demo_database(db)

    assert created == {
        "users": 1,
        "labs": 1,
        "cameras": 2,
        "detect_rules": 2,
        "violations": 7,
        "rectification_orders": 3,
        "rectification_logs": 9,
        "point_logs": 4,
        "notifications": 19,
        "access_registrations": 2,
    }

    with SessionLocal() as db:
        users = db.scalars(select(User).order_by(User.username)).all()
        assert [user.username for user in users] == [
            "admin",
            "labadmin",
            "student",
            "student2",
        ]
        student = next(user for user in users if user.username == "student")
        student2 = next(user for user in users if user.username == "student2")
        assert student.real_name == "李培强"
        assert student.points_balance == 96
        assert student2.real_name == "王小明"
        assert student2.student_no == "20260002"
        assert student2.points_balance == 52

        assert db.scalar(select(func.count()).select_from(DetectRule)) == 2
        rules = db.scalars(select(DetectRule)).all()
        assert all(rule.required_ppe == ["goggles", "glove"] for rule in rules)
        assert all(rule.intrusion_enabled for rule in rules)

        demo_violations = db.scalars(
            select(ViolationRecord).where(
                ViolationRecord.remark.like("[M11演示]%")
            )
        ).all()
        assert len(demo_violations) == 7
        assert sum(1 for item in demo_violations if item.status == "confirmed") == 3
        assert sum(1 for item in demo_violations if item.status == "pending") == 4
        if DEMO_EVIDENCE_SOURCE.exists():
            assert (get_settings().storage_dir / DEMO_EVIDENCE_PATH).exists()
            assert all(
                item.snapshot_path == DEMO_EVIDENCE_PATH
                for item in demo_violations
            )

        orders = db.scalars(select(RectificationOrder)).all()
        assert sorted(order.status for order in orders) == [
            "processing",
            "rectified",
            "reviewed",
        ]
        assert all(order.assignee_id is not None for order in orders)
        assert all(order.deadline is not None for order in orders)

        notifications = db.scalars(select(Notification)).all()
        titles = {notice.title for notice in notifications}
        assert {
            "违规确认通知",
            "违规告警：待跟进整改",
            "新的整改任务",
            "整改已开始处理",
            "整改待复核",
            "整改复核通过",
            "安全积分预警",
        } <= titles
        low_notices = [
            notice
            for notice in notifications
            if notice.user_id == student2.id and notice.type == "points"
        ]
        assert len(low_notices) == 1
        assert "55" in low_notices[0].content

        access = db.scalars(select(AccessRegistration)).all()
        assert sorted(item.status for item in access) == ["checked_out", "pending"]

    with SessionLocal() as db:
        again = seed_demo_database(db)
    assert all(value == 0 for value in again.values())
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Notification)) == 19
        assert db.scalar(select(func.count()).select_from(ViolationRecord)) == 7
        assert db.scalar(select(func.count()).select_from(RectificationOrder)) == 3
