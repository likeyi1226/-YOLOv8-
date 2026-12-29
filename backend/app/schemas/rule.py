from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PPECode = Literal["goggles", "glove", "mask", "shoes", "helmet", "coat"]


def _dedupe_ppe(value):
    if value is None:
        return value
    return list(dict.fromkeys(value))


def _validate_zone(value):
    if value is None:
        return value
    if 0 < len(value) < 3:
        raise ValueError("危险区域至少需要 3 个顶点")
    for point in value:
        if len(point) != 2:
            raise ValueError("危险区域坐标应为 [x, y]")
        if not (0 <= point[0] <= 1 and 0 <= point[1] <= 1):
            raise ValueError("危险区域坐标应在 0–1 之间（归一化坐标）")
    return value


class DetectRuleCreate(BaseModel):
    lab_id: int
    camera_id: int | None = None
    name: str = Field(default="默认规则", min_length=1, max_length=100)
    required_ppe: list[PPECode] = Field(default_factory=list)
    conf_threshold: float = Field(default=0.5, ge=0.05, le=1.0)
    confirm_frames: int = Field(default=5, ge=1, le=300)
    cooldown_sec: int = Field(default=30, ge=0, le=86400)
    danger_zone_json: list[list[float]] | None = None
    intrusion_enabled: bool = False

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("规则名称不能为空")
        return value

    @field_validator("required_ppe")
    @classmethod
    def _check_ppe(cls, value):
        return _dedupe_ppe(value)

    @field_validator("danger_zone_json")
    @classmethod
    def _check_zone(cls, value):
        return _validate_zone(value)


class DetectRuleUpdate(BaseModel):
    lab_id: int | None = None
    camera_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=100)
    required_ppe: list[PPECode] | None = None
    conf_threshold: float | None = Field(default=None, ge=0.05, le=1.0)
    confirm_frames: int | None = Field(default=None, ge=1, le=300)
    cooldown_sec: int | None = Field(default=None, ge=0, le=86400)
    danger_zone_json: list[list[float]] | None = None
    intrusion_enabled: bool | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("规则名称不能为空")
        return value

    @field_validator("required_ppe")
    @classmethod
    def _check_ppe(cls, value):
        return _dedupe_ppe(value)

    @field_validator("danger_zone_json")
    @classmethod
    def _check_zone(cls, value):
        return _validate_zone(value)


class DetectRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lab_id: int
    lab_name: str | None = None
    camera_id: int | None = None
    camera_name: str | None = None
    name: str
    required_ppe: list[str]
    conf_threshold: float
    confirm_frames: int
    cooldown_sec: int
    danger_zone_json: list[list[float]] | None = None
    intrusion_enabled: bool
    created_at: datetime
    updated_at: datetime
