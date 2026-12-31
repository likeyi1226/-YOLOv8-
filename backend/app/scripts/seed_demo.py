"""演示数据脚本：在基础种子数据之上创建完整演示场景。

用法（在 backend 目录下，先确保已配置数据库连接）：
    python -m app.scripts.seed_demo

创建内容：
- 演示账号 student2（王小明）、第二个实验室 B302 化学分析实验室
- 两个实验室的摄像头（使用 storage/sample.mp4 演示视频）与默认检测规则
- 已闭环 / 处理中 / 待复核 / 待确认等多状态违规与整改单
- 对应的安全积分台账、站内通知、准入登记记录
- 学生2的低分预警初始状态（演示数据）

脚本可重复执行：已存在的记录不会重复创建，也不会重复扣分/发送通知。
"""
from __future__ import annotations

import shutil
from datetime import datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT, get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models import (
    AccessRegistration,
    Camera,
    DetectRule,
    Lab,
    Notification,
    PointLog,
    RectificationLog,
    RectificationOrder,
    User,
    ViolationRecord,
)
from app.scripts.seed import seed_database
from app.services.notifications import (
    create_notification,
    notify_lab_managers,
    notify_violation_confirmed,
    violation_type_label,
)
from app.services.points import apply_violation_deduction
from app.services.rectifications import ensure_rectification_order

DEMO_MARKER = "[M11演示]"
DEMO_EVIDENCE_SOURCE = REPO_ROOT / "storage" / "demo" / "evidence_intrusion.jpg"
DEMO_EVIDENCE_PATH = "snapshots/demo/evidence_intrusion.jpg"

DEMO_LAB2 = {
    "name": "B302 化学分析实验室",
    "location": "实验楼B302",
    "open_start": time(8, 0),
    "open_end": time(22, 0),
    "description": "演示数据：化学分析实验室",
}

DEMO_CAMERAS = [
    (1, "A301 入口摄像头", "storage/sample.mp4"),
    (2, "B302 入口摄像头", "storage/sample.mp4"),
]

DEFAULT_PPE = ["goggles", "glove"]
DEFAULT_DANGER_ZONE = [[0.25, 0.82], [0.55, 0.82], [0.55, 0.999], [0.25, 0.999]]

COUNT_MODELS = {
    "users": User,
    "labs": Lab,
    "cameras": Camera,
    "detect_rules": DetectRule,
    "violations": ViolationRecord,
    "rectification_orders": RectificationOrder,
    "rectification_logs": RectificationLog,
    "point_logs": PointLog,
    "notifications": Notification,
    "access_registrations": AccessRegistration,
}


def _counts(db: Session) -> dict[str, int]:
    return {
        key: db.scalar(select(func.count()).select_from(model)) or 0
        for key, model in COUNT_MODELS.items()
    }


def _ensure_evidence() -> str | None:
    """把仓库内演示抓拍图复制到运行期 storage/snapshots/demo/ 下。"""
    if not DEMO_EVIDENCE_SOURCE.exists():
        return None
    target = get_settings().storage_dir / DEMO_EVIDENCE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    if (
        not target.exists()
        or target.stat().st_size != DEMO_EVIDENCE_SOURCE.stat().st_size
    ):
        shutil.copyfile(DEMO_EVIDENCE_SOURCE, target)
    return DEMO_EVIDENCE_PATH if target.exists() else None


def _ensure_camera(db: Session, lab: Lab, name: str, stream_url: str) -> Camera:
    camera = db.scalar(
        select(Camera).where(Camera.lab_id == lab.id, Camera.name == name)
    )
    if camera is None:
        camera = Camera(
            lab_id=lab.id,
            name=name,
            stream_url=stream_url,
            source_type="file",
            status="active",
        )
        db.add(camera)
        db.flush()
    return camera


def _ensure_rule(db: Session, camera: Camera) -> DetectRule:
    rule = db.scalar(
        select(DetectRule).where(DetectRule.camera_id == camera.id)
    )
    if rule is None:
        rule = DetectRule(
            lab_id=camera.lab_id,
            camera_id=camera.id,
            name=f"{camera.name} 默认规则",
            required_ppe=list(DEFAULT_PPE),
            conf_threshold=0.5,
            confirm_frames=5,
            cooldown_sec=30,
            danger_zone_json=[list(point) for point in DEFAULT_DANGER_ZONE],
            intrusion_enabled=True,
        )
        db.add(rule)
        db.flush()
    return rule


