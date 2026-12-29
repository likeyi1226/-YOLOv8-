from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Detection(BaseModel):
    model_config = ConfigDict(extra="ignore")

    model: Literal["ppe", "person"]
    class_id: int
    class_name: str
    confidence: float = Field(ge=0, le=1)
    bbox: tuple[float, float, float, float] = Field(
        description="x1, y1, x2, y2 像素坐标"
    )


class FrameResult(BaseModel):
    width: int
    height: int
    person_count: int = 0
    ppe_count: int = 0
    detections: list[Detection] = Field(default_factory=list)
    elapsed_ms: float | None = None


class ModelInfo(BaseModel):
    name: str
    path: str
    exists: bool
    loaded: bool


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    device: str
    models: list[ModelInfo]
