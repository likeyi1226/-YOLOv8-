from datetime import datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class LabCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    location: str = Field(default="", max_length=200)
    manager_id: int | None = None
    open_start: time = time(8, 0)
    open_end: time = time(22, 0)
    description: str | None = Field(default=None, max_length=255)
    status: Literal["active", "disabled"] = "active"

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("实验室名称不能为空")
        return value

    @model_validator(mode="after")
    def _check_open_time(self):
        if self.open_start >= self.open_end:
            raise ValueError("开放开始时间必须早于结束时间")
        return self


class LabUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    location: str | None = Field(default=None, max_length=200)
    manager_id: int | None = None
    open_start: time | None = None
    open_end: time | None = None
    description: str | None = Field(default=None, max_length=255)
    status: Literal["active", "disabled"] | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("实验室名称不能为空")
        return value

    @model_validator(mode="after")
    def _check_open_time(self):
        if (
            self.open_start is not None
            and self.open_end is not None
            and self.open_start >= self.open_end
        ):
            raise ValueError("开放开始时间必须早于结束时间")
        return self


class LabOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    location: str
    manager_id: int | None = None
    manager_name: str | None = None
    open_start: time
    open_end: time
    status: str
    description: str | None = None
    created_at: datetime
    updated_at: datetime
