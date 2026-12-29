from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

RoleName = Literal["admin", "lab_admin", "student"]


def _empty_to_none(value):
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    real_name: str
    student_no: str | None = None
    role: str
    phone: str | None = None
    points_balance: int
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=72)
    real_name: str = Field(min_length=1, max_length=50)
    role: RoleName = "student"
    student_no: str | None = Field(default=None, max_length=30)
    phone: str | None = Field(default=None, max_length=20)

    @field_validator("username", "real_name")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("不能为空")
        return value

    @field_validator("student_no", "phone", mode="before")
    @classmethod
    def _normalize_optional(cls, value):
        return _empty_to_none(value)


class UserUpdate(BaseModel):
    password: str | None = Field(default=None, min_length=6, max_length=72)
    real_name: str | None = Field(default=None, min_length=1, max_length=50)
    role: RoleName | None = None
    student_no: str | None = Field(default=None, max_length=30)
    phone: str | None = Field(default=None, max_length=20)
    is_active: bool | None = None

    @field_validator("real_name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("姓名不能为空")
        return value

    @field_validator("student_no", "phone", mode="before")
    @classmethod
    def _normalize_optional(cls, value):
        return _empty_to_none(value)
