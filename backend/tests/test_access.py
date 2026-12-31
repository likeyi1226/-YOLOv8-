from datetime import datetime, timedelta

INTERNAL_HEADERS = {"X-Internal-Token": "test-internal-token"}


def _login(client, username, password):
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_lab(client, admin_headers, name, open_start="00:00:00", open_end="23:59:59", location="测试楼"):
    response = client.post(
        "/api/v1/labs",
        headers=admin_headers,
        json={
            "name": name,
            "location": location,
            "open_start": open_start,
            "open_end": open_end,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _apply(client, student_headers, lab_id=1, start_delta_min=-5, end_delta_h=2, purpose="完成毕业设计实验"):
    now = datetime.now()
    response = client.post(
        "/api/v1/access-registrations",
        headers=student_headers,
        json={
            "lab_id": lab_id,
            "purpose": purpose,
            "start_time": (now + timedelta(minutes=start_delta_min)).isoformat(timespec="seconds"),
            "end_time": (now + timedelta(hours=end_delta_h)).isoformat(timespec="seconds"),
        },
    )
    return response


def _approve(client, admin_headers, record_id):
    response = client.post(
        f"/api/v1/access-registrations/{record_id}/review",
        headers=admin_headers,
        json={"approved": True},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_access_application_review_checkin_checkout(
    client, seeded, admin_headers, labadmin_headers, student_headers
):
    created = _apply(client, student_headers)
    assert created.status_code == 201, created.text
    record = created.json()
    assert record["status"] == "pending"
    assert record["user_name"] == "李培强"
    assert record["lab_name"] == "明安人工智能实验室"
    record_id = record["id"]

    own = client.get("/api/v1/access-registrations", headers=student_headers)
    assert own.status_code == 200
    assert own.json()["total"] == 1
    assert own.json()["items"][0]["id"] == record_id
    assert (
        client.get(
            "/api/v1/access-registrations", headers=labadmin_headers
        ).json()["total"]
        == 1
    )
    assert (
        client.post(
            f"/api/v1/access-registrations/{record_id}/review",
            headers=student_headers,
            json={"approved": True},
        ).status_code
        == 403
    )
    approved = _approve(client, admin_headers, record_id)
    assert approved["status"] == "approved"
    assert approved["approver_name"] == "系统管理员"
    assert approved["approved_at"] is not None

    again = client.post(
        f"/api/v1/access-registrations/{record_id}/review",
        headers=admin_headers,
        json={"approved": False},
    )
    assert again.status_code == 400

    checked_in = client.post(
        f"/api/v1/access-registrations/{record_id}/checkin",
        headers=student_headers,
    )
    assert checked_in.status_code == 200, checked_in.text
    assert checked_in.json()["status"] == "checked_in"
    assert checked_in.json()["checkin_time"] is not None
    assert (
        client.post(
            f"/api/v1/access-registrations/{record_id}/checkin",
            headers=student_headers,
        ).status_code
        == 400
    )
    checked_out = client.post(
        f"/api/v1/access-registrations/{record_id}/checkout",
        headers=student_headers,
    )
    assert checked_out.status_code == 200
    assert checked_out.json()["status"] == "checked_out"
    assert checked_out.json()["checkout_time"] is not None
    assert (
        client.post(
            f"/api/v1/access-registrations/{record_id}/checkout",
            headers=student_headers,
        ).status_code
        == 400
    )
    filtered = client.get(
        "/api/v1/access-registrations",
        headers=admin_headers,
        params={"status": "checked_out"},
    ).json()
    assert filtered["total"] == 1


def test_access_reject_cancel_and_time_validation(
    client, seeded, admin_headers, student_headers
):
    # 未来时段：通过后当前不能签到
    future = _apply(client, student_headers, start_delta_min=60, end_delta_h=2)
    assert future.status_code == 201
    future_id = future.json()["id"]
    _approve(client, admin_headers, future_id)
    not_yet = client.post(
        f"/api/v1/access-registrations/{future_id}/checkin",
        headers=student_headers,
    )
    assert not_yet.status_code == 400
    cancelled = client.post(
        f"/api/v1/access-registrations/{future_id}/cancel",
        headers=student_headers,
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert (
        client.post(
            f"/api/v1/access-registrations/{future_id}/checkin",
            headers=student_headers,
        ).status_code
        == 400
    )

    pending = _apply(client, student_headers, purpose="待审批申请")
    pending_id = pending.json()["id"]
    canceled_pending = client.post(
        f"/api/v1/access-registrations/{pending_id}/cancel",
        headers=student_headers,
    )
    assert canceled_pending.status_code == 200
    assert canceled_pending.json()["status"] == "cancelled"

    rejected_application = _apply(client, student_headers, purpose="将被驳回")
    rejected_id = rejected_application.json()["id"]
    rejected = client.post(
        f"/api/v1/access-registrations/{rejected_id}/review",
        headers=admin_headers,
        json={"approved": False},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert (
        client.post(
            f"/api/v1/access-registrations/{rejected_id}/cancel",
            headers=student_headers,
        ).status_code
        == 400
    )

    bad_range = client.post(
        "/api/v1/access-registrations",
        headers=student_headers,
        json={
            "lab_id": 1,
            "purpose": "时间非法",
            "start_time": (datetime.now() + timedelta(hours=2)).isoformat(timespec="seconds"),
            "end_time": (datetime.now() + timedelta(hours=1)).isoformat(timespec="seconds"),
        },
    )
    assert bad_range.status_code == 422


def test_access_role_isolation_and_lab_scope(
    client, seeded, admin_headers, labadmin_headers, student_headers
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
    assert created.status_code == 201
    student2_headers = _login(client, "student2", "secret123")
    own = _apply(client, student_headers, purpose="李培强的申请")
    own_id = own.json()["id"]
    assert (
        client.post(
            f"/api/v1/access-registrations/{own_id}/cancel",
            headers=student2_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/access-registrations/{own_id}/checkin",
            headers=student2_headers,
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/access-registrations", headers=student2_headers
        ).json()["total"]
        == 0
    )

    second_lab = _create_lab(
        client, admin_headers, "不受管理的实验室", location="C区"
    )
    other = _apply(
        client, student_headers, lab_id=second_lab["id"], purpose="第二实验室"
    )
    assert other.status_code == 201
    other_id = other.json()["id"]
    labadmin_list = client.get(
        "/api/v1/access-registrations", headers=labadmin_headers
    ).json()
    assert all(item["lab_id"] == 1 for item in labadmin_list["items"])
    assert (
        client.post(
            f"/api/v1/access-registrations/{other_id}/review",
            headers=labadmin_headers,
            json={"approved": True},
        ).status_code
        == 403
    )
    admin_approve = client.post(
        f"/api/v1/access-registrations/{other_id}/review",
        headers=admin_headers,
        json={"approved": True},
    )
    assert admin_approve.status_code == 200


def test_internal_access_status(
    client, seeded, admin_headers, student_headers
):
    lab = _create_lab(client, admin_headers, "全天开放测试实验室")
    status_url = f"/api/v1/internal/labs/{lab['id']}/access-status"
    no_token = client.get(status_url)
    assert no_token.status_code == 401
    initial = client.get(status_url, headers=INTERNAL_HEADERS)
    assert initial.status_code == 200
    body = initial.json()
    assert body["allowed"] is False
    assert body["lab_open"] is True
    assert body["valid_registration_count"] == 0
    assert body["checked_in_count"] == 0
    assert "没有有效" in body["reason"]

    created = _apply(client, student_headers, lab_id=lab["id"])
    record_id = created.json()["id"]
    _approve(client, admin_headers, record_id)
    approved_status = client.get(status_url, headers=INTERNAL_HEADERS).json()
    assert approved_status["allowed"] is True
    assert approved_status["valid_registration_count"] == 1
    assert approved_status["checked_in_count"] == 0

    client.post(
        f"/api/v1/access-registrations/{record_id}/checkin",
        headers=student_headers,
    )
    checked_status = client.get(status_url, headers=INTERNAL_HEADERS).json()
    assert checked_status["allowed"] is True
    assert checked_status["checked_in_count"] == 1

    client.post(
        f"/api/v1/access-registrations/{record_id}/checkout",
        headers=student_headers,
    )
    checked_out_status = client.get(status_url, headers=INTERNAL_HEADERS).json()
    assert checked_out_status["allowed"] is False
    assert checked_out_status["valid_registration_count"] == 0


def test_disabled_lab_blocks_approval_checkin_and_access_status(
    client, seeded, admin_headers, student_headers
):
    # 先通过再停用：停用后不能签到，内部准入状态也必须为不允许
    lab = _create_lab(client, admin_headers, "待停用测试实验室")
    status_url = f"/api/v1/internal/labs/{lab['id']}/access-status"
    created = _apply(
        client, student_headers, lab_id=lab["id"], purpose="停用前已通过"
    )
    assert created.status_code == 201
    record_id = created.json()["id"]
    _approve(client, admin_headers, record_id)
    assert (
        client.delete(f"/api/v1/labs/{lab['id']}", headers=admin_headers).status_code
        == 200
    )
    checkin = client.post(
        f"/api/v1/access-registrations/{record_id}/checkin",
        headers=student_headers,
    )
    assert checkin.status_code == 400
    assert "未启用" in checkin.json()["detail"]
    status = client.get(status_url, headers=INTERNAL_HEADERS).json()
    assert status["allowed"] is False
    assert status["lab_open"] is False
    assert "未启用" in status["reason"]

    # 停用后的待审批申请不能通过，但驳回仍然允许
    lab2 = _create_lab(client, admin_headers, "待停用测试实验室2")
    pending = _apply(
        client, student_headers, lab_id=lab2["id"], purpose="停用后审批"
    )
    assert pending.status_code == 201
    pending_id = pending.json()["id"]
    assert (
        client.delete(
            f"/api/v1/labs/{lab2['id']}", headers=admin_headers
        ).status_code
        == 200
    )
    approve = client.post(
        f"/api/v1/access-registrations/{pending_id}/review",
        headers=admin_headers,
        json={"approved": True},
    )
    assert approve.status_code == 400
    assert "未启用" in approve.json()["detail"]
    reject = client.post(
        f"/api/v1/access-registrations/{pending_id}/review",
        headers=admin_headers,
        json={"approved": False},
    )
    assert reject.status_code == 200
    assert reject.json()["status"] == "rejected"
