from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CameraCreate(BaseModel):
    lab_id: int
    name: str = Field(min_length=1, max_length=100)
    stream_url: str = Field(default="", max_length=500)
    source_type: Literal["file", "rtsp"] = "file"
    status: Literal["active", "disabled"] = "active"

    @field_validator("name", "stream_url")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class CameraUpdate(BaseModel):
    lab_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=100)
    stream_url: str | None = Field(default=None, max_length=500)
    source_type: Literal["file", "rtsp"] | None = None
    status: Literal["active", "disabled"] | None = None

    @field_validator("name", "stream_url")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else value


class CameraOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lab_id: int
    lab_name: str | None = None
    name: str
    stream_url: str
    source_type: str
    status: str
    created_at: datetime
    updated_at: datetime
