INTERNAL_HEADERS = {"X-Internal-Token": "test-internal-token"}


def _create_camera(client, admin_headers, lab_id=1, name="A301 入口摄像头"):
    response = client.post(
        "/api/v1/cameras",
        headers=admin_headers,
        json={
            "lab_id": lab_id,
            "name": name,
            "stream_url": "storage/sample.mp4",
            "source_type": "file",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_violation(
    client,
    *,
    lab_id=1,
    camera_id=None,
    type="no_goggles",
    source="ppe",
    snapshot_path="snapshots/20261229/test.jpg",
    occurred_at=None,
    headers=None,
):
    payload = {
        "lab_id": lab_id,
        "camera_id": camera_id,
        "type": type,
        "confidence": 0.88,
        "source": source,
        "snapshot_path": snapshot_path,
    }
    if occurred_at:
        payload["occurred_at"] = occurred_at
    return client.post(
        "/api/v1/internal/violations",
        headers=INTERNAL_HEADERS if headers is None else headers,
        json=payload,
    )


def _find_user_id(client, admin_headers, username):
    users = client.get(
        "/api/v1/users",
        headers=admin_headers,
        params={"keyword": username, "page_size": 50},
    ).json()["items"]
    return next(user["id"] for user in users if user["username"] == username)


def test_internal_create_requires_valid_token(client, seeded, admin_headers):
    camera = _create_camera(client, admin_headers)
    no_token = _create_violation(client, camera_id=camera["id"], headers={})
    assert no_token.status_code == 401
    wrong_token = _create_violation(
        client,
        camera_id=camera["id"],
        headers={"X-Internal-Token": "wrong"},
    )
    assert wrong_token.status_code == 401
    created = _create_violation(client, camera_id=camera["id"])
    assert created.status_code == 201, created.text


def test_internal_create_validation(client, seeded, admin_headers):
    camera = _create_camera(client, admin_headers)
    response = _create_violation(client, camera_id=camera["id"])
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending"
    assert body["lab_name"] == "明安人工智能实验室"
    assert body["camera_name"] == "A301 入口摄像头"
    assert body["snapshot_url"] == "/media/snapshots/20261229/test.jpg"
    assert body["type"] == "no_goggles"
    assert body["user_name"] is None

    missing_lab = _create_violation(client, lab_id=9999, camera_id=None)
    assert missing_lab.status_code == 404

    second_lab = client.post(
        "/api/v1/labs",
        headers=admin_headers,
        json={"name": "第二个实验室", "location": "B区"},
    ).json()
    second_camera = _create_camera(
        client, admin_headers, second_lab["id"], "B区摄像头"
    )
    mismatch = _create_violation(
        client, lab_id=1, camera_id=second_camera["id"]
    )
    assert mismatch.status_code == 400

    bad_type = _create_violation(
        client, camera_id=camera["id"], type="not-a-real-type"
    )
    assert bad_type.status_code == 400

    bad_path = _create_violation(
        client, camera_id=camera["id"], snapshot_path="../outside.jpg"
    )
    assert bad_path.status_code == 422


def test_list_detail_filters_and_role_guard(
    client, seeded, admin_headers, student_headers
):
    camera = _create_camera(client, admin_headers)
    first = _create_violation(
        client,
        camera_id=camera["id"],
        type="no_goggles",
        occurred_at="2026-12-29T10:00:00",
    ).json()
    second = _create_violation(
        client,
        camera_id=camera["id"],
        type="intrusion",
        source="intrusion",
        occurred_at="2026-12-29T11:00:00",
    ).json()

    listed = client.get("/api/v1/violations", headers=admin_headers)
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] == 2
    assert [item["id"] for item in body["items"]] == [second["id"], first["id"]]

    filtered_type = client.get(
        "/api/v1/violations",
        headers=admin_headers,
        params={"type": "no_goggles"},
    ).json()
    assert filtered_type["total"] == 1
    assert filtered_type["items"][0]["id"] == first["id"]

    filtered_source = client.get(
        "/api/v1/violations",
        headers=admin_headers,
        params={"source": "intrusion"},
    ).json()
    assert filtered_source["total"] == 1
    assert filtered_source["items"][0]["id"] == second["id"]

    filtered_time = client.get(
        "/api/v1/violations",
        headers=admin_headers,
        params={"start_time": "2026-12-29T10:30:00"},
    ).json()
    assert filtered_time["total"] == 1
    assert filtered_time["items"][0]["id"] == second["id"]

    assert (
        client.get(
            "/api/v1/violations",
            headers=admin_headers,
            params={"status": "confirmed"},
        ).json()["total"]
        == 0
    )

    detail = client.get(
        f"/api/v1/violations/{first['id']}", headers=admin_headers
    )
    assert detail.status_code == 200
    assert detail.json()["type"] == "no_goggles"

    assert (
        client.get("/api/v1/violations", headers=student_headers).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/violations/{first['id']}", headers=student_headers
        ).status_code
        == 403
    )


