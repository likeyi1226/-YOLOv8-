from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

NETWORK_SOURCE_PREFIXES = (
    "rtsp://",
    "rtsps://",
    "http://",
    "https://",
    "file://",
)


def validate_camera_source(source_type: str, stream_url: str) -> None:
    """校验摄像头源类型与视频源地址是否匹配。

    - RTSP 源必须使用 rtsp:// 或 rtsps:// 地址；
    - 本地文件源必须填写本地路径，不能填写网络协议地址。
    不合法时抛出 ValueError（由接口层转换为 400）。
    """
    url = (stream_url or "").strip()
    if not url:
        raise ValueError("视频源地址不能为空")
    lowered = url.lower()
    if source_type == "rtsp":
        if not lowered.startswith(("rtsp://", "rtsps://")):
            raise ValueError(
                "源类型为 RTSP 时，视频源地址必须以 rtsp:// 或 rtsps:// 开头"
            )
        return
    if lowered.startswith(NETWORK_SOURCE_PREFIXES):
        raise ValueError(
            "本地视频文件请填写本地路径（例如 storage/sample.mp4）；"
            "如为网络视频，请将源类型改为 RTSP"
        )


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
