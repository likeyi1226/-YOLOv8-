"""AI 服务配置（环境变量优先，默认使用 ai_service/models 下的权重）。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

AI_DIR = Path(__file__).resolve().parents[1]
MODEL_DIR = AI_DIR / "models"


def _env_path(name: str, default: Path) -> Path:
    value = os.getenv(name)
    return Path(value).expanduser() if value else default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    app_name: str = "明安实验室 AI 检测服务"
    app_version: str = "0.2.0"
    ppe_model_path: Path = field(
        default_factory=lambda: _env_path("LAB_PPE_MODEL_PATH", MODEL_DIR / "best.pt")
    )
    person_model_path: Path = field(
        default_factory=lambda: _env_path(
            "LAB_PERSON_MODEL_PATH", MODEL_DIR / "yolov8n.pt"
        )
    )
    device: str = field(default_factory=lambda: os.getenv("LAB_MODEL_DEVICE", "auto"))
    ppe_conf: float = field(
        default_factory=lambda: _env_float("LAB_PPE_CONF", 0.5)
    )
    person_conf: float = field(
        default_factory=lambda: _env_float("LAB_PERSON_CONF", 0.5)
    )
    ppe_imgsz: int = field(default_factory=lambda: _env_int("LAB_PPE_IMGSZ", 640))
    person_imgsz: int = field(
        default_factory=lambda: _env_int("LAB_PERSON_IMGSZ", 640)
    )
    person_class_id: int = 0
    video_sample_every: int = field(
        default_factory=lambda: max(1, _env_int("LAB_VIDEO_SAMPLE_EVERY", 5))
    )
    storage_dir: Path = field(
        default_factory=lambda: _env_path("LAB_STORAGE_DIR", AI_DIR.parent / "storage")
    )
    backend_url: str = field(
        default_factory=lambda: os.getenv(
            "LAB_BACKEND_URL", "http://127.0.0.1:8000"
        ).rstrip("/")
    )
    internal_api_token: str = field(
        default_factory=lambda: os.getenv(
            "LAB_INTERNAL_TOKEN", "lab-safety-internal-token"
        )
    )
    report_violations: bool = field(
        default_factory=lambda: os.getenv("LAB_REPORT_VIOLATIONS", "1").lower()
        not in ("0", "false", "no", "off")
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