def test_confirm_assign_and_ignore(client, seeded, admin_headers):
    camera = _create_camera(client, admin_headers)
    first = _create_violation(client, camera_id=camera["id"]).json()
    second = _create_violation(
        client, camera_id=camera["id"], type="no_glove"
    ).json()
    student_id = _find_user_id(client, admin_headers, "student")
    admin_id = _find_user_id(client, admin_headers, "admin")

    confirmed = client.put(
        f"/api/v1/violations/{first['id']}/confirm",
        headers=admin_headers,
        json={"user_id": student_id, "remark": "现场核实未戴护目镜"},
    )
    assert confirmed.status_code == 200
    confirmed_body = confirmed.json()
    assert confirmed_body["status"] == "confirmed"
    assert confirmed_body["user_id"] == student_id
    assert confirmed_body["user_name"] == "李培强"
    assert confirmed_body["confirmer_name"] == "系统管理员"
    assert confirmed_body["remark"] == "现场核实未戴护目镜"

    invalid_user = client.put(
        f"/api/v1/violations/{second['id']}/confirm",
        headers=admin_headers,
        json={"user_id": admin_id},
    )
    assert invalid_user.status_code == 400

    ignored = client.put(
        f"/api/v1/violations/{second['id']}/ignore",
        headers=admin_headers,
        json={"remark": "误报"},
    )
    assert ignored.status_code == 200
    assert ignored.json()["status"] == "ignored"

    ignore_confirmed = client.put(
        f"/api/v1/violations/{first['id']}/ignore",
        headers=admin_headers,
        json={},
    )
    assert ignore_confirmed.status_code == 400
    confirm_ignored = client.put(
        f"/api/v1/violations/{second['id']}/confirm",
        headers=admin_headers,
        json={"user_id": student_id},
    )
    assert confirm_ignored.status_code == 400

    listed = client.get(
        "/api/v1/violations",
        headers=admin_headers,
        params={"status": "confirmed"},
    ).json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == first["id"]


def test_lab_admin_only_sees_managed_lab_violations(
    client, seeded, admin_headers, labadmin_headers
):
    own_camera = _create_camera(client, admin_headers)
    own = _create_violation(client, camera_id=own_camera["id"]).json()

    second_lab = client.post(
        "/api/v1/labs",
        headers=admin_headers,
        json={"name": "不受管理的实验室", "location": "C区"},
    ).json()
    other_camera = _create_camera(
        client, admin_headers, second_lab["id"], "C区摄像头"
    )
    other = _create_violation(
        client, lab_id=second_lab["id"], camera_id=other_camera["id"]
    ).json()

    listed = client.get("/api/v1/violations", headers=labadmin_headers)
    assert listed.status_code == 200
    ids = [item["id"] for item in listed.json()["items"]]
    assert own["id"] in ids
    assert other["id"] not in ids

    forbidden_detail = client.get(
        f"/api/v1/violations/{other['id']}", headers=labadmin_headers
    )
    assert forbidden_detail.status_code == 403
    forbidden_confirm = client.put(
        f"/api/v1/violations/{other['id']}/confirm",
        headers=labadmin_headers,
        json={},
    )
    assert forbidden_confirm.status_code == 403
