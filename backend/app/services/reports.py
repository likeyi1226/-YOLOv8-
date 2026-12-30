"""统计分析：总览指标、图表聚合与报表导出。"""
from __future__ import annotations

import csv
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from io import BytesIO, StringIO

from fastapi import HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    Camera,
    Lab,
    PointLog,
    RectificationOrder,
    User,
    ViolationRecord,
)
from app.schemas.reports import (
    EfficiencyStatOut,
    LabStatOut,
    OverviewOut,
    ReportDashboardOut,
    StatusStatOut,
    TrendPointOut,
    TypeStatOut,
)
from app.services.notifications import violation_type_label
from app.services.permissions import managed_lab_ids

RECTIFICATION_STATUS_LABELS = {
    "pending": "待处理",
    "processing": "处理中",
    "rectified": "已整改",
    "reviewed": "复核通过",
}
RECTIFICATION_STATUS_ORDER = ["pending", "processing", "rectified", "reviewed"]
VIOLATION_STATUS_LABELS = {
    "pending": "待确认",
    "confirmed": "已确认",
    "ignored": "已忽略",
}
SOURCE_LABELS = {
    "ppe": "穿戴检测",
    "intrusion": "危险区域入侵",
    "access": "准入异常",
}


def resolve_report_lab_scope(
    db: Session, user: User, lab_id: int | None
) -> list[int] | None:
    """返回统计查询的实验室范围；None 表示不限实验室。"""
    if user.role == "admin":
        return [lab_id] if lab_id is not None else None
    managed = managed_lab_ids(db, user)
    if lab_id is not None:
        if lab_id not in managed:
            raise HTTPException(status_code=403, detail="无权查看该实验室数据")
        return [lab_id]
    return managed


def resolve_report_range(
    start_time: datetime | None, end_time: datetime | None
) -> tuple[datetime, datetime]:
    """统一时间范围：默认近 14 天（含今天），限制最长 366 天。"""
    now = datetime.now()
    if start_time is None and end_time is None:
        end = now
        start = datetime.combine((now - timedelta(days=13)).date(), time.min)
    elif start_time is None or end_time is None:
        raise HTTPException(status_code=400, detail="开始时间和结束时间需同时提供")
    else:
        start, end = start_time, end_time
    if end < start:
        raise HTTPException(status_code=400, detail="结束时间必须晚于开始时间")
    if (end - start).days > 366:
        raise HTTPException(status_code=400, detail="统计时间范围不能超过 366 天")
    return start, end


def _name_map(db: Session, model, ids: set[int], columns) -> dict[int, tuple]:
    if not ids:
        return {}
    rows = db.execute(
        select(*columns).where(model.id.in_(ids))
    ).all()
    return {row[0]: tuple(row[1:]) for row in rows}


def _display_name(name_row: tuple | None) -> str:
    if not name_row:
        return ""
    real_name, username = name_row[0], name_row[1] if len(name_row) > 1 else ""
    return real_name or username or ""


