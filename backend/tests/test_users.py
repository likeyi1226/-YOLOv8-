def _new_user_payload(username="newstudent", student_no="20260001"):
    return {
        "username": username,
        "password": "secret123",
        "real_name": "王小明",
        "role": "student",
        "student_no": student_no,
        "phone": "13800000000",
    }


def test_user_role_guards(client, seeded, student_headers, labadmin_headers):
    assert (
        client.get("/api/v1/users", headers=student_headers).status_code == 403
    )
    assert (
        client.post(
            "/api/v1/users",
            headers=student_headers,
            json=_new_user_payload("forbidden1", "20260010"),
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/users",
            headers=labadmin_headers,
            json=_new_user_payload("forbidden2", "20260011"),
        ).status_code
        == 403
    )
    list_response = client.get("/api/v1/users", headers=labadmin_headers)
    assert list_response.status_code == 200
    assert list_response.json()["total"] == 3


def test_admin_user_crud(client, seeded, admin_headers):
    created = client.post(
        "/api/v1/users", headers=admin_headers, json=_new_user_payload()
    )
    assert created.status_code == 201
    body = created.json()
    assert body["username"] == "newstudent"
    assert body["points_balance"] == 100
    assert "password_hash" not in body
    user_id = body["id"]

    duplicate = client.post(
        "/api/v1/users", headers=admin_headers, json=_new_user_payload()
    )
    assert duplicate.status_code == 409

    searched = client.get(
        "/api/v1/users", headers=admin_headers, params={"keyword": "王小明"}
    )
    assert searched.status_code == 200
    assert searched.json()["total"] == 1
    assert searched.json()["items"][0]["id"] == user_id

    updated = client.put(
        f"/api/v1/users/{user_id}",
        headers=admin_headers,
        json={"real_name": "王小明改", "phone": "13900000000", "is_active": False},
    )
    assert updated.status_code == 200
    assert updated.json()["real_name"] == "王小明改"
    assert updated.json()["is_active"] is False

    disabled_login = client.post(
        "/api/v1/auth/login",
        json={"username": "newstudent", "password": "secret123"},
    )
    assert disabled_login.status_code == 403

    enabled = client.put(
        f"/api/v1/users/{user_id}",
        headers=admin_headers,
        json={"is_active": True},
    )
    assert enabled.status_code == 200
    assert enabled.json()["is_active"] is True

    disabled = client.delete(f"/api/v1/users/{user_id}", headers=admin_headers)
    assert disabled.status_code == 200
    listed = client.get(
        "/api/v1/users", headers=admin_headers, params={"keyword": "newstudent"}
    )
    assert listed.json()["items"][0]["is_active"] is False

    me = client.get("/api/v1/auth/me", headers=admin_headers).json()
    assert (
        client.put(
            f"/api/v1/users/{me['id']}",
            headers=admin_headers,
            json={"is_active": False},
        ).status_code
        == 400
    )
    assert (
        client.delete(f"/api/v1/users/{me['id']}", headers=admin_headers).status_code
        == 400
    )
