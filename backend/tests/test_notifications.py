from datetime import datetime, timedelta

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
    return client.put(
        f"/api/v1/violations/{violation_id}/confirm",
        headers=admin_headers,
        json=payload,
    )


def _unread(client, headers):
    response = client.get(
        "/api/v1/notifications/unread-count", headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()["unread_count"]


def _list(client, headers, **params):
    response = client.get(
        "/api/v1/notifications",
        headers=headers,
        params={"page_size": 100, **params},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_notification_lifecycle_and_read_state(
    client, seeded, admin_headers, labadmin_headers, student_headers
):
    assert _unread(client, student_headers) == 0
    assert _unread(client, admin_headers) == 0
    camera = _create_camera(client, admin_headers)
    violation = _create_violation(client, camera["id"])
    student_id = _find_user_id(client, admin_headers, "student")
    assert _confirm(client, admin_headers, violation["id"], student_id).status_code == 200

    # 违规确认 + 自动生成整改单 → 学生收到 2 条通知
    student_list = _list(client, student_headers)
    assert student_list["total"] == 2
    titles = {item["title"] for item in student_list["items"]}
    assert titles == {"违规确认通知", "新的整改任务"}
    violation_notice = next(
        item for item in student_list["items"] if item["title"] == "违规确认通知"
    )
    assert violation_notice["type"] == "violation"
    assert violation_notice["biz_id"] == f"violation:{violation['id']}"
    assert "未佩戴护目镜" in violation_notice["content"]
    assert "2 分" in violation_notice["content"]
    order_notice = next(
        item for item in student_list["items"] if item["title"] == "新的整改任务"
    )
    assert order_notice["type"] == "rectification"
    assert order_notice["biz_id"].startswith("rectification:")
    assert "整改单" in order_notice["content"]
    assert _unread(client, student_headers) == 2
    # 违规确认由管理员操作，不通知管理员自己
    assert _unread(client, admin_headers) == 0
    # 实验室管理员收到违规告警与待跟进整改提醒
    labadmin_list = _list(client, labadmin_headers)
    assert labadmin_list["total"] == 1
    assert labadmin_list["items"][0]["title"] == "违规告警：待跟进整改"
    assert "整改单" in labadmin_list["items"][0]["content"]
    assert _unread(client, labadmin_headers) == 1

    order = client.get(
        "/api/v1/rectifications", headers=student_headers
    ).json()["items"][0]
    started = client.post(
        f"/api/v1/rectifications/{order['id']}/start",
        headers=student_headers,
        json={},
    )
    assert started.status_code == 200, started.text
    admin_list = _list(client, admin_headers)
    assert "整改已开始处理" in {item["title"] for item in admin_list["items"]}
    assert _unread(client, admin_headers) >= 1
    assert _unread(client, labadmin_headers) >= 1
    # 学生自己操作不通知自己
    assert _unread(client, student_headers) == 2

    submitted = client.post(
        f"/api/v1/rectifications/{order['id']}/submit",
        headers=student_headers,
        json={"measures": "已佩戴护目镜并复查"},
    )
    assert submitted.status_code == 200, submitted.text
    admin_titles = [
        item["title"] for item in _list(client, admin_headers)["items"]
    ]
    assert "整改待复核" in admin_titles
    reviewed = client.post(
        f"/api/v1/rectifications/{order['id']}/review",
        headers=admin_headers,
        json={"approved": True, "comment": "整改到位"},
    )
    assert reviewed.status_code == 200, reviewed.text
    student_list = _list(client, student_headers)
    assert student_list["total"] == 3
    passed = next(
        item for item in student_list["items"] if item["title"] == "整改复核通过"
    )
    assert "整改到位" in passed["content"]
    assert _unread(client, student_headers) == 3

    # 仅本人可操作；重复标记已读幂等
    target_id = violation_notice["id"]
    assert (
        client.post(
            f"/api/v1/notifications/{target_id}/read",
            headers=admin_headers,
        ).status_code
        == 404
    )
    first_read = client.post(
        f"/api/v1/notifications/{target_id}/read", headers=student_headers
    )
    assert first_read.status_code == 200
    assert first_read.json()["read_at"] is not None
    read_at = first_read.json()["read_at"]
    again = client.post(
        f"/api/v1/notifications/{target_id}/read", headers=student_headers
    )
    assert again.status_code == 200
    assert again.json()["read_at"] == read_at
    assert _unread(client, student_headers) == 2

    unread_only = _list(client, student_headers, unread_only=True)
    assert unread_only["total"] == 2
    assert all(item["read_at"] is None for item in unread_only["items"])
    only_rectification = _list(client, student_headers, type="rectification")
    assert only_rectification["total"] == 2
    assert all(
        item["type"] == "rectification" for item in only_rectification["items"]
    )

    marked = client.post(
        "/api/v1/notifications/read-all", headers=student_headers
    )
    assert marked.status_code == 200
    assert marked.json() == {"updated": 2, "unread_count": 0}
    assert _unread(client, student_headers) == 0
    assert _list(client, student_headers, unread_only=True)["total"] == 0


def test_confirm_without_assignee_then_bind_notifies_once(
    client, seeded, admin_headers, student_headers
):
    camera = _create_camera(client, admin_headers)
    violation = _create_violation(client, camera["id"])
    assert _confirm(client, admin_headers, violation["id"]).status_code == 200
    assert _unread(client, student_headers) == 0

    student_id = _find_user_id(client, admin_headers, "student")
    assert _confirm(client, admin_headers, violation["id"], student_id).status_code == 200
    assert _unread(client, student_headers) == 2
    # 再次保存备注不重复通知
    assert _confirm(client, admin_headers, violation["id"], student_id).status_code == 200
    assert _unread(client, student_headers) == 2


def test_overdue_notifications_and_low_point_notice_in_center(
    client, seeded, admin_headers, student_headers
):
    camera = _create_camera(client, admin_headers)
    violation = _create_violation(client, camera["id"])
    student_id = _find_user_id(client, admin_headers, "student")
    assert _confirm(client, admin_headers, violation["id"], student_id).status_code == 200
    order = client.get(
        "/api/v1/rectifications", headers=student_headers
    ).json()["items"][0]
    past = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
    adjusted = client.put(
        f"/api/v1/rectifications/{order['id']}/assign",
        headers=admin_headers,
        json={"assignee_id": student_id, "deadline": past},
    )
    assert adjusted.status_code == 200, adjusted.text
    assert _unread(client, student_headers) == 3  # + 截止时间调整

    settled = client.post(
        "/api/v1/points/settle-overdue", headers=admin_headers
    )
    assert settled.status_code == 200, settled.text
    assert settled.json()["overdue_notifications"] >= 2
    student_titles = [
        item["title"] for item in _list(client, student_headers)["items"]
    ]
    assert "整改单已逾期" in student_titles
    admin_titles = [
        item["title"] for item in _list(client, admin_headers)["items"]
    ]
    assert "整改单逾期提醒" in admin_titles
    before_second = _unread(client, student_headers)
    again = client.post(
        "/api/v1/points/settle-overdue", headers=admin_headers
    ).json()
    assert again["overdue_notifications"] == 0
    assert _unread(client, student_headers) == before_second

    # 调大扣分制造低分预警，确认预警通知出现在消息中心并可按类型筛选
    rules = client.get("/api/v1/points/rules", headers=admin_headers).json()
    goggles_rule = next(
        rule for rule in rules if rule["violation_type"] == "no_goggles"
    )
    assert (
        client.put(
            f"/api/v1/points/rules/{goggles_rule['id']}",
            headers=admin_headers,
            json={"deduct_points": 50},
        ).status_code
        == 200
    )
    second = _create_violation(client, camera["id"])
    assert _confirm(client, admin_headers, second["id"], student_id).status_code == 200
    points_notices = _list(client, student_headers, type="points")
    assert points_notices["total"] == 1
    assert points_notices["items"][0]["title"] == "安全积分预警"
    assert "46" in points_notices["items"][0]["content"]
