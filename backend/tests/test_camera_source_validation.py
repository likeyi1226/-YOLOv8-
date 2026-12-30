def _create_lab(client, admin_headers, name):
    response = client.post(
        "/api/v1/labs",
        headers=admin_headers,
        json={
            "name": name,
            "location": "测试楼B区",
            "open_start": "08:00:00",
            "open_end": "22:00:00",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_camera_source_validation_and_rule_lab_sync(
    client, seeded, admin_headers, labadmin_headers
):
    lab2 = _create_lab(client, admin_headers, "B302 测试实验室")

    # RTSP 类型不能用本地文件路径
    bad_rtsp = client.post(
        "/api/v1/cameras",
        headers=admin_headers,
        json={
            "lab_id": 1,
            "name": "错误 RTSP 摄像头",
            "stream_url": "storage/sample.mp4",
            "source_type": "rtsp",
        },
    )
    assert bad_rtsp.status_code == 400
    assert "rtsp://" in bad_rtsp.json()["detail"]

    # 本地文件类型不能填写网络地址
    bad_file = client.post(
        "/api/v1/cameras",
        headers=admin_headers,
        json={
            "lab_id": 1,
            "name": "错误本地摄像头",
            "stream_url": "rtsp://127.0.0.1:554/live",
            "source_type": "file",
        },
    )
    assert bad_file.status_code == 400
    assert "本地" in bad_file.json()["detail"]

    empty_url = client.post(
        "/api/v1/cameras",
        headers=admin_headers,
        json={
            "lab_id": 1,
            "name": "空地址摄像头",
            "stream_url": "   ",
            "source_type": "file",
        },
    )
    assert empty_url.status_code == 400

    # 权限检查仍然先于源配置校验
    forbidden = client.post(
        "/api/v1/cameras",
        headers=labadmin_headers,
        json={
            "lab_id": lab2["id"],
            "name": "越权摄像头",
            "stream_url": "bad",
            "source_type": "file",
        },
    )
    assert forbidden.status_code == 403

    valid_rtsp = client.post(
        "/api/v1/cameras",
        headers=admin_headers,
        json={
            "lab_id": lab2["id"],
            "name": "RTSP 测试摄像头",
            "stream_url": "rtsp://127.0.0.1:554/stream1",
            "source_type": "rtsp",
        },
    )
    assert valid_rtsp.status_code == 201, valid_rtsp.text

    camera = client.post(
        "/api/v1/cameras",
        headers=admin_headers,
        json={
            "lab_id": 1,
            "name": "A301 入口摄像头",
            "stream_url": "storage/sample.mp4",
            "source_type": "file",
        },
    )
    assert camera.status_code == 201, camera.text
    camera_id = camera.json()["id"]

    rule = client.post(
        "/api/v1/detect-rules",
        headers=admin_headers,
        json={
            "lab_id": 1,
            "camera_id": camera_id,
            "name": "A301 测试规则",
            "required_ppe": ["goggles", "glove"],
        },
    )
    assert rule.status_code == 201, rule.text
    rule_id = rule.json()["id"]

    # 只改源类型时必须结合原有 stream_url 校验，并保持原配置不变
    bad_update = client.put(
        f"/api/v1/cameras/{camera_id}",
        headers=admin_headers,
        json={"source_type": "rtsp"},
    )
    assert bad_update.status_code == 400
    assert "rtsp://" in bad_update.json()["detail"]
    cameras = client.get(
        "/api/v1/cameras",
        headers=admin_headers,
        params={"lab_id": 1, "page_size": 50},
    ).json()["items"]
    current = next(item for item in cameras if item["id"] == camera_id)
    assert current["source_type"] == "file"
    assert current["stream_url"] == "storage/sample.mp4"

    bad_update_2 = client.put(
        f"/api/v1/cameras/{camera_id}",
        headers=admin_headers,
        json={
            "source_type": "file",
            "stream_url": "rtsp://127.0.0.1:554/live",
        },
    )
    assert bad_update_2.status_code == 400

    # 摄像头更换实验室时，检测规则同步归属到新实验室
    moved = client.put(
        f"/api/v1/cameras/{camera_id}",
        headers=admin_headers,
        json={"lab_id": lab2["id"]},
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["lab_id"] == lab2["id"]
    updated_rule = client.get(
        "/api/v1/detect-rules",
        headers=admin_headers,
        params={"camera_id": camera_id},
    ).json()["items"][0]
    assert updated_rule["id"] == rule_id
    assert updated_rule["lab_id"] == lab2["id"]
    assert updated_rule["lab_name"] == lab2["name"]