def _ensure_low_points_demo(db: Session, student: User) -> None:
    """为学生2写入低分预警演示初始状态（只执行一次）。"""
    reason = f"{DEMO_MARKER} 低分预警初始化（演示数据）"
    exists = db.scalar(
        select(PointLog.id).where(
            PointLog.user_id == student.id,
            PointLog.reason == reason,
        )
    )
    if exists is not None:
        return
    threshold = get_settings().low_points_threshold
    target = max(0, threshold - 5)
    change = target - student.points_balance
    if change != 0:
        student.points_balance = target
        db.add(
            PointLog(
                user_id=student.id,
                change_value=change,
                reason=reason,
                balance_after=target,
                operator_id=None,
            )
        )
    db.add(
        Notification(
            user_id=student.id,
            title="安全积分预警",
            content=(
                f"您的安全积分当前为 {target} 分（预警线 {threshold} 分）。"
                "这是演示数据生成的初始状态，请及时整改并遵守实验室安全规范。"
            ),
            type="points",
            biz_id="m11-demo:low-points",
        )
    )
    db.flush()


def _add_log(
    db: Session,
    order: RectificationOrder,
    *,
    from_status: str | None,
    to_status: str,
    operator_id: int | None,
    action: str,
    remark: str | None,
    created_at: datetime,
) -> None:
    db.add(
        RectificationLog(
            order_id=order.id,
            from_status=from_status,
            to_status=to_status,
            operator_id=operator_id,
            action=action,
            remark=remark,
            created_at=created_at,
        )
    )


def _confirm_demo_violation(
    db: Session,
    violation: ViolationRecord,
    *,
    assignee: User,
    admin: User,
    confirmed_at: datetime,
) -> RectificationOrder:
    """复刻接口确认违规的业务效果：整改单、扣分、通知。"""
    violation.status = "confirmed"
    violation.user_id = assignee.id
    violation.confirmed_by = admin.id
    violation.confirmed_at = confirmed_at
    violation.updated_at = confirmed_at
    order = ensure_rectification_order(db, violation, admin.id)
    deadline_days = max(1, get_settings().rectification_deadline_days)
    order.created_at = confirmed_at
    order.deadline = confirmed_at + timedelta(days=deadline_days)
    order.updated_at = confirmed_at
    create_log = db.scalar(
        select(RectificationLog)
        .where(
            RectificationLog.order_id == order.id,
            RectificationLog.action == "create",
        )
        .order_by(RectificationLog.id.asc())
    )
    if create_log is not None:
        create_log.created_at = confirmed_at
    point_log = apply_violation_deduction(db, violation, admin.id)
    if point_log is not None:
        point_log.created_at = confirmed_at
    notify_violation_confirmed(
        db,
        violation,
        order,
        deducted_points=abs(point_log.change_value) if point_log else 0,
        actor_id=admin.id,
    )
    db.flush()
    return order


def _create_scenario(
    db: Session,
    *,
    marker: str,
    lab: Lab,
    camera: Camera,
    type: str,
    source: str,
    occurred_at: datetime,
    snapshot_path: str | None,
    state: str,
    assignee: User,
    admin: User,
    measures: str | None = None,
    review_comment: str | None = None,
) -> None:
    """创建一个演示场景；若已存在相同备注的违规，则整体跳过（幂等）。"""
    if db.scalar(
        select(ViolationRecord.id).where(ViolationRecord.remark == marker)
    ):
        return
    violation = ViolationRecord(
        lab_id=lab.id,
        camera_id=camera.id,
        type=type,
        confidence=0.88,
        source=source,
        snapshot_path=snapshot_path,
        occurred_at=occurred_at,
        status="pending",
        remark=marker,
        created_at=occurred_at,
        updated_at=occurred_at,
    )
    db.add(violation)
    db.flush()
    if state == "pending":
        return

    confirmed_at = occurred_at + timedelta(minutes=5)
    order = _confirm_demo_violation(
        db, violation, assignee=assignee, admin=admin, confirmed_at=confirmed_at
    )
    started_at = confirmed_at + timedelta(minutes=30)
    rectified_at = started_at + timedelta(hours=2)
    reviewed_at = rectified_at + timedelta(hours=1)
    label = violation_type_label(type)
    lab_name = lab.name
    assignee_name = assignee.real_name or assignee.username
    if state in ("processing", "rectified", "reviewed"):
        order.status = "processing"
        order.started_at = started_at
        order.updated_at = started_at
        _add_log(
            db,
            order,
            from_status="pending",
            to_status="processing",
            operator_id=assignee.id,
            action="start",
            remark=f"{DEMO_MARKER} 已开始处理",
            created_at=started_at,
        )
        if state in ("processing", "rectified", "reviewed"):
            notify_lab_managers(
                db,
                lab.id,
                title="整改已开始处理",
                content=(
                    f"整改单 {order.order_no}（{label}，实验室「{lab_name}」）"
                    f"已由 {assignee_name} 开始处理。"
                ),
                type="rectification",
                biz_id=f"rectification:{order.id}",
                exclude_user_id=assignee.id,
            )
    if state in ("rectified", "reviewed"):
        order.status = "rectified"
        order.rectified_at = rectified_at
        order.measures = measures or "已完成整改并复查。"
        order.updated_at = rectified_at
        _add_log(
            db,
            order,
            from_status="processing",
            to_status="rectified",
            operator_id=assignee.id,
            action="rectify",
            remark=f"{DEMO_MARKER} 已提交整改措施",
            created_at=rectified_at,
        )
        if state == "rectified":
            notify_lab_managers(
                db,
                lab.id,
                title="整改待复核",
                content=(
                    f"整改单 {order.order_no}（{label}，实验室「{lab_name}」）"
                    f"已由 {assignee_name} 提交整改措施，请及时复核。"
                ),
                type="rectification",
                biz_id=f"rectification:{order.id}",
                exclude_user_id=assignee.id,
            )
    if state == "reviewed":
        order.status = "reviewed"
        order.reviewer_id = admin.id
        order.review_comment = review_comment or "整改到位，复核通过。"
        order.reviewed_at = reviewed_at
        order.updated_at = reviewed_at
        _add_log(
            db,
            order,
            from_status="rectified",
            to_status="reviewed",
            operator_id=admin.id,
            action="review_pass",
            remark=order.review_comment,
            created_at=reviewed_at,
        )
        create_notification(
            db,
            user_id=assignee.id,
            title="整改复核通过",
            content=(
                f"整改单 {order.order_no}（{label}，实验室「{lab_name}」）"
                f"已复核通过，感谢配合。复核意见：{order.review_comment}"
            ),
            type="rectification",
            biz_id=f"rectification:{order.id}",
        )
    db.flush()


