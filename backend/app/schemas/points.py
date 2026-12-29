from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PointRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    violation_type: str
    deduct_points: int
    overdue_extra_points: int
    enabled: bool
    description: str
    updated_at: datetime


class PointRuleUpdate(BaseModel):
    deduct_points: int | None = Field(default=None, ge=0, le=1000)
    overdue_extra_points: int | None = Field(default=None, ge=0, le=1000)
    enabled: bool | None = None
    description: str | None = Field(default=None, max_length=200)


class PointLogOut(BaseModel):
    id: int
    user_id: int
    user_name: str | None = None
    change_value: int
    reason: str
    violation_id: int | None = None
    order_id: int | None = None
    balance_after: int
    operator_id: int | None = None
    operator_name: str | None = None
    created_at: datetime


class StudentPointsOut(BaseModel):
    id: int
    username: str
    real_name: str
    student_no: str | None = None
    points_balance: int
    low: bool = False
    is_active: bool


class PointsSummaryOut(BaseModel):
    threshold: int
    student_count: int
    low_count: int


class MyPointsOut(BaseModel):
    user_id: int
    username: str
    real_name: str
    student_no: str | None = None
    points_balance: int
    threshold: int
    low: bool
