INTERNAL_HEADERS = {"X-Internal-Token": "test-internal-token"}


def _login(client, username, password):
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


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


def _create_violation(client, camera_id, lab_id=1, type="no_goggles"):
    response = client.post(
        "/api/v1/internal/violations",
        headers=INTERNAL_HEADERS,
        json={
            "lab_id": lab_id,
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
    assert response.status_code == 200, response.text
    return response.json()


def _get_order(client, admin_headers, order_id):
    response = client.get(
        f"/api/v1/rectifications/{order_id}", headers=admin_headers
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_confirm_auto_creates_rectification_order(client, seeded, admin_headers):
    camera = _create_camera(client, admin_headers)
    violation = _create_violation(client, camera["id"])
    student_id = _find_user_id(client, admin_headers, "student")
    _confirm(client, admin_headers, violation["id"], student_id)

    orders = client.get("/api/v1/rectifications", headers=admin_headers)
    assert orders.status_code == 200
    body = orders.json()
    assert body["total"] == 1
    order = body["items"][0]
    assert order["status"] == "pending"
    assert order["order_no"].startswith("ZG")
    assert order["violation_type"] == "no_goggles"
    assert order["lab_name"] == "明安人工智能实验室"
    assert order["camera_name"] == "A301 入口摄像头"
    assert order["assignee_id"] == student_id
    assert order["assignee_name"] == "李培强"
    assert order["deadline"] is not None
    assert order["snapshot_url"] == "/media/snapshots/20261229/test.jpg"
    assert order["overdue"] is False

    detail = _get_order(client, admin_headers, order["id"])
    assert len(detail["logs"]) == 1
    log = detail["logs"][0]
    assert log["action"] == "create"
    assert log["from_status"] is None
    assert log["to_status"] == "pending"
    assert log["operator_name"] == "系统管理员"


def test_full_rectification_workflow(
    client,
    seeded,
    admin_headers,
    labadmin_headers,
    student_headers,
):
    camera = _create_camera(client, admin_headers)
    violation = _create_violation(client, camera["id"])
    student_id = _find_user_id(client, admin_headers, "student")
    _confirm(client, admin_headers, violation["id"], student_id)
    order = client.get("/api/v1/rectifications", headers=admin_headers).json()[
        "items"
    ][0]
    order_id = order["id"]

    # 学生只看得到自己的整改单
    student_list = client.get("/api/v1/rectifications", headers=student_headers)
    assert student_list.status_code == 200
    assert student_list.json()["total"] == 1
    assert student_list.json()["items"][0]["id"] == order_id

    # 状态不合法
    assert (
        client.post(
            f"/api/v1/rectifications/{order_id}/submit",
            headers=student_headers,
            json={"measures": "还没开始就提交"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"/api/v1/rectifications/{order_id}/review",
            headers=admin_headers,
            json={"approved": True},
        ).status_code
        == 400
    )
    # 学生不能复核/指派
    assert (
        client.post(
            f"/api/v1/rectifications/{order_id}/review",
            headers=student_headers,
            json={"approved": True},
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/v1/rectifications/{order_id}/assign",
            headers=student_headers,
            json={"assignee_id": student_id},
        ).status_code
        == 403
    )

    started = client.post(
        f"/api/v1/rectifications/{order_id}/start",
        headers=student_headers,
        json={"remark": "开始处理"},
    )
    assert started.status_code == 200
    assert started.json()["status"] == "processing"
    assert started.json()["started_at"] is not None

    submitted = client.post(
        f"/api/v1/rectifications/{order_id}/submit",
        headers=student_headers,
        json={"measures": "已佩戴护目镜，并重新学习实验室安全规范"},
    )
    assert submitted.status_code == 200
    body = submitted.json()
    assert body["status"] == "rectified"
    assert "护目镜" in body["measures"]
    assert body["rectified_at"] is not None

    reviewed = client.post(
        f"/api/v1/rectifications/{order_id}/review",
        headers=labadmin_headers,
        json={"approved": True, "comment": "整改到位"},
    )
    assert reviewed.status_code == 200
    final = reviewed.json()
    assert final["status"] == "reviewed"
    assert final["reviewer_name"] == "实验室管理员"
    assert final["review_comment"] == "整改到位"
    assert final["reviewed_at"] is not None
    assert [log["action"] for log in final["logs"]] == [
        "create",
        "start",
        "rectify",
        "review_pass",
    ]
    assert final["logs"][1]["operator_name"] == "李培强"
    assert final["logs"][2]["operator_name"] == "李培强"
    assert final["logs"][3]["operator_name"] == "实验室管理员"

    # 已复核通过后不能再修改/再复评
    assert (
        client.put(
            f"/api/v1/rectifications/{order_id}/assign",
            headers=admin_headers,
            json={"assignee_id": student_id},
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"/api/v1/rectifications/{order_id}/start",
            headers=admin_headers,
            json={},
        ).status_code
        == 400
    )
    assert (
        client.get(
            "/api/v1/rectifications",
            headers=admin_headers,
            params={"status": "reviewed"},
        ).json()["total"]
        == 1
    )


def test_review_reject_allows_rework(client, seeded, admin_headers):
    camera = _create_camera(client, admin_headers)
    violation = _create_violation(client, camera["id"])
    student_id = _find_user_id(client, admin_headers, "student")
    _confirm(client, admin_headers, violation["id"], student_id)
    order = client.get("/api/v1/rectifications", headers=admin_headers).json()[
        "items"
    ][0]
    order_id = order["id"]

    client.post(
        f"/api/v1/rectifications/{order_id}/start",
        headers=admin_headers,
        json={},
    )
    client.post(
        f"/api/v1/rectifications/{order_id}/submit",
        headers=admin_headers,
        json={"measures": "第一次整改措施"},
    )
    rejected = client.post(
        f"/api/v1/rectifications/{order_id}/review",
        headers=admin_headers,
        json={"approved": False, "comment": "照片不清晰，请重新提交"},
    )
    assert rejected.status_code == 200
    body = rejected.json()
    assert body["status"] == "processing"
    assert body["rectified_at"] is None
    assert body["review_comment"] == "照片不清晰，请重新提交"
    assert body["logs"][-1]["action"] == "review_reject"

    resubmitted = client.post(
        f"/api/v1/rectifications/{order_id}/submit",
        headers=admin_headers,
        json={"measures": "已重新拍摄并上传清晰整改照片"},
    )
    assert resubmitted.status_code == 200
    assert resubmitted.json()["status"] == "rectified"
    approved = client.post(
        f"/api/v1/rectifications/{order_id}/review",
        headers=admin_headers,
        json={"approved": True, "comment": "通过"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "reviewed"


def test_assign_unassigned_order_and_invalid_assignee(
    client, seeded, admin_headers
):
    camera = _create_camera(client, admin_headers)
    violation = _create_violation(client, camera["id"])
    _confirm(client, admin_headers, violation["id"], None)
    order = client.get("/api/v1/rectifications", headers=admin_headers).json()[
        "items"
    ][0]
    assert order["assignee_id"] is None
    order_id = order["id"]
    student_id = _find_user_id(client, admin_headers, "student")
    admin_id = _find_user_id(client, admin_headers, "admin")

    invalid = client.put(
        f"/api/v1/rectifications/{order_id}/assign",
        headers=admin_headers,
        json={"assignee_id": admin_id},
    )
    assert invalid.status_code == 400

    assigned = client.put(
        f"/api/v1/rectifications/{order_id}/assign",
        headers=admin_headers,
        json={
            "assignee_id": student_id,
            "deadline": "2027-01-05T18:00:00",
        },
    )
    assert assigned.status_code == 200
    body = assigned.json()
    assert body["assignee_name"] == "李培强"
    assert body["deadline"].startswith("2027-01-05T18:00:00")
    assert body["logs"][-1]["action"] == "assign"

    deadline_only = client.put(
        f"/api/v1/rectifications/{order_id}/assign",
        headers=admin_headers,
        json={"deadline": "2027-01-06T18:00:00"},
    )
    assert deadline_only.status_code == 200
    assert deadline_only.json()["logs"][-1]["action"] == "update_deadline"


def test_student_and_other_lab_isolation(
    client, seeded, admin_headers, labadmin_headers, student_headers
):
    # 新建第二个学生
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
    violation = _create_violation(client, camera["id"])
    student_id = _find_user_id(client, admin_headers, "student")
    _confirm(client, admin_headers, violation["id"], student_id)
    order = client.get("/api/v1/rectifications", headers=admin_headers).json()[
        "items"
    ][0]
    order_id = order["id"]

    # 未指派给自己的学生看不到、也不能操作
    assert (
        client.get("/api/v1/rectifications", headers=student2_headers).json()[
            "total"
        ]
        == 0
    )
    assert (
        client.get(
            f"/api/v1/rectifications/{order_id}", headers=student2_headers
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/rectifications/{order_id}/start",
            headers=student2_headers,
            json={},
        ).status_code
        == 403
    )

    # 另一个实验室的整改单，lab_admin 不可见/不可复核
    second_lab = client.post(
        "/api/v1/labs",
        headers=admin_headers,
        json={"name": "不受管理的实验室", "location": "C区"},
    ).json()
    other_camera = _create_camera(
        client, admin_headers, second_lab["id"], "C区摄像头"
    )
    other_violation = _create_violation(
        client, other_camera["id"], lab_id=second_lab["id"]
    )
    _confirm(client, admin_headers, other_violation["id"], None)
    orders = client.get(
        "/api/v1/rectifications", headers=labadmin_headers
    ).json()
    assert all(
        item["lab_id"] == 1 for item in orders["items"]
    )
    other_order = client.get("/api/v1/rectifications", headers=admin_headers).json()
    other_order_id = next(
        item["id"]
        for item in other_order["items"]
        if item["violation_id"] == other_violation["id"]
    )
    assert (
        client.get(
            f"/api/v1/rectifications/{other_order_id}",
            headers=labadmin_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/rectifications/{other_order_id}/review",
            headers=labadmin_headers,
            json={"approved": True},
        ).status_code
        == 403
    )
