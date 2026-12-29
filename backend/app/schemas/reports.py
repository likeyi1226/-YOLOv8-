from datetime import datetime

from pydantic import BaseModel


class OverviewOut(BaseModel):
    today_violations: int
    week_violations: int
    total_violations: int
    pending_rectifications: int
    total_rectifications: int
    reviewed_rectifications: int
    rectification_completion_rate: float
    avg_handling_hours: float | None = None
    low_score_count: int
    student_count: int
    threshold: int


class TrendPointOut(BaseModel):
    date: str
    violations: int
    rectifications: int


class LabStatOut(BaseModel):
    lab_id: int
    lab_name: str
    violations: int
    rectifications: int


class TypeStatOut(BaseModel):
    type: str
    label: str
    count: int


class StatusStatOut(BaseModel):
    status: str
    label: str
    count: int


class EfficiencyStatOut(BaseModel):
    lab_id: int
    lab_name: str
    reviewed_count: int
    avg_hours: float


class ReportDashboardOut(BaseModel):
    overview: OverviewOut
    trend: list[TrendPointOut]
    by_lab: list[LabStatOut]
    by_type: list[TypeStatOut]
    rectification_status: list[StatusStatOut]
    efficiency_by_lab: list[EfficiencyStatOut]
    range_start: datetime
    range_end: datetime
    lab_id: int | None = None