def _ensure_access(
    db: Session,
    *,
    user: User,
    lab: Lab,
    purpose: str,
    start_time: datetime,
    end_time: datetime,
    status: str,
    approver: User | None = None,
    approved_at: datetime | None = None,
    checkin_time: datetime | None = None,
    checkout_time: datetime | None = None,
) -> AccessRegistration:
    existing = db.scalar(
        select(AccessRegistration).where(
            AccessRegistration.user_id == user.id,
            AccessRegistration.purpose == purpose,
        )
    )
    if existing is not None:
        return existing
    record = AccessRegistration(
        user_id=user.id,
        lab_id=lab.id,
        purpose=purpose,
        start_time=start_time,
        end_time=end_time,
        status=status,
        approver_id=approver.id if approver else None,
        approved_at=approved_at,
        checkin_time=checkin_time,
        checkout_time=checkout_time,
    )
    db.add(record)
    db.flush()
    return record


def seed_demo_database(db: Session) -> dict[str, int]:
    """在基础 seed 之上写入演示数据，返回本次新增的各表行数。"""
    seed_database(db)
    before = _counts(db)

    admin = db.scalar(select(User).where(User.username == "admin"))
    labadmin = db.scalar(select(User).where(User.username == "labadmin"))
    student = db.scalar(select(User).where(User.username == "student"))
    if admin is None or labadmin is None or student is None:
        raise RuntimeError("基础种子数据缺失，请先执行 python -m app.scripts.seed")
    lab1 = db.scalar(
        select(Lab).where(Lab.name == "明安人工智能实验室")
    )
    if lab1 is None:
        raise RuntimeError("基础实验室数据缺失，请先执行 python -m app.scripts.seed")

    # 第二个演示账号
    student2 = db.scalar(select(User).where(User.username == "student2"))
    if student2 is None:
        student2 = User(
            username="student2",
            password_hash=hash_password("student123"),
            real_name="王小明",
            role="student",
            student_no="20260002",
            points_balance=100,
            is_active=True,
        )
        db.add(student2)
        db.flush()

    # 第二个演示实验室
    lab2 = db.scalar(select(Lab).where(Lab.name == DEMO_LAB2["name"]))
    if lab2 is None:
        lab2 = Lab(
            name=DEMO_LAB2["name"],
            location=DEMO_LAB2["location"],
            manager_id=labadmin.id,
            open_start=DEMO_LAB2["open_start"],
            open_end=DEMO_LAB2["open_end"],
            description=DEMO_LAB2["description"],
            status="active",
        )
        db.add(lab2)
        db.flush()

    # 摄像头与默认检测规则（已存在则跳过）
    cameras: dict[int, Camera] = {}
    for lab_id, camera_name, stream_url in DEMO_CAMERAS:
        lab = lab1 if lab_id == 1 else lab2
        camera = _ensure_camera(db, lab, camera_name, stream_url)
        cameras[lab_id] = camera
        _ensure_rule(db, camera)

    # 学生2低分预警演示状态（必须在场景扣分前初始化）
    _ensure_low_points_demo(db, student2)

    snapshot_path = _ensure_evidence()
    now = datetime.now()

    # 1) 已闭环：未佩戴护目镜（学生 李培强）
    _create_scenario(
        db,
        marker=f"{DEMO_MARKER} 已闭环-未佩戴护目镜",
        lab=lab1,
        camera=cameras[1],
        type="no_goggles",
        source="ppe",
        occurred_at=now - timedelta(days=2),
        snapshot_path=snapshot_path,
        state="reviewed",
        assignee=student,
        admin=admin,
        measures=f"{DEMO_MARKER} 已更换护目镜并完成安全复查。",
        review_comment=f"{DEMO_MARKER} 整改到位，复核通过。",
    )
    # 2) 处理中：未佩戴手套（学生 李培强）
    _create_scenario(
        db,
        marker=f"{DEMO_MARKER} 处理中-未佩戴手套",
        lab=lab1,
        camera=cameras[1],
        type="no_glove",
        source="ppe",
        occurred_at=now - timedelta(days=1),
        snapshot_path=snapshot_path,
        state="processing",
        assignee=student,
        admin=admin,
    )
    # 3) 待复核：未穿实验服（学生 王小明，第二个实验室）
    _create_scenario(
        db,
        marker=f"{DEMO_MARKER} 待复核-未穿实验服",
        lab=lab2,
        camera=cameras[2],
        type="no_coat",
        source="ppe",
        occurred_at=now - timedelta(days=1, hours=2),
        snapshot_path=snapshot_path,
        state="rectified",
        assignee=student2,
        admin=admin,
        measures=f"{DEMO_MARKER} 已更换实验服并学习实验室安全制度。",
    )
    # 4) 待确认 + 历史待确认（用于列表与报表趋势）
    pending_specs = [
        (
            f"{DEMO_MARKER} 待确认-未佩戴口罩",
            lab1,
            cameras[1],
            "no_mask",
            "ppe",
            now - timedelta(hours=5),
        ),
        (
            f"{DEMO_MARKER} 历史待确认-未穿防护鞋",
            lab2,
            cameras[2],
            "no_shoes",
            "ppe",
            now - timedelta(days=4),
        ),
        (
            f"{DEMO_MARKER} 历史待确认-危险区域入侵",
            lab2,
            cameras[2],
            "intrusion",
            "intrusion",
            now - timedelta(days=3, hours=1),
        ),
        (
            f"{DEMO_MARKER} 历史待确认-未佩戴安全帽",
            lab1,
            cameras[1],
            "no_helmet",
            "ppe",
            now - timedelta(days=6),
        ),
    ]
    for marker, lab, camera, type_, source, occurred_at in pending_specs:
        _create_scenario(
            db,
            marker=marker,
            lab=lab,
            camera=camera,
            type=type_,
            source=source,
            occurred_at=occurred_at,
            snapshot_path=snapshot_path,
            state="pending",
            assignee=student,
            admin=admin,
        )

    # 准入登记演示记录
    start_time = now - timedelta(hours=4)
    end_time = now - timedelta(hours=2)
    _ensure_access(
        db,
        user=student,
        lab=lab1,
        purpose=f"{DEMO_MARKER} 已完成进出（演示数据）",
        start_time=start_time,
        end_time=end_time,
        status="checked_out",
        approver=admin,
        approved_at=start_time - timedelta(minutes=10),
        checkin_time=start_time,
        checkout_time=end_time,
    )
    tomorrow = (now + timedelta(days=1)).replace(
        hour=9, minute=0, second=0, microsecond=0
    )
    _ensure_access(
        db,
        user=student2,
        lab=lab1,
        purpose=f"{DEMO_MARKER} 待审批预约（演示数据）",
        start_time=tomorrow,
        end_time=tomorrow + timedelta(hours=2),
        status="pending",
    )

    db.commit()
    after = _counts(db)
    return {key: after[key] - before.get(key, 0) for key in after}


def main() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        created = seed_demo_database(db)
    print(
        "演示数据完成："
        + "，".join(f"{key} 新增 {value}" for key, value in created.items())
    )
    print(
        "演示账号：admin/admin123（系统管理员）、labadmin/labadmin123（实验室管理员）、"
        "student/student123（李培强）、student2/student123（王小明）"
    )
    print(
        "提示：脚本可重复执行；已存在的演示数据不会重复创建或重复扣分。"
    )


if __name__ == "__main__":
    main()
