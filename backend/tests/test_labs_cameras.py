def _create_lab(client, admin_headers, name, manager_id=None):
    payload = {
        "name": name,
        "location": "实验楼B区",
        "open_start": "08:00:00",
        "open_end": "22:00:00",
    }
    if manager_id is not None:
        payload["manager_id"] = manager_id
    response = client.post("/api/v1/labs", headers=admin_headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _find_user_id(client, admin_headers, username):
    users = client.get(
        "/api/v1/users", headers=admin_headers, params={"keyword": username}
    ).json()["items"]
    return next(user["id"] for user in users if user["username"] == username)


def test_lab_crud_and_permissions(
    client, seeded, admin_headers, labadmin_headers, student_headers
):
    labs = client.get("/api/v1/labs", headers=student_headers)
    assert labs.status_code == 200
    assert labs.json()["total"] == 1
    assert labs.json()["items"][0]["manager_name"] == "实验室管理员"

    forbidden = client.post(
        "/api/v1/labs", headers=labadmin_headers, json={"name": "不允许创建"}
    )
    assert forbidden.status_code == 403

    labadmin_id = _find_user_id(client, admin_headers, "labadmin")
    owned_lab = _create_lab(
        client, admin_headers, "实验室管理员负责的实验室", labadmin_id
    )
    other_lab = _create_lab(client, admin_headers, "无人负责的实验室")

    updated = client.put(
        f"/api/v1/labs/{owned_lab['id']}",
        headers=labadmin_headers,
        json={"location": "实验楼C301"},
    )
    assert updated.status_code == 200
    assert updated.json()["location"] == "实验楼C301"
    assert updated.json()["manager_name"] == "实验室管理员"

    forbidden_update = client.put(
        f"/api/v1/labs/{other_lab['id']}",
        headers=labadmin_headers,
        json={"location": "不能改"},
    )
    assert forbidden_update.status_code == 403

    forbidden_manager = client.put(
        f"/api/v1/labs/{owned_lab['id']}",
        headers=labadmin_headers,
        json={"manager_id": labadmin_id},
    )
    assert forbidden_manager.status_code == 403

    bad_time = client.put(
        f"/api/v1/labs/{other_lab['id']}",
        headers=admin_headers,
        json={"open_start": "23:00:00"},
    )
    assert bad_time.status_code == 400

    student_cannot_edit = client.put(
        f"/api/v1/labs/{owned_lab['id']}",
        headers=student_headers,
        json={"location": "学生不能改"},
    )
    assert student_cannot_edit.status_code == 403

    disabled = client.delete(
        f"/api/v1/labs/{other_lab['id']}", headers=admin_headers
    )
    assert disabled.status_code == 200
    student_labs = client.get("/api/v1/labs", headers=student_headers).json()
    assert all(lab["id"] != other_lab["id"] for lab in student_labs["items"])
    admin_labs = client.get(
        "/api/v1/labs", headers=admin_headers, params={"status": "disabled"}
    ).json()
    assert any(lab["id"] == other_lab["id"] for lab in admin_labs["items"])


def test_camera_crud_and_permissions(
    client, seeded, admin_headers, labadmin_headers, student_headers
):
    seeded_lab = client.get("/api/v1/labs", headers=admin_headers).json()["items"][0]
    other_lab = _create_lab(client, admin_headers, "另一个实验室")

    created = client.post(
        "/api/v1/cameras",
        headers=labadmin_headers,
        json={
            "lab_id": seeded_lab["id"],
            "name": "A301 入口摄像头",
            "stream_url": "storage/sample.mp4",
            "source_type": "file",
        },
    )
    assert created.status_code == 201
    camera = created.json()
    assert camera["lab_name"] == "明安人工智能实验室"
    camera_id = camera["id"]

    forbidden = client.post(
        "/api/v1/cameras",
        headers=labadmin_headers,
        json={"lab_id": other_lab["id"], "name": "越权摄像头"},
    )
    assert forbidden.status_code == 403

    other_camera = client.post(
        "/api/v1/cameras",
        headers=admin_headers,
        json={
            "lab_id": other_lab["id"],
            "name": "B区摄像头",
            "stream_url": "rtsp://127.0.0.1/demo",
            "source_type": "rtsp",
        },
    )
    assert other_camera.status_code == 201
    other_camera_id = other_camera.json()["id"]

    assert (
        client.get("/api/v1/cameras", headers=student_headers).status_code == 403
    )
    labadmin_list = client.get("/api/v1/cameras", headers=labadmin_headers).json()
    assert labadmin_list["total"] == 1
    assert labadmin_list["items"][0]["id"] == camera_id

    admin_list = client.get("/api/v1/cameras", headers=admin_headers).json()
    assert admin_list["total"] == 2

    update = client.put(
        f"/api/v1/cameras/{camera_id}",
        headers=labadmin_headers,
        json={"name": "A301 入口摄像头（已更新）"},
    )
    assert update.status_code == 200
    assert update.json()["name"] == "A301 入口摄像头（已更新）"

    forbidden_update = client.put(
        f"/api/v1/cameras/{other_camera_id}",
        headers=labadmin_headers,
        json={"name": "不能改"},
    )
    assert forbidden_update.status_code == 403

    deleted = client.delete(f"/api/v1/cameras/{camera_id}", headers=labadmin_headers)
    assert deleted.status_code == 200
    assert client.get("/api/v1/cameras", headers=labadmin_headers).json()["total"] == 0
