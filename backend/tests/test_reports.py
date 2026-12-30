import csv
from datetime import datetime, timedelta
from io import BytesIO, StringIO

from openpyxl import load_workbook

INTERNAL_HEADERS = {"X-Internal-Token": "test-internal-token"}


def _login(client, username, password):
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_lab(client, admin_headers, name):
    response = client.post(
        "/api/v1/labs",
        headers=admin_headers,
        json={
            "name": name,
            "location": "测试楼B302",
            "open_start": "08:00:00",
            "open_end": "22:00:00",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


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
    client, lab_id, camera_id, type="no_goggles", source="ppe", remark=None
):
    payload = {
        "lab_id": lab_id,
        "camera_id": camera_id,
        "type": type,
        "confidence": 0.88,
        "source": source,
        "snapshot_path": "snapshots/20261229/test.jpg",
    }
    if remark is not None:
        payload["remark"] = remark
    response = client.post(
        "/api/v1/internal/violations",
        headers=INTERNAL_HEADERS,
        json=payload,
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


def _confirm(client, admin_headers, violation_id, user_id, remark=None):
    payload = {"user_id": user_id}
    if remark is not None:
        payload["remark"] = remark
    return client.put(
        f"/api/v1/violations/{violation_id}/confirm",
        headers=admin_headers,
        json=payload,
    )


def _order_for_violation(client, headers, violation_id):
    items = client.get(
        "/api/v1/rectifications",
        headers=headers,
        params={"page_size": 100},
    ).json()["items"]
    return next(item for item in items if item["violation_id"] == violation_id)


def _complete_order(
    client,
    admin_headers,
    student_headers,
    order_id,
    measures="已更换护目镜并复查",
    comment="整改到位",
):
    started = client.post(
        f"/api/v1/rectifications/{order_id}/start",
        headers=student_headers,
        json={},
    )
    assert started.status_code == 200, started.text
    submitted = client.post(
        f"/api/v1/rectifications/{order_id}/submit",
        headers=student_headers,
        json={"measures": measures},
    )
    assert submitted.status_code == 200, submitted.text
    reviewed = client.post(
        f"/api/v1/rectifications/{order_id}/review",
        headers=admin_headers,
        json={"approved": True, "comment": comment},
    )
    assert reviewed.status_code == 200, reviewed.text


def _csv_rows(response):
    text = response.content.decode("utf-8-sig")
    return list(csv.reader(StringIO(text)))


def test_dashboard_overview_charts_and_filters(
    client, seeded, admin_headers, labadmin_headers, student_headers
):
    assert (
        client.get("/api/v1/reports/dashboard", headers=student_headers).status_code
        == 403
    )
    lab2 = _create_lab(client, admin_headers, "B302 化学实验室")
    cam1 = _create_camera(client, admin_headers, 1, "A301 入口摄像头")
    cam2 = _create_camera(
        client, admin_headers, lab2["id"], "B302 入口摄像头"
    )

    empty = client.get(
        "/api/v1/reports/dashboard", headers=admin_headers
    ).json()
    assert empty["overview"]["today_violations"] == 0
    assert empty["overview"]["week_violations"] == 0
    assert empty["overview"]["total_violations"] == 0
    assert empty["overview"]["pending_rectifications"] == 0
    assert empty["overview"]["total_rectifications"] == 0
    assert empty["overview"]["rectification_completion_rate"] == 0.0
    assert empty["overview"]["avg_handling_hours"] is None
    assert empty["overview"]["student_count"] == 1
    assert empty["overview"]["low_score_count"] == 0
    assert empty["overview"]["threshold"] == 60
    assert len(empty["trend"]) == 14
    assert empty["by_lab"] == []
    assert empty["by_type"] == []
    assert [item["status"] for item in empty["rectification_status"]] == [
        "pending",
        "processing",
        "rectified",
        "reviewed",
    ]
    assert all(item["count"] == 0 for item in empty["rectification_status"])
    assert empty["efficiency_by_lab"] == []

    v1 = _create_violation(client, 1, cam1["id"], "no_goggles")
    v2 = _create_violation(
        client, lab2["id"], cam2["id"], "intrusion", source="intrusion"
    )
    v3 = _create_violation(client, 1, cam1["id"], "no_glove")

    data = client.get(
        "/api/v1/reports/dashboard", headers=admin_headers
    ).json()
    overview = data["overview"]
    assert overview["today_violations"] == 3
    assert overview["week_violations"] == 3
    assert overview["total_violations"] == 3
    assert overview["pending_rectifications"] == 0
    assert overview["total_rectifications"] == 0
    assert overview["avg_handling_hours"] is None
    assert sum(item["violations"] for item in data["trend"]) == 3
    assert sum(item["rectifications"] for item in data["trend"]) == 0
    assert {item["type"]: item["count"] for item in data["by_type"]} == {
        "intrusion": 1,
        "no_glove": 1,
        "no_goggles": 1,
    }

    # 实验室管理员默认只能看自己负责的实验室，显式查看其他实验室返回 403
    assert (
        client.get(
            "/api/v1/reports/dashboard",
            headers=labadmin_headers,
            params={"lab_id": lab2["id"]},
        ).status_code
        == 403
    )
    labadmin_dash = client.get(
        "/api/v1/reports/dashboard", headers=labadmin_headers
    ).json()
    assert labadmin_dash["overview"]["total_violations"] == 2
    assert {item["lab_id"] for item in labadmin_dash["by_lab"]} == {1}

    student_id = _find_user_id(client, admin_headers, "student")
    assert _confirm(
        client, admin_headers, v1["id"], student_id, remark="已核对抓拍"
    ).status_code == 200
    order1 = _order_for_violation(client, admin_headers, v1["id"])
    _complete_order(client, admin_headers, student_headers, order1["id"])
    assert _confirm(
        client, admin_headers, v3["id"], student_id
    ).status_code == 200

    data = client.get(
        "/api/v1/reports/dashboard", headers=admin_headers
    ).json()
    overview = data["overview"]
    assert overview["pending_rectifications"] == 1
    assert overview["total_rectifications"] == 2
    assert overview["reviewed_rectifications"] == 1
    assert overview["rectification_completion_rate"] == 50.0
    assert overview["avg_handling_hours"] is not None
    assert 0 <= overview["avg_handling_hours"] < 1
    status_counts = {
        item["status"]: item["count"] for item in data["rectification_status"]
    }
    assert status_counts == {
        "pending": 1,
        "processing": 0,
        "rectified": 0,
        "reviewed": 1,
    }
    efficiency = data["efficiency_by_lab"]
    assert len(efficiency) == 1
    assert efficiency[0]["lab_id"] == 1
    assert efficiency[0]["reviewed_count"] == 1
    assert efficiency[0]["avg_hours"] >= 0
    by_lab = {item["lab_id"]: item for item in data["by_lab"]}
    assert by_lab[1]["violations"] == 2
    assert by_lab[1]["rectifications"] == 2
    assert by_lab[lab2["id"]]["violations"] == 1
    assert by_lab[lab2["id"]]["rectifications"] == 0

    # 实验室筛选：实验室 2 只有 1 条入侵违规，无整改单
    lab2_dash = client.get(
        "/api/v1/reports/dashboard",
        headers=admin_headers,
        params={"lab_id": lab2["id"]},
    ).json()
    assert lab2_dash["overview"]["today_violations"] == 1
    assert lab2_dash["overview"]["total_violations"] == 1
    assert lab2_dash["overview"]["total_rectifications"] == 0
    assert [item["lab_id"] for item in lab2_dash["by_lab"]] == [lab2["id"]]
    assert {item["type"] for item in lab2_dash["by_type"]} == {"intrusion"}
    assert sum(item["violations"] for item in lab2_dash["trend"]) == 1
    assert sum(item["count"] for item in lab2_dash["rectification_status"]) == 0
    assert lab2_dash["efficiency_by_lab"] == []

    lab1_dash = client.get(
        "/api/v1/reports/dashboard",
        headers=admin_headers,
        params={"lab_id": 1},
    ).json()
    assert lab1_dash["overview"]["total_violations"] == 2
    assert lab1_dash["overview"]["total_rectifications"] == 2
    assert lab1_dash["overview"]["rectification_completion_rate"] == 50.0

    # 日期筛选
    now = datetime.now()
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    day_end = day_start + timedelta(days=1) - timedelta(seconds=1)
    today_dash = client.get(
        "/api/v1/reports/dashboard",
        headers=admin_headers,
        params={
            "start_time": day_start.isoformat(),
            "end_time": day_end.isoformat(),
        },
    ).json()
    assert len(today_dash["trend"]) == 1
    assert today_dash["trend"][0]["date"] == now.date().isoformat()
    assert today_dash["trend"][0]["violations"] == 3
    assert today_dash["trend"][0]["rectifications"] == 2

    past_start = datetime(2020, 1, 1, 0, 0, 0)
    past_end = datetime(2020, 1, 2, 23, 59, 59)
    past_dash = client.get(
        "/api/v1/reports/dashboard",
        headers=admin_headers,
        params={
            "start_time": past_start.isoformat(),
            "end_time": past_end.isoformat(),
        },
    ).json()
    assert len(past_dash["trend"]) == 2
    assert all(
        point["violations"] == 0 and point["rectifications"] == 0
        for point in past_dash["trend"]
    )
    assert past_dash["by_lab"] == []
    assert past_dash["by_type"] == []
    assert sum(item["count"] for item in past_dash["rectification_status"]) == 0
    assert past_dash["efficiency_by_lab"] == []
    # 总览卡片是“今日/本周”口径，不随趋势区间变化
    assert past_dash["overview"]["today_violations"] == 3

    assert (
        client.get(
            "/api/v1/reports/dashboard",
            headers=admin_headers,
            params={"start_time": day_start.isoformat()},
        ).status_code
        == 400
    )
    assert (
        client.get(
            "/api/v1/reports/dashboard",
            headers=admin_headers,
            params={
                "start_time": day_end.isoformat(),
                "end_time": day_start.isoformat(),
            },
        ).status_code
        == 400
    )

    # 低分人数统计（全体学生口径）
    rules = client.get(
        "/api/v1/points/rules", headers=admin_headers
    ).json()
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
    v4 = _create_violation(client, 1, cam1["id"], "no_goggles")
    assert _confirm(
        client, admin_headers, v4["id"], student_id
    ).status_code == 200
    low_dash = client.get(
        "/api/v1/reports/dashboard", headers=admin_headers
    ).json()
    assert low_dash["overview"]["student_count"] == 1
    assert low_dash["overview"]["low_score_count"] == 1


def test_report_exports_csv_xlsx_and_permissions(
    client, seeded, admin_headers, labadmin_headers, student_headers
):
    lab2 = _create_lab(client, admin_headers, "B302 化学实验室")
    cam1 = _create_camera(client, admin_headers, 1, "A301 入口摄像头")
    cam2 = _create_camera(
        client, admin_headers, lab2["id"], "B302 入口摄像头"
    )
    student_id = _find_user_id(client, admin_headers, "student")

    v1 = _create_violation(client, 1, cam1["id"], "no_goggles")
    assert _confirm(
        client, admin_headers, v1["id"], student_id, remark="已核对抓拍"
    ).status_code == 200
    order1 = _order_for_violation(client, admin_headers, v1["id"])
    _complete_order(
        client,
        admin_headers,
        student_headers,
        order1["id"],
        measures="更换护目镜并复查",
        comment="整改到位",
    )
    v2 = _create_violation(
        client, lab2["id"], cam2["id"], "intrusion", source="intrusion"
    )
    assert _confirm(
        client, admin_headers, v2["id"], student_id
    ).status_code == 200
    order2 = _order_for_violation(client, admin_headers, v2["id"])
    v3 = _create_violation(client, 1, cam1["id"], "no_glove")

    # 学生不可访问统计分析/报表
    for path in [
        "/api/v1/reports/dashboard",
        "/api/v1/reports/export/violations",
        "/api/v1/reports/export/rectifications",
        "/api/v1/reports/export/points",
    ]:
        assert client.get(path, headers=student_headers).status_code == 403

    # ===== 违规记录 CSV =====
    response = client.get(
        "/api/v1/reports/export/violations", headers=admin_headers
    )
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    disposition = response.headers["content-disposition"]
    assert 'attachment; filename="violations_' in disposition
    assert disposition.endswith('.csv"')
    rows = _csv_rows(response)
    assert rows[0][0] == "违规ID"
    assert rows[0][1] == "违规类型"
    assert len(rows[0]) == 14
    assert len(rows) == 4
    by_id = {row[0]: row for row in rows[1:]}
    row1 = by_id[str(v1["id"])]
    assert row1[1] == "未佩戴护目镜"
    assert row1[2] == "no_goggles"
    assert row1[3] == "穿戴检测"
    assert row1[4] == "0.880"
    assert row1[5] == "明安人工智能实验室"
    assert row1[6] == "A301 入口摄像头"
    assert row1[7] == "李培强"
    assert row1[8] == "已确认"
    assert row1[12] == "已核对抓拍"
    assert by_id[str(v3["id"])][8] == "待确认"

    confirmed_rows = _csv_rows(
        client.get(
            "/api/v1/reports/export/violations",
            headers=admin_headers,
            params={"status": "confirmed"},
        )
    )
    assert len(confirmed_rows) == 3
    type_rows = _csv_rows(
        client.get(
            "/api/v1/reports/export/violations",
            headers=admin_headers,
            params={"type": "no_goggles"},
        )
    )
    assert len(type_rows) == 2
    lab2_rows = _csv_rows(
        client.get(
            "/api/v1/reports/export/violations",
            headers=admin_headers,
            params={"lab_id": lab2["id"]},
        )
    )
    assert len(lab2_rows) == 2
    assert lab2_rows[1][1] == "危险区域入侵"
    assert lab2_rows[1][5] == "B302 化学实验室"
    past_rows = _csv_rows(
        client.get(
            "/api/v1/reports/export/violations",
            headers=admin_headers,
            params={
                "start_time": "2020-01-01T00:00:00",
                "end_time": "2020-01-02T23:59:59",
            },
        )
    )
    assert len(past_rows) == 1
    assert (
        client.get(
            "/api/v1/reports/export/violations",
            headers=admin_headers,
            params={
                "start_time": "2020-01-02T00:00:00",
                "end_time": "2020-01-01T00:00:00",
            },
        ).status_code
        == 400
    )

    # ===== 违规记录 XLSX =====
    xlsx = client.get(
        "/api/v1/reports/export/violations",
        headers=admin_headers,
        params={"format": "xlsx"},
    )
    assert xlsx.status_code == 200
    assert "spreadsheetml.sheet" in xlsx.headers["content-type"]
    assert xlsx.headers["content-disposition"].endswith('.xlsx"')
    workbook = load_workbook(BytesIO(xlsx.content), read_only=True)
    sheet = workbook.active
    excel_rows = list(sheet.iter_rows(values_only=True))
    assert excel_rows[0][0] == "违规ID"
    assert len(excel_rows) == 4
    assert {row[1] for row in excel_rows[1:]} == {
        "未佩戴护目镜",
        "未佩戴手套",
        "危险区域入侵",
    }
    workbook.close()

    # ===== 整改记录 CSV / XLSX =====
    rect_response = client.get(
        "/api/v1/reports/export/rectifications", headers=admin_headers
    )
    assert rect_response.status_code == 200
    rect_rows = _csv_rows(rect_response)
    assert rect_rows[0][0] == "整改单号"
    assert rect_rows[0][8] == "整改措施"
    assert len(rect_rows) == 3
    by_order = {row[0]: row for row in rect_rows[1:]}
    row1 = by_order[order1["order_no"]]
    assert row1[1] == str(v1["id"])
    assert row1[2] == "未佩戴护目镜"
    assert row1[3] == "明安人工智能实验室"
    assert row1[4] == "李培强"
    assert row1[5] == "复核通过"
    assert row1[6] != ""
    assert row1[7] == "否"
    assert row1[8] == "更换护目镜并复查"
    assert row1[12] == "整改到位"
    assert by_order[order2["order_no"]][5] == "待处理"

    lab1_rect = _csv_rows(
        client.get(
            "/api/v1/reports/export/rectifications",
            headers=admin_headers,
            params={"lab_id": 1},
        )
    )
    assert len(lab1_rect) == 2
    assert lab1_rect[1][0] == order1["order_no"]
    reviewed_rect = _csv_rows(
        client.get(
            "/api/v1/reports/export/rectifications",
            headers=admin_headers,
            params={"status": "reviewed"},
        )
    )
    assert len(reviewed_rect) == 2
    assert reviewed_rect[1][5] == "复核通过"
    rect_xlsx = client.get(
        "/api/v1/reports/export/rectifications",
        headers=admin_headers,
        params={"format": "xlsx"},
    )
    assert rect_xlsx.status_code == 200
    workbook = load_workbook(BytesIO(rect_xlsx.content), read_only=True)
    rect_excel = list(workbook.active.iter_rows(values_only=True))
    assert rect_excel[0][0] == "整改单号"
    assert len(rect_excel) == 3
    workbook.close()

    # ===== 积分台账 CSV / XLSX =====
    point_response = client.get(
        "/api/v1/reports/export/points", headers=admin_headers
    )
    assert point_response.status_code == 200
    point_rows = _csv_rows(point_response)
    assert point_rows[0][0] == "台账ID"
    assert point_rows[0][1] == "学生姓名"
    assert point_rows[0][3] == "变动值"
    assert len(point_rows) == 3
    assert {row[1] for row in point_rows[1:]} == {"李培强"}
    assert {row[3] for row in point_rows[1:]} == {"-2", "-5"}
    assert all("违规扣分" in row[4] for row in point_rows[1:])
    assert {row[7] for row in point_rows[1:]} == {"98", "93"}
    point_xlsx = client.get(
        "/api/v1/reports/export/points",
        headers=admin_headers,
        params={"format": "xlsx"},
    )
    assert point_xlsx.status_code == 200
    workbook = load_workbook(BytesIO(point_xlsx.content), read_only=True)
    point_excel = list(workbook.active.iter_rows(values_only=True))
    assert point_excel[0][0] == "台账ID"
    assert len(point_excel) == 3
    workbook.close()

    # ===== 实验室管理员权限隔离 =====
    assert (
        client.get(
            "/api/v1/reports/export/violations",
            headers=labadmin_headers,
            params={"lab_id": lab2["id"]},
        ).status_code
        == 403
    )
    labadmin_violations = client.get(
        "/api/v1/reports/export/violations", headers=labadmin_headers
    )
    assert labadmin_violations.status_code == 200
    labadmin_text = labadmin_violations.content.decode("utf-8-sig")
    assert "明安人工智能实验室" in labadmin_text
    assert "B302 化学实验室" not in labadmin_text
    assert len(_csv_rows(labadmin_violations)) == 3

    labadmin_rect = client.get(
        "/api/v1/reports/export/rectifications", headers=labadmin_headers
    )
    assert labadmin_rect.status_code == 200
    labadmin_rect_text = labadmin_rect.content.decode("utf-8-sig")
    assert order1["order_no"] in labadmin_rect_text
    assert order2["order_no"] not in labadmin_rect_text
    assert len(_csv_rows(labadmin_rect)) == 2

    labadmin_points = client.get(
        "/api/v1/reports/export/points", headers=labadmin_headers
    )
    assert labadmin_points.status_code == 200
    assert len(_csv_rows(labadmin_points)) == 3


def test_export_sanitizes_spreadsheet_formula_cells(
    client, seeded, admin_headers
):
    camera = _create_camera(client, admin_headers, 1, "A301 入口摄像头")
    formula = '=HYPERLINK("http://example.com","click")'
    violation = _create_violation(
        client, 1, camera["id"], "no_goggles", remark=formula
    )

    csv_response = client.get(
        "/api/v1/reports/export/violations", headers=admin_headers
    )
    assert csv_response.status_code == 200
    csv_rows = _csv_rows(csv_response)
    row = next(
        item for item in csv_rows[1:] if item[0] == str(violation["id"])
    )
    assert row[12] == "'" + formula

    xlsx_response = client.get(
        "/api/v1/reports/export/violations",
        headers=admin_headers,
        params={"format": "xlsx"},
    )
    assert xlsx_response.status_code == 200
    workbook = load_workbook(BytesIO(xlsx_response.content), read_only=True)
    try:
        values = list(workbook.active.iter_rows(values_only=True))
    finally:
        workbook.close()
    xrow = next(
        item for item in values[1:] if item[0] == violation["id"]
    )
    assert xrow[12] == "'" + formula
