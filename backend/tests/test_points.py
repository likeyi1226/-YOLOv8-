from datetime import datetime, timedelta

from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models import Notification

INTERNAL_HEADERS = {"X-Internal-Token": "test-internal-token"}


def _login(client, username, password):
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_camera(client, admin_headers, name="A301 入口摄像头"):
    response = client.post(
        "/api/v1/cameras",
        headers=admin_headers,
        json={
            "lab_id": 1,
            "name": name,
            "stream_url": "storage/sample.mp4",
            "source_type": "file",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_violation(client, camera_id, type="no_goggles"):
    response = client.post(
        "/api/v1/internal/violations",
        headers=INTERNAL_HEADERS,
        json={
            "lab_id": 1,
            "camera_id": camera_id,
            "type": type,
            "confidence": 0.88,
            "source": "ppe",
            "snapshot_path": "snapshots/20261229/test.jpg",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _find_user_id(client, admin_headers, username):
    users = client.get(
        "/api/v1/users",
        headers=admin_headers,
        params={"keyword": username, "page_size": 50},
    ).json()["items"]
    return next(user["id"] for user in users if user["username"] == username)


def _confirm(client, admin_headers, violation_id, user_id=None):
    payload = {"user_id": user_id} if user_id is not None else {}
    response = client.put(
        f"/api/v1/violations/{violation_id}/confirm",
        headers=admin_headers,
        json=payload,
    )
    return response


def test_confirm_deducts_points_and_is_idempotent(
    client, seeded, admin_headers, student_headers
):
    camera = _create_camera(client, admin_headers)
    violation = _create_violation(client, camera["id"])
    student_id = _find_user_id(client, admin_headers, "student")

    before = client.get("/api/v1/points/me", headers=student_headers).json()
    assert before["points_balance"] == 100
    assert before["low"] is False
    assert before["threshold"] == 60

    confirmed = _confirm(client, admin_headers, violation["id"], student_id)
    assert confirmed.status_code == 200

    after = client.get("/api/v1/points/me", headers=student_headers).json()
    assert after["points_balance"] == 98
    ledger = client.get("/api/v1/points/ledger", headers=student_headers).json()
    assert ledger["total"] == 1
    log = ledger["items"][0]
    assert log["change_value"] == -2
    assert log["balance_after"] == 98
    assert log["violation_id"] == violation["id"]
    assert log["order_id"] is None
    assert log["user_name"] == "李培强"
    assert log["operator_name"] == "系统管理员"
    assert "违规扣分" in log["reason"]
    assert "护目镜" in log["reason"]

    # 重复确认/仅改备注不能重复扣分
    reconfirm = client.put(
        f"/api/v1/violations/{violation['id']}/confirm",
        headers=admin_headers,
        json={"user_id": student_id, "remark": "仅补充备注"},
    )
    assert reconfirm.status_code == 200
    assert (
        client.get("/api/v1/points/me", headers=student_headers).json()[
            "points_balance"
        ]
        == 98
    )
    assert (
        client.get("/api/v1/points/ledger", headers=student_headers).json()[
            "total"
        ]
        == 1
    )

    # 已确认违规不能更换责任人
    other_user_id = _find_user_id(client, admin_headers, "admin")
    change_user = client.put(
        f"/api/v1/violations/{violation['id']}/confirm",
        headers=admin_headers,
        json={"user_id": other_user_id},
    )
    assert change_user.status_code == 400


def test_confirm_without_responsible_then_assign(
    client, seeded, admin_headers, student_headers
):
    camera = _create_camera(client, admin_headers)
    violation = _create_violation(client, camera["id"])
    no_user = _confirm(client, admin_headers, violation["id"], None)
    assert no_user.status_code == 200
    assert (
        client.get("/api/v1/points/me", headers=student_headers).json()[
            "points_balance"
        ]
        == 100
    )
    student_id = _find_user_id(client, admin_headers, "student")
    assigned = _confirm(client, admin_headers, violation["id"], student_id)
    assert assigned.status_code == 200
    assert (
        client.get("/api/v1/points/me", headers=student_headers).json()[
            "points_balance"
        ]
        == 98
    )


def test_point_rules_students_summary_and_low_warning(
    client,
    seeded,
    admin_headers,
    labadmin_headers,
    student_headers,
):
    rules = client.get("/api/v1/points/rules", headers=admin_headers)
    assert rules.status_code == 200
    assert len(rules.json()) == 8
    goggles_rule = next(
        rule for rule in rules.json() if rule["violation_type"] == "no_goggles"
    )
    assert goggles_rule["deduct_points"] == 2
    assert (
        client.get("/api/v1/points/rules", headers=labadmin_headers).status_code
        == 200
    )
    assert (
        client.get("/api/v1/points/rules", headers=student_headers).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/v1/points/rules/{goggles_rule['id']}",
            headers=labadmin_headers,
            json={"deduct_points": 4},
        ).status_code
        == 403
    )
    updated = client.put(
        f"/api/v1/points/rules/{goggles_rule['id']}",
        headers=admin_headers,
        json={
            "deduct_points": 4,
            "overdue_extra_points": 3,
            "description": "未佩戴护目镜（测试）",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["deduct_points"] == 4
    assert updated.json()["overdue_extra_points"] == 3

    camera = _create_camera(client, admin_headers)
    student_id = _find_user_id(client, admin_headers, "student")
    first = _create_violation(client, camera["id"])
    assert _confirm(client, admin_headers, first["id"], student_id).status_code == 200
    assert (
        client.get("/api/v1/points/me", headers=student_headers).json()[
            "points_balance"
        ]
        == 96
    )

    students = client.get(
        "/api/v1/points/students", headers=admin_headers
    ).json()
    assert students["total"] == 1
    student_row = students["items"][0]
    assert student_row["real_name"] == "李培强"
    assert student_row["points_balance"] == 96
    assert student_row["low"] is False
    assert (
        client.get("/api/v1/points/students", headers=labadmin_headers).status_code
        == 200
    )
    assert (
        client.get("/api/v1/points/students", headers=student_headers).status_code
        == 403
    )
    summary = client.get("/api/v1/points/summary", headers=admin_headers).json()
    assert summary == {"threshold": 60, "student_count": 1, "low_count": 0}

    # 把扣分调大，制造一次跌破预警线
    client.put(
        f"/api/v1/points/rules/{goggles_rule['id']}",
        headers=admin_headers,
        json={"deduct_points": 50},
    )
    second = _create_violation(client, camera["id"])
    assert _confirm(client, admin_headers, second["id"], student_id).status_code == 200
    assert (
        client.get("/api/v1/points/me", headers=student_headers).json()[
            "points_balance"
        ]
        == 46
    )
    me = client.get("/api/v1/points/me", headers=student_headers).json()
    assert me["low"] is True
    low_students = client.get(
        "/api/v1/points/students",
        headers=admin_headers,
        params={"low_only": True},
    ).json()
    assert low_students["total"] == 1
    assert low_students["items"][0]["low"] is True
    assert (
        client.get("/api/v1/points/summary", headers=admin_headers).json()[
            "low_count"
        ]
        == 1
    )
    with SessionLocal() as db:
        count = db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == student_id,
                Notification.type == "points",
            )
        )
        assert count == 1
        notice = db.scalar(
            select(Notification).where(
                Notification.user_id == student_id,
                Notification.type == "points",
            )
        )
        assert notice.title == "安全积分预警"
        assert "46" in notice.content


def test_ledger_role_isolation_and_filters(
    client, seeded, admin_headers, student_headers
):
    created = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "username": "student2",
            "password": "secret123",
            "real_name": "王同学",
            "role": "student",
            "student_no": "20260002",
        },
    )
    assert created.status_code == 201, created.text
    student2_headers = _login(client, "student2", "secret123")
    camera = _create_camera(client, admin_headers)
    student_id = _find_user_id(client, admin_headers, "student")
    first = _create_violation(client, camera["id"], "no_goggles")
    second = _create_violation(client, camera["id"], "no_glove")
    _confirm(client, admin_headers, first["id"], student_id)
    _confirm(client, admin_headers, second["id"], student_id)

    own = client.get("/api/v1/points/ledger", headers=student_headers).json()
    assert own["total"] == 2
    assert all(item["user_name"] == "李培强" for item in own["items"])
    other = client.get(
        "/api/v1/points/ledger",
        headers=student2_headers,
        params={"user_id": student_id},
    ).json()
    assert other["total"] == 0
    assert (
        client.get("/api/v1/points/me", headers=student2_headers).json()[
            "points_balance"
        ]
        == 100
    )
    admin_all = client.get("/api/v1/points/ledger", headers=admin_headers).json()
    assert admin_all["total"] == 2
    by_violation = client.get(
        "/api/v1/points/ledger",
        headers=admin_headers,
        params={"violation_id": first["id"]},
    ).json()
    assert by_violation["total"] == 1
    assert by_violation["items"][0]["violation_id"] == first["id"]


def test_overdue_settlement_adds_points_once(
    client, seeded, admin_headers, labadmin_headers, student_headers
):
    camera = _create_camera(client, admin_headers)
    violation = _create_violation(client, camera["id"])
    student_id = _find_user_id(client, admin_headers, "student")
    _confirm(client, admin_headers, violation["id"], student_id)
    order = client.get(
        "/api/v1/rectifications", headers=admin_headers
    ).json()["items"][0]
    past = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
    assigned = client.put(
        f"/api/v1/rectifications/{order['id']}/assign",
        headers=admin_headers,
        json={"assignee_id": student_id, "deadline": past},
    )
    assert assigned.status_code == 200
    assert assigned.json()["overdue"] is True

    assert (
        client.post(
            "/api/v1/points/settle-overdue", headers=student_headers
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/points/settle-overdue", headers=labadmin_headers
        ).status_code
        == 403
    )
    settled = client.post(
        "/api/v1/points/settle-overdue", headers=admin_headers
    )
    assert settled.status_code == 200
    body = settled.json()
    assert body["settled_orders"] == 1
    assert body["deducted_points"] == 2
    assert (
        client.get("/api/v1/points/me", headers=student_headers).json()[
            "points_balance"
        ]
        == 96
    )
    ledger = client.get("/api/v1/points/ledger", headers=student_headers).json()
    assert ledger["total"] == 2
    overdue_log = next(
        item for item in ledger["items"] if item["order_id"] == order["id"]
    )
    assert overdue_log["change_value"] == -2
    assert "逾期未整改追加扣分" in overdue_log["reason"]
    assert overdue_log["balance_after"] == 96

    again = client.post(
        "/api/v1/points/settle-overdue", headers=admin_headers
    ).json()
    assert again["settled_orders"] == 0
    assert again["skipped_orders"] >= 1
    assert (
        client.get("/api/v1/points/me", headers=student_headers).json()[
            "points_balance"
        ]
        == 96
    )
