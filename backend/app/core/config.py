"""应用配置：统一从环境变量 / backend/.env 读取。"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "明安实验室安全行为智能监测系统"
    app_version: str = "0.1.0"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = (
        "mysql+pymysql://lab_user:lab_pass@127.0.0.1:3306/"
        "lab_safety?charset=utf8mb4"
    )
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    storage_dir: Path = REPO_ROOT / "storage"
    internal_api_token: str = "lab-safety-internal-token"
    rectification_deadline_days: int = 3
    low_points_threshold: int = 60
    sql_echo: bool = False

    @property
    def cors_origins_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


INSECURE_JWT_SECRETS = {
    "change-me-in-production",
    "replace-with-a-long-random-string",
}
INSECURE_INTERNAL_TOKENS = {
    "lab-safety-internal-token",
    "change-me-in-production",
}


def validate_runtime_settings(settings: Settings) -> None:
    """生产环境禁止使用示例密钥，避免 JWT 伪造和内部接口被冒用。"""
    if settings.environment.strip().lower() in {"development", "test"}:
        return
    problems: list[str] = []
    if (
        settings.jwt_secret_key in INSECURE_JWT_SECRETS
        or len(settings.jwt_secret_key) < 32
    ):
        problems.append("JWT_SECRET_KEY 必须设置为至少 32 位的随机字符串")
    if (
        settings.internal_api_token in INSECURE_INTERNAL_TOKENS
        or len(settings.internal_api_token) < 16
    ):
        problems.append("INTERNAL_API_TOKEN 必须设置为至少 16 位的随机字符串")
    if problems:
        raise RuntimeError("生产环境配置不安全：" + "；".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
