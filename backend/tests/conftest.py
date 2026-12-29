"""测试环境：默认使用内存 SQLite，避免依赖本地 MySQL。"""
import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET_KEY"] = "test-only-secret-key-for-pytest-32bytes"
os.environ["INTERNAL_API_TOKEN"] = "test-internal-token"

import pytest
from fastapi.testclient import TestClient

import app.models  # noqa: F401  # 注册全部 ORM 模型
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.main import app
from app.scripts.seed import seed_database


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def seeded(reset_database):
    with SessionLocal() as db:
        seed_database(db)
    yield


def _login_headers(client, username: str, password: str) -> dict:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def admin_headers(client, seeded):
    return _login_headers(client, "admin", "admin123")


@pytest.fixture
def labadmin_headers(client, seeded):
    return _login_headers(client, "labadmin", "labadmin123")


@pytest.fixture
def student_headers(client, seeded):
    return _login_headers(client, "student", "student123")
