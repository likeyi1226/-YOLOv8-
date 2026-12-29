from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.db.session import get_db
from app.models import User
from app.schemas.reports import ReportDashboardOut
from app.services.reports import (
    build_dashboard,
    build_export_response,
    build_point_export_rows,
    build_rectification_export_rows,
    build_violation_export_rows,
    resolve_report_lab_scope,
    resolve_report_range,
)

router = APIRouter(prefix="/reports", tags=["统计分析"])


def _ensure_time_order(
    start_time: datetime | None, end_time: datetime | None
) -> None:
    if start_time is not None and end_time is not None and end_time < start_time:
        raise HTTPException(status_code=400, detail="结束时间必须晚于开始时间")


@router.get(
    "/dashboard",
    response_model=ReportDashboardOut,
    summary="统计分析总览与图表数据",
)
def report_dashboard(
    lab_id: int | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> ReportDashboardOut:
    lab_ids = resolve_report_lab_scope(db, current_user, lab_id)
    range_start, range_end = resolve_report_range(start_time, end_time)
    return build_dashboard(
        db,
        lab_ids=lab_ids,
        lab_filter=lab_id,
        range_start=range_start,
        range_end=range_end,
    )


@router.get("/export/violations", summary="导出违规记录（CSV/Excel）")
def export_violations(
    lab_id: int | None = None,
    status_filter: str | None = Query(None, alias="status"),
    type_filter: str | None = Query(None, alias="type"),
    source: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    export_format: Literal["csv", "xlsx"] = Query("csv", alias="format"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> Response:
    _ensure_time_order(start_time, end_time)
    lab_ids = resolve_report_lab_scope(db, current_user, lab_id)
    headers, rows = build_violation_export_rows(
        db,
        lab_ids=lab_ids,
        status_filter=status_filter,
        type_filter=type_filter,
        source=source,
        start_time=start_time,
        end_time=end_time,
    )
    return build_export_response("violations", headers, rows, export_format)


@router.get("/export/rectifications", summary="导出整改记录（CSV/Excel）")
def export_rectifications(
    lab_id: int | None = None,
    status_filter: str | None = Query(None, alias="status"),
    assignee_id: int | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    export_format: Literal["csv", "xlsx"] = Query("csv", alias="format"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "lab_admin")),
) -> Response:
    _ensure_time_order(start_time, end_time)
    lab_ids = resolve_report_lab_scope(db, current_user, lab_id)
    headers, rows = build_rectification_export_rows(
        db,
        lab_ids=lab_ids,
        status_filter=status_filter,
        assignee_id=assignee_id,
        start_time=start_time,
        end_time=end_time,
    )
    return build_export_response(
        "rectifications", headers, rows, export_format
    )


@router.get("/export/points", summary="导出积分台账（CSV/Excel）")
def export_points(
    user_id: int | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    export_format: Literal["csv", "xlsx"] = Query("csv", alias="format"),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "lab_admin")),
) -> Response:
    _ensure_time_order(start_time, end_time)
    headers, rows = build_point_export_rows(
        db,
        user_id=user_id,
        start_time=start_time,
        end_time=end_time,
    )
    return build_export_response("points", headers, rows, export_format)
