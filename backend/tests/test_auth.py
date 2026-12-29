from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import User


def test_login_and_me(client, seeded):
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "admin123"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert data["expires_in"] > 0
    assert data["user"]["username"] == "admin"
    assert data["user"]["role"] == "admin"
    assert "password_hash" not in data["user"]

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {data['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["username"] == "admin"


def test_login_wrong_password_and_unknown_user(client, seeded):
    wrong = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "wrong-password"},
    )
    assert wrong.status_code == 401
    missing = client.post(
        "/api/v1/auth/login",
        json={"username": "not-exists", "password": "whatever"},
    )
    assert missing.status_code == 401


def test_inactive_user_cannot_login(client, seeded):
    with SessionLocal() as db:
        student = db.scalar(select(User).where(User.username == "student"))
        assert student is not None
        student.is_active = False
        db.commit()
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "student", "password": "student123"},
    )
    assert response.status_code == 403


def test_me_without_or_with_invalid_token_is_401(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    invalid = client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer invalid-token"}
    )
    assert invalid.status_code == 401


def test_change_password(client, seeded, student_headers):
    response = client.post(
        "/api/v1/auth/change-password",
        headers=student_headers,
        json={"old_password": "student123", "new_password": "newpass123"},
    )
    assert response.status_code == 200
    old_login = client.post(
        "/api/v1/auth/login",
        json={"username": "student", "password": "student123"},
    )
    assert old_login.status_code == 401
    new_login = client.post(
        "/api/v1/auth/login",
        json={"username": "student", "password": "newpass123"},
    )
    assert new_login.status_code == 200
