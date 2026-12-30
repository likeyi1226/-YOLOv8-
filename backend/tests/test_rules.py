def _create_lab(client, admin_headers, name):
    response = client.post(
        "/api/v1/labs",
        headers=admin_headers,
        json={
            "name": name,
            "location": "实验楼B区",
            "open_start": "08:00:00",
            "open_end": "22:00:00",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_camera(client, headers, lab_id, name="测试摄像头"):
    response = client.post(
        "/api/v1/cameras",
        headers=headers,
        json={
            "lab_id": lab_id,
            "name": name,
            "stream_url": "storage/sample.mp4",
            "source_type": "file",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_rule_crud_and_permissions(
    client, seeded, admin_headers, labadmin_headers, student_headers
):
    seeded_lab = client.get("/api/v1/labs", headers=admin_headers).json()["items"][0]
    other_lab = _create_lab(client, admin_headers, "另一个实验室")
    own_camera = _create_camera(client, labadmin_headers, seeded_lab["id"])
    other_camera = _create_camera(
        client, admin_headers, other_lab["id"], "另一个摄像头"
    )

    payload = {
        "lab_id": seeded_lab["id"],
        "camera_id": own_camera["id"],
        "name": "A301 默认规则",
        "required_ppe": ["goggles", "goggles", "glove"],
        "conf_threshold": 0.55,
        "confirm_frames": 5,
        "cooldown_sec": 30,
        "danger_zone_json": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
        "intrusion_enabled": True,
    }
    created = client.post(
        "/api/v1/detect-rules", headers=labadmin_headers, json=payload
    )
    assert created.status_code == 201
    rule = created.json()
    assert rule["required_ppe"] == ["goggles", "glove"]
    assert rule["lab_name"] == "明安人工智能实验室"
    assert rule["camera_name"] == "测试摄像头"
    rule_id = rule["id"]

    duplicate = client.post(
        "/api/v1/detect-rules", headers=labadmin_headers, json=payload
    )
    assert duplicate.status_code == 409

    forbidden = client.post(
        "/api/v1/detect-rules",
        headers=labadmin_headers,
        json={
            "lab_id": other_lab["id"],
            "camera_id": other_camera["id"],
            "name": "越权规则",
        },
    )
    assert forbidden.status_code == 403

    mismatch = client.post(
        "/api/v1/detect-rules",
        headers=admin_headers,
        json={
            "lab_id": seeded_lab["id"],
            "camera_id": other_camera["id"],
            "name": "跨实验室规则",
        },
    )
    assert mismatch.status_code == 400

    thin_zone = client.post(
        "/api/v1/detect-rules",
        headers=admin_headers,
        json={
            "lab_id": other_lab["id"],
            "camera_id": other_camera["id"],
            "name": "非法区域",
            "danger_zone_json": [[0.1, 0.1], [0.2, 0.2]],
        },
    )
    assert thin_zone.status_code == 422

    assert (
        client.get("/api/v1/detect-rules", headers=student_headers).status_code
        == 403
    )
    labadmin_list = client.get(
        "/api/v1/detect-rules", headers=labadmin_headers
    ).json()
    assert labadmin_list["total"] == 1

    admin_rule = client.post(
        "/api/v1/detect-rules",
        headers=admin_headers,
        json={
            "lab_id": other_lab["id"],
            "camera_id": other_camera["id"],
            "name": "B区规则",
            "required_ppe": ["mask"],
        },
    )
    assert admin_rule.status_code == 201
    assert (
        client.get("/api/v1/detect-rules", headers=admin_headers).json()["total"]
        == 2
    )

    updated = client.put(
        f"/api/v1/detect-rules/{rule_id}",
        headers=labadmin_headers,
        json={"conf_threshold": 0.65, "intrusion_enabled": False},
    )
    assert updated.status_code == 200
    assert updated.json()["conf_threshold"] == 0.65
    assert updated.json()["intrusion_enabled"] is False

    forbidden_update = client.put(
        f"/api/v1/detect-rules/{admin_rule.json()['id']}",
        headers=labadmin_headers,
        json={"name": "不能改"},
    )
    assert forbidden_update.status_code == 403

    deleted = client.delete(
        f"/api/v1/detect-rules/{rule_id}", headers=labadmin_headers
    )
    assert deleted.status_code == 200
    assert (
        client.get("/api/v1/detect-rules", headers=labadmin_headers).json()["total"]
        == 0
    )
