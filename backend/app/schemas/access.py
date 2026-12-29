from datetime import datetime, time

from pydantic import BaseModel, Field, field_validator, model_validator


class AccessCreate(BaseModel):
    lab_id: int
    purpose: str = Field(min_length=1, max_length=200)
    start_time: datetime
    end_time: datetime

    @field_validator("purpose")
    @classmethod
    def _strip_purpose(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("申请事由不能为空")
        return value

    @model_validator(mode="after")
    def _check_time(self):
        if self.end_time <= self.start_time:
            raise ValueError("结束时间必须晚于开始时间")
        if self.end_time <= datetime.now():
            raise ValueError("预约结束时间必须晚于当前时间")
        return self


class AccessReviewRequest(BaseModel):
    approved: bool


class AccessOut(BaseModel):
    id: int
    user_id: int
    user_name: str | None = None
    username: str | None = None
    student_no: str | None = None
    lab_id: int
    lab_name: str | None = None
    purpose: str
    start_time: datetime
    end_time: datetime
    status: str
    approver_id: int | None = None
    approver_name: str | None = None
    approved_at: datetime | None = None
    checkin_time: datetime | None = None
    checkout_time: datetime | None = None
    created_at: datetime
    updated_at: datetime


class AccessStatusOut(BaseModel):
    lab_id: int
    lab_name: str | None = None
    allowed: bool
    lab_open: bool
    valid_registration_count: int
    checked_in_count: int
    current_time: datetime
    open_start: time
    open_end: time
    reason: str
