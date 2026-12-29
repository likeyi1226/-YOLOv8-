from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ViolationOut(BaseModel):
    id: int
    lab_id: int
    lab_name: str | None = None
    camera_id: int | None = None
    camera_name: str | None = None
    user_id: int | None = None
    user_name: str | None = None
    type: str
    confidence: float | None = None
    source: str
    snapshot_path: str | None = None
    snapshot_url: str | None = None
    occurred_at: datetime
    status: str
    confirmed_by: int | None = None
    confirmer_name: str | None = None
    confirmed_at: datetime | None = None
    remark: str | None = None
    created_at: datetime
    updated_at: datetime


class ViolationConfirm(BaseModel):
    user_id: int | None = None
    remark: str | None = Field(default=None, max_length=500)


class ViolationIgnore(BaseModel):
    remark: str | None = Field(default=None, max_length=500)


class ViolationInternalCreate(BaseModel):
    lab_id: int
    camera_id: int | None = None
    type: str = Field(min_length=1, max_length=30)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    source: Literal["ppe", "intrusion", "access"] = "ppe"
    snapshot_path: str | None = Field(default=None, max_length=500)
    occurred_at: datetime | None = None
    remark: str | None = Field(default=None, max_length=500)

    @field_validator("snapshot_path")
    @classmethod
    def _safe_snapshot_path(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.replace("\\", "/")
        if normalized.startswith("/") or ".." in normalized.split("/"):
            raise ValueError("snapshot_path 必须是 storage 下的相对路径")
        if not normalized.startswith("snapshots/"):
            raise ValueError("snapshot_path 必须以 snapshots/ 开头")
        return normalized
