from datetime import datetime

from pydantic import BaseModel, Field


class RectificationOut(BaseModel):
    id: int
    order_no: str
    violation_id: int
    violation_type: str
    lab_id: int
    lab_name: str | None = None
    camera_id: int | None = None
    camera_name: str | None = None
    snapshot_url: str | None = None
    occurred_at: datetime | None = None
    assignee_id: int | None = None
    assignee_name: str | None = None
    status: str
    deadline: datetime | None = None
    overdue: bool = False
    measures: str | None = None
    reviewer_id: int | None = None
    reviewer_name: str | None = None
    review_comment: str | None = None
    started_at: datetime | None = None
    rectified_at: datetime | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class RectificationLogOut(BaseModel):
    id: int
    order_id: int
    from_status: str | None = None
    to_status: str
    operator_id: int | None = None
    operator_name: str | None = None
    action: str
    remark: str | None = None
    created_at: datetime


class RectificationDetailOut(RectificationOut):
    logs: list[RectificationLogOut] = Field(default_factory=list)
    violation_remark: str | None = None
    confirmed_by: int | None = None
    confirmer_name: str | None = None
    confirmed_at: datetime | None = None


class RectificationAssignRequest(BaseModel):
    assignee_id: int | None = None
    deadline: datetime | None = None


class RectificationStartRequest(BaseModel):
    remark: str | None = Field(default=None, max_length=500)


class RectificationSubmitRequest(BaseModel):
    measures: str = Field(min_length=1, max_length=2000)
    remark: str | None = Field(default=None, max_length=500)


class RectificationReviewRequest(BaseModel):
    approved: bool
    comment: str | None = Field(default=None, max_length=500)