def _format_dt(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else ""


def build_dashboard(
    db: Session,
    *,
    lab_ids: list[int] | None,
    lab_filter: int | None,
    range_start: datetime,
    range_end: datetime,
) -> ReportDashboardOut:
    now = datetime.now()
    today_start = datetime.combine(now.date(), time.min)
    tomorrow = today_start + timedelta(days=1)
    week_start = datetime.combine(
        (now - timedelta(days=now.weekday())).date(), time.min
    )
    threshold = get_settings().low_points_threshold

    violation_base = []
    if lab_ids is not None:
        violation_base.append(ViolationRecord.lab_id.in_(lab_ids))

    today_violations = db.scalar(
        select(func.count(ViolationRecord.id)).where(
            *violation_base,
            ViolationRecord.occurred_at >= today_start,
            ViolationRecord.occurred_at < tomorrow,
        )
    ) or 0
    week_violations = db.scalar(
        select(func.count(ViolationRecord.id)).where(
            *violation_base,
            ViolationRecord.occurred_at >= week_start,
            ViolationRecord.occurred_at < tomorrow,
        )
    ) or 0
    total_violations = db.scalar(
        select(func.count(ViolationRecord.id)).where(*violation_base)
    ) or 0

    order_conditions = []
    if lab_ids is not None:
        order_conditions.append(ViolationRecord.lab_id.in_(lab_ids))
    order_base = (
        select(RectificationOrder)
        .join(
            ViolationRecord,
            RectificationOrder.violation_id == ViolationRecord.id,
        )
        .where(*order_conditions)
    )
    total_rectifications = db.scalar(
        select(func.count(RectificationOrder.id))
        .select_from(RectificationOrder)
        .join(
            ViolationRecord,
            RectificationOrder.violation_id == ViolationRecord.id,
        )
        .where(*order_conditions)
    ) or 0
    reviewed_rectifications = db.scalar(
        select(func.count(RectificationOrder.id))
        .select_from(RectificationOrder)
        .join(
            ViolationRecord,
            RectificationOrder.violation_id == ViolationRecord.id,
        )
        .where(
            *order_conditions,
            RectificationOrder.status == "reviewed",
        )
    ) or 0
    pending_rectifications = db.scalar(
        select(func.count(RectificationOrder.id))
        .select_from(RectificationOrder)
        .join(
            ViolationRecord,
            RectificationOrder.violation_id == ViolationRecord.id,
        )
        .where(
            *order_conditions,
            RectificationOrder.status.in_(
                ["pending", "processing", "rectified"]
            ),
        )
    ) or 0
    reviewed_orders = db.scalars(
        order_base.where(
            RectificationOrder.status == "reviewed",
            RectificationOrder.created_at.is_not(None),
            RectificationOrder.reviewed_at.is_not(None),
        )
    ).all()
    durations = [
        max(
            0.0,
            (order.reviewed_at - order.created_at).total_seconds() / 3600,
        )
        for order in reviewed_orders
        if order.reviewed_at is not None and order.created_at is not None
    ]
    avg_handling_hours = (
        round(sum(durations) / len(durations), 2) if durations else None
    )

    student_count = db.scalar(
        select(func.count(User.id)).where(User.role == "student")
    ) or 0
    low_score_count = db.scalar(
        select(func.count(User.id)).where(
            User.role == "student", User.points_balance < threshold
        )
    ) or 0
    completion_rate = (
        round(reviewed_rectifications / total_rectifications * 100, 1)
        if total_rectifications
        else 0.0
    )

    overview = OverviewOut(
        today_violations=today_violations,
        week_violations=week_violations,
        total_violations=total_violations,
        pending_rectifications=pending_rectifications,
        total_rectifications=total_rectifications,
        reviewed_rectifications=reviewed_rectifications,
        rectification_completion_rate=completion_rate,
        avg_handling_hours=avg_handling_hours,
        low_score_count=low_score_count,
        student_count=student_count,
        threshold=threshold,
    )

    # ===== 时间范围内的违规与整改单 =====
    range_violation_conditions = list(violation_base)
    range_violation_conditions.extend(
        [
            ViolationRecord.occurred_at >= range_start,
            ViolationRecord.occurred_at <= range_end,
        ]
    )
    range_violations = db.scalars(
        select(ViolationRecord)
        .where(*range_violation_conditions)
        .order_by(ViolationRecord.id)
    ).all()

    range_order_conditions = list(order_conditions)
    range_order_conditions.extend(
        [
            RectificationOrder.created_at >= range_start,
            RectificationOrder.created_at <= range_end,
        ]
    )
    range_orders = db.scalars(
        select(RectificationOrder)
        .join(
            ViolationRecord,
            RectificationOrder.violation_id == ViolationRecord.id,
        )
        .where(*range_order_conditions)
        .order_by(RectificationOrder.id)
    ).all()

    # 时间趋势：补齐范围内每一天
    day_buckets: dict[date, dict[str, int]] = {}
    current_day = range_start.date()
    last_day = range_end.date()
    while current_day <= last_day:
        day_buckets[current_day] = {"violations": 0, "rectifications": 0}
        current_day += timedelta(days=1)
    for violation in range_violations:
        if violation.occurred_at is not None:
            bucket = day_buckets.get(violation.occurred_at.date())
            if bucket is not None:
                bucket["violations"] += 1
    for order in range_orders:
        if order.created_at is not None:
            bucket = day_buckets.get(order.created_at.date())
            if bucket is not None:
                bucket["rectifications"] += 1
    trend = [
        TrendPointOut(
            date=day.isoformat(),
            violations=bucket["violations"],
            rectifications=bucket["rectifications"],
        )
        for day, bucket in sorted(day_buckets.items())
    ]

    # 实验室分布与处置效率需要的实验室名称
    lab_name_rows = db.execute(select(Lab.id, Lab.name)).all()
    lab_names = {lab_id: name for lab_id, name in lab_name_rows}

    lab_counts: dict[int, dict[str, int]] = defaultdict(
        lambda: {"violations": 0, "rectifications": 0}
    )
    for violation in range_violations:
        lab_counts[violation.lab_id]["violations"] += 1
    order_violation_ids = {order.violation_id for order in range_orders}
    order_lab_map: dict[int, int] = {}
    if order_violation_ids:
        rows = db.execute(
            select(ViolationRecord.id, ViolationRecord.lab_id).where(
                ViolationRecord.id.in_(order_violation_ids)
            )
        ).all()
        order_lab_map = {violation_id: lab_id for violation_id, lab_id in rows}
    for order in range_orders:
        lab_id = order_lab_map.get(order.violation_id)
        if lab_id is not None:
            lab_counts[lab_id]["rectifications"] += 1

    by_lab = [
        LabStatOut(
            lab_id=lab_id,
            lab_name=lab_names.get(lab_id, f"实验室#{lab_id}"),
            violations=counts["violations"],
            rectifications=counts["rectifications"],
        )
        for lab_id, counts in lab_counts.items()
        if counts["violations"] or counts["rectifications"]
    ]
    by_lab.sort(key=lambda item: (-item.violations, -item.rectifications, item.lab_id))

    type_counts = Counter(violation.type for violation in range_violations)
    by_type = [
        TypeStatOut(
            type=violation_type,
            label=violation_type_label(violation_type),
            count=count,
        )
        for violation_type, count in sorted(
            type_counts.items(), key=lambda item: (-item[1], item[0])
        )
    ]

    status_counts = Counter(order.status for order in range_orders)
    rectification_status = [
        StatusStatOut(
            status=status,
            label=RECTIFICATION_STATUS_LABELS[status],
            count=status_counts.get(status, 0),
        )
        for status in RECTIFICATION_STATUS_ORDER
    ]

    efficiency_groups: dict[int, list[float]] = defaultdict(list)
    for order in range_orders:
        if (
            order.status != "reviewed"
            or order.reviewed_at is None
            or order.created_at is None
        ):
            continue
        lab_id = order_lab_map.get(order.violation_id)
        if lab_id is None:
            continue
        hours = max(
            0.0,
            (order.reviewed_at - order.created_at).total_seconds() / 3600,
        )
        efficiency_groups[lab_id].append(hours)
    efficiency_by_lab = [
        EfficiencyStatOut(
            lab_id=lab_id,
            lab_name=lab_names.get(lab_id, f"实验室#{lab_id}"),
            reviewed_count=len(hours_list),
            avg_hours=round(sum(hours_list) / len(hours_list), 2),
        )
        for lab_id, hours_list in efficiency_groups.items()
    ]
    efficiency_by_lab.sort(key=lambda item: (-item.avg_hours, item.lab_id))

    return ReportDashboardOut(
        overview=overview,
        trend=trend,
        by_lab=by_lab,
        by_type=by_type,
        rectification_status=rectification_status,
        efficiency_by_lab=efficiency_by_lab,
        range_start=range_start,
        range_end=range_end,
        lab_id=lab_filter,
    )


# ===== 报表导出 =====
VIOLATION_EXPORT_HEADERS = [
    "违规ID",
    "违规类型",
    "类型编码",
    "来源",
    "置信度",
    "实验室",
    "摄像头",
    "责任人",
    "状态",
    "发生时间",
    "确认人",
    "确认时间",
    "备注",
    "抓拍路径",
]

RECTIFICATION_EXPORT_HEADERS = [
    "整改单号",
    "违规ID",
    "违规类型",
    "实验室",
    "责任人",
    "状态",
    "截止时间",
    "是否逾期",
    "整改措施",
    "开始处理时间",
    "提交整改时间",
    "复核人",
    "复核意见",
    "复核时间",
    "创建时间",
]

POINT_EXPORT_HEADERS = [
    "台账ID",
    "学生姓名",
    "学号",
    "变动值",
    "变动原因",
    "关联违规ID",
    "关联整改单ID",
    "变动后余额",
    "操作人",
    "变动时间",
]


def build_violation_export_rows(
    db: Session,
    *,
    lab_ids: list[int] | None,
    status_filter: str | None,
    type_filter: str | None,
    source: str | None,
    start_time: datetime | None,
    end_time: datetime | None,
) -> tuple[list[str], list[list]]:
    conditions = []
    if lab_ids is not None:
        conditions.append(ViolationRecord.lab_id.in_(lab_ids))
    if status_filter:
        conditions.append(ViolationRecord.status == status_filter)
    if type_filter:
        conditions.append(ViolationRecord.type == type_filter)
    if source:
        conditions.append(ViolationRecord.source == source)
    if start_time is not None:
        conditions.append(ViolationRecord.occurred_at >= start_time)
    if end_time is not None:
        conditions.append(ViolationRecord.occurred_at <= end_time)
    records = db.scalars(
        select(ViolationRecord)
        .where(*conditions)
        .order_by(ViolationRecord.occurred_at.desc(), ViolationRecord.id.desc())
    ).all()

    lab_map = _name_map(
        db, Lab, {item.lab_id for item in records}, [Lab.id, Lab.name]
    )
    camera_map = _name_map(
        db,
        Camera,
        {item.camera_id for item in records if item.camera_id},
        [Camera.id, Camera.name],
    )
    user_ids = {item.user_id for item in records if item.user_id}
    user_ids.update(
        item.confirmed_by for item in records if item.confirmed_by
    )
    user_map = _name_map(
        db, User, user_ids, [User.id, User.real_name, User.username]
    )
    rows: list[list] = []
    for record in records:
        rows.append(
            [
                record.id,
                violation_type_label(record.type),
                record.type,
                SOURCE_LABELS.get(record.source, record.source),
                f"{record.confidence:.3f}"
                if record.confidence is not None
                else "",
                _display_name(lab_map.get(record.lab_id)),
                _display_name(
                    camera_map.get(record.camera_id)
                    if record.camera_id
                    else None
                ),
                _display_name(
                    user_map.get(record.user_id) if record.user_id else None
                ),
                VIOLATION_STATUS_LABELS.get(record.status, record.status),
                _format_dt(record.occurred_at),
                _display_name(
                    user_map.get(record.confirmed_by)
                    if record.confirmed_by
                    else None
                ),
                _format_dt(record.confirmed_at),
                record.remark or "",
                record.snapshot_path or "",
            ]
        )
    return VIOLATION_EXPORT_HEADERS, rows


def build_rectification_export_rows(
    db: Session,
    *,
    lab_ids: list[int] | None,
    status_filter: str | None,
    assignee_id: int | None = None,
    start_time: datetime | None,
    end_time: datetime | None,
) -> tuple[list[str], list[list]]:
    conditions = []
    if lab_ids is not None:
        conditions.append(ViolationRecord.lab_id.in_(lab_ids))
    if status_filter:
        conditions.append(RectificationOrder.status == status_filter)
    if assignee_id is not None:
        conditions.append(RectificationOrder.assignee_id == assignee_id)
    if start_time is not None:
        conditions.append(RectificationOrder.created_at >= start_time)
    if end_time is not None:
        conditions.append(RectificationOrder.created_at <= end_time)
    orders = db.scalars(
        select(RectificationOrder)
        .join(
            ViolationRecord,
            RectificationOrder.violation_id == ViolationRecord.id,
        )
        .where(*conditions)
        .order_by(RectificationOrder.created_at.desc(), RectificationOrder.id.desc())
    ).all()
    violation_ids = {order.violation_id for order in orders}
    violation_map = (
        {
            violation.id: violation
            for violation in db.scalars(
                select(ViolationRecord).where(
                    ViolationRecord.id.in_(violation_ids)
                )
            ).all()
        }
        if violation_ids
        else {}
    )
    lab_map = _name_map(
        db,
        Lab,
        {violation.lab_id for violation in violation_map.values()},
        [Lab.id, Lab.name],
    )
    user_ids = {order.assignee_id for order in orders if order.assignee_id}
    user_ids.update(
        order.reviewer_id for order in orders if order.reviewer_id
    )
    user_map = _name_map(
        db, User, user_ids, [User.id, User.real_name, User.username]
    )
    now = datetime.now()
    rows: list[list] = []
    for order in orders:
        violation = violation_map.get(order.violation_id)
        overdue = bool(
            order.deadline is not None
            and order.status != "reviewed"
            and now > order.deadline
        )
        rows.append(
            [
                order.order_no,
                order.violation_id,
                violation_type_label(violation.type) if violation else "",
                _display_name(
                    lab_map.get(violation.lab_id) if violation else None
                ),
                _display_name(
                    user_map.get(order.assignee_id)
                    if order.assignee_id
                    else None
                ),
                RECTIFICATION_STATUS_LABELS.get(order.status, order.status),
                _format_dt(order.deadline),
                "是" if overdue else "否",
                order.measures or "",
                _format_dt(order.started_at),
                _format_dt(order.rectified_at),
                _display_name(
                    user_map.get(order.reviewer_id)
                    if order.reviewer_id
                    else None
                ),
                order.review_comment or "",
                _format_dt(order.reviewed_at),
                _format_dt(order.created_at),
            ]
        )
    return RECTIFICATION_EXPORT_HEADERS, rows


def build_point_export_rows(
    db: Session,
    *,
    user_id: int | None,
    start_time: datetime | None,
    end_time: datetime | None,
) -> tuple[list[str], list[list]]:
    conditions = []
    if user_id is not None:
        conditions.append(PointLog.user_id == user_id)
    if start_time is not None:
        conditions.append(PointLog.created_at >= start_time)
    if end_time is not None:
        conditions.append(PointLog.created_at <= end_time)
    logs = db.scalars(
        select(PointLog)
        .where(*conditions)
        .order_by(PointLog.created_at.desc(), PointLog.id.desc())
    ).all()
    user_ids = {log.user_id for log in logs}
    user_ids.update(log.operator_id for log in logs if log.operator_id)
    user_map = _name_map(
        db,
        User,
        user_ids,
        [User.id, User.real_name, User.username, User.student_no],
    )
    rows: list[list] = []
    for log in logs:
        user_info = user_map.get(log.user_id)
        operator_info = (
            user_map.get(log.operator_id) if log.operator_id else None
        )
        rows.append(
            [
                log.id,
                _display_name(user_info[:2]) if user_info else "",
                (user_info[2] or "") if user_info and len(user_info) > 2 else "",
                log.change_value,
                log.reason,
                log.violation_id if log.violation_id is not None else "",
                log.order_id if log.order_id is not None else "",
                log.balance_after,
                _display_name(operator_info[:2]) if operator_info else "",
                _format_dt(log.created_at),
            ]
        )
    return POINT_EXPORT_HEADERS, rows


_FORMULA_TRIGGER_CHARS = ("=", "+", "-", "@", "\t", "\r")


def _sanitize_export_value(value):
    """避免用户填写的内容在 CSV/XLSX 中被电子表格软件当作公式执行。"""
    if isinstance(value, str):
        if value.lstrip()[:1] in _FORMULA_TRIGGER_CHARS:
            return "'" + value
    return value


def _csv_bytes(headers: list[str], rows: list[list]) -> bytes:
    buffer = StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(
        [_sanitize_export_value(value) for value in row] for row in rows
    )
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def _xlsx_bytes(headers: list[str], rows: list[list]) -> bytes:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
    except ImportError as exc:  # pragma: no cover - 部署环境依赖问题
        raise HTTPException(
            status_code=500,
            detail="服务器未安装 openpyxl，暂不支持 Excel 导出，请使用 CSV",
        ) from exc
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "数据"
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for row in rows:
        sheet.append(
            [
                "" if value is None else _sanitize_export_value(value)
                for value in row
            ]
        )
    sheet.freeze_panes = "A2"
    for column_cells in sheet.columns:
        max_length = 0
        for cell in column_cells:
            text = "" if cell.value is None else str(cell.value)
            length = sum(2 if ord(char) > 127 else 1 for char in text)
            max_length = max(max_length, length)
        sheet.column_dimensions[column_cells[0].column_letter].width = min(
            max(max_length + 2, 10), 60
        )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_export_response(
    filename_prefix: str,
    headers: list[str],
    rows: list[list],
    export_format: str,
) -> Response:
    if export_format == "xlsx":
        content = _xlsx_bytes(headers, rows)
        media_type = (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
    else:
        content = _csv_bytes(headers, rows)
        media_type = "text/csv; charset=utf-8"
    filename = (
        f"{filename_prefix}_{datetime.now():%Y%m%d_%H%M%S}.{export_format}"
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
