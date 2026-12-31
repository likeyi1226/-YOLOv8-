import pytest

from app.core.config import Settings, validate_runtime_settings


def test_root(client):
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["app"] == "明安实验室安全行为智能监测系统"
    assert body["health"] == "/api/v1/health"


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["environment"] == "test"
    assert "server_time" in body


def test_production_rejects_insecure_default_secrets():
    insecure = Settings(
        environment="production",
        jwt_secret_key="change-me-in-production",
        internal_api_token="lab-safety-internal-token",
    )
    with pytest.raises(RuntimeError, match="生产环境配置不安全"):
        validate_runtime_settings(insecure)

    validate_runtime_settings(
        Settings(
            environment="production",
            jwt_secret_key="k" * 40,
            internal_api_token="t" * 24,
        )
    )
    # 开发和测试环境允许使用示例配置
    validate_runtime_settings(
        Settings(
            environment="development",
            jwt_secret_key="change-me-in-production",
            internal_api_token="lab-safety-internal-token",
        )
    )
