"""8 模块端到端演示脚本（调用运行中的后端 API）。

用法（在 backend 目录下，先启动后端并执行 python -m app.scripts.seed_demo）：
    python -m app.scripts.e2e_demo
    python -m app.scripts.e2e_demo --base-url http://127.0.0.1:8000/api/v1

流程覆盖：
1) 实验室准入：学生申请 → 管理员审批 → 学生签到 → 内部准入状态 allowed
2) 穿戴违规检测：通过内部接口模拟 AI 上报未佩戴护目镜
3) 危险区域入侵检测：通过内部接口模拟 AI 上报入侵
4) 抓拍取证：校验抓拍图 /media 可访问，管理员确认并绑定责任人/忽略
5) 整改复查闭环：学生开始、提交整改 → 管理员复核通过
6) 安全积分：违规确认自动扣分、积分台账可追溯
7) 告警通知：学生收到违规/整改/复核通知，未读数正确，可标记已读
8) 统计分析：统计接口包含本次数据，CSV/XLSX 导出可用
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from app.core.config import get_settings


class DemoError(RuntimeError):
    """演示流程断言失败。"""


class ApiClient:
    def __init__(self, base_url: str, timeout: int = 20) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        body: dict | None = None,
        headers: dict | None = None,
        raw: bool = False,
    ):
        url = self.base_url + path
        data = (
            json.dumps(body, ensure_ascii=False).encode("utf-8")
            if body is not None
            else None
        )
        merged_headers = {"Content-Type": "application/json", **(headers or {})}
        if token:
            merged_headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(
            url, data=data, method=method, headers=merged_headers
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                status = response.status
                response_headers = dict(response.headers)
                content = response.read()
        except urllib.error.HTTPError as exc:
            status = exc.code
            response_headers = dict(exc.headers)
            content = exc.read()
        except urllib.error.URLError as exc:
            raise DemoError(f"无法连接后端 {url}: {exc.reason}") from exc
        if raw:
            if status >= 400:
                raise DemoError(f"{method} {path} 返回 {status}")
            return status, response_headers, content
        payload = None
        if content:
            try:
                payload = json.loads(content.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                payload = content.decode("utf-8", errors="replace")
        if status >= 400:
            detail = (
                payload.get("detail") if isinstance(payload, dict) else payload
            )
            raise DemoError(f"{method} {path} 返回 {status}: {detail}")
        return status, payload

    def get(self, path: str, token: str | None = None, headers: dict | None = None):
        return self.request("GET", path, token=token, headers=headers)[1]

    def post(
        self,
        path: str,
        body: dict | None = None,
        token: str | None = None,
        headers: dict | None = None,
    ):
        return self.request(
            "POST", path, body=body, token=token, headers=headers
        )[1]

    def put(
        self,
        path: str,
        body: dict | None = None,
        token: str | None = None,
    ):
        return self.request(
            "PUT", path, body=body, token=token
        )[1]

    def login(self, username: str, password: str) -> str:
        data = self.post(
            "/auth/login", {"username": username, "password": password}
        )
        return data["access_token"]


def _origin(base_url: str) -> str:
    return base_url.split("/api/v1")[0].rstrip("/")


def _get_absolute(url: str, timeout: int = 15):
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()
    except urllib.error.URLError as exc:
        raise DemoError(f"无法访问 {url}: {exc.reason}") from exc


def _step(number: int, title: str) -> None:
    print(f"\n[{number}/8] {title}")


def run_demo(base_url: str) -> None:
    api = ApiClient(base_url)
    origin = _origin(base_url)
    settings = get_settings()
    internal_headers = {"X-Internal-Token": settings.internal_api_token}

    health = api.get("/health")
    print(f"后端健康检查通过：{health.get('status', 'ok')}（{base_url}）")
    admin_token = api.login("admin", "admin123")
    student_token = api.login("student", "student123")

    labs = api.get("/labs?page=1&page_size=200", admin_token)["items"]
    lab = next(
        (item for item in labs if item["name"] == "明安人工智能实验室"),
        labs[0] if labs else None,
    )
    if lab is None:
        raise DemoError("没有可用实验室，请先运行 python -m app.scripts.seed_demo")
    cameras = [
        item
        for item in api.get("/cameras?page=1&page_size=200", admin_token)["items"]
        if item["lab_id"] == lab["id"]
    ]
    if not cameras:
        raise DemoError("实验室没有摄像头，请先运行 python -m app.scripts.seed_demo")
    camera = cameras[0]
    rules = [
        item
        for item in api.get(
            "/detect-rules?page=1&page_size=200", admin_token
        )["items"]
        if item.get("camera_id") == camera["id"]
    ]
    if not rules:
        raise DemoError(
            "摄像头没有检测规则，请先运行 python -m app.scripts.seed_demo"
        )
    users = api.get(
        "/users?keyword=student&page=1&page_size=100", admin_token
    )["items"]
    student = next(
        (item for item in users if item["username"] == "student"), None
    )
    if student is None:
        raise DemoError("未找到演示学生账号 student")
    student_id = student["id"]
    print(
        f"演示环境：实验室「{lab['name']}」/ 摄像头「{camera['name']}」"
        f"/ 检测规则「{rules[0]['name']}」/ 学生「{student.get('real_name')}」"
    )

    snapshot_path = "snapshots/demo/evidence_intrusion.jpg"
    media_status, _, media_body = _get_absolute(
        f"{origin}/media/{snapshot_path}"
    )
    if media_status != 200:
        raise DemoError(
            "演示抓拍图不可访问，请先运行 python -m app.scripts.seed_demo"
        )
    print(f"演示抓拍图可访问：{len(media_body)} 字节（HTTP 200）")

    # ===== 1. 实验室准入 =====
    _step(1, "实验室准入登记：学生申请 → 管理员审批 → 学生签到")
    now = datetime.now()
    access = api.post(
        "/access-registrations",
        {
            "lab_id": lab["id"],
            "purpose": f"[M11流程] 准入演示 {now:%Y%m%d%H%M%S}",
            "start_time": (now - timedelta(minutes=5)).isoformat(
                timespec="seconds"
            ),
            "end_time": (now + timedelta(hours=2)).isoformat(
                timespec="seconds"
            ),
        },
        token=student_token,
    )
    registration_id = access["id"]
    approved = api.post(
        f"/access-registrations/{registration_id}/review",
        {"approved": True},
        token=admin_token,
    )
    checked_in = api.post(
        f"/access-registrations/{registration_id}/checkin",
        token=student_token,
    )
    access_status = api.get(
        f"/internal/labs/{lab['id']}/access-status",
        headers=internal_headers,
    )
    if not (
        access_status.get("allowed")
        and access_status.get("checked_in_count", 0) >= 1
    ):
        raise DemoError(f"准入状态未生效：{access_status}")
    print(
        f"准入记录#{registration_id}：{access['status']} → "
        f"{approved['status']} → {checked_in['status']}；"
        f"内部准入状态 allowed={access_status['allowed']}，"
        f"有效预约 {access_status['valid_registration_count']}，"
        f"已签到 {access_status['checked_in_count']}"
    )

    # 记录确认前的积分与未读数
    before_points = api.get("/points/me", student_token)["points_balance"]
    unread_before = api.get(
        "/notifications/unread-count", student_token
    )["unread_count"]

    # ===== 2. 穿戴违规上报 =====
    _step(2, "穿戴违规检测：模拟 AI 上报未佩戴护目镜")
    ppe_violation = api.post(
        "/internal/violations",
        {
            "lab_id": lab["id"],
            "camera_id": camera["id"],
            "type": "no_goggles",
            "confidence": 0.91,
            "source": "ppe",
            "snapshot_path": snapshot_path,
            "remark": "[M11流程] 模拟 AI 上报-未佩戴护目镜",
        },
        headers=internal_headers,
    )
    print(
        f"违规#{ppe_violation['id']} {ppe_violation['type']} 已上报，"
        f"状态 {ppe_violation['status']}，抓拍 {ppe_violation['snapshot_path']}"
    )

    # ===== 3. 入侵违规上报 =====
    _step(3, "危险区域入侵检测：模拟 AI 上报入侵")
    intrusion_violation = api.post(
        "/internal/violations",
        {
            "lab_id": lab["id"],
            "camera_id": camera["id"],
            "type": "intrusion",
            "confidence": 0.87,
            "source": "intrusion",
            "snapshot_path": snapshot_path,
            "remark": "[M11流程] 模拟 AI 上报-危险区域入侵",
        },
        headers=internal_headers,
    )
    print(
        f"违规#{intrusion_violation['id']} {intrusion_violation['type']} 已上报，"
        f"抓拍 {intrusion_violation['snapshot_path']}"
    )

    # ===== 4. 抓拍取证与违规记录 =====
    _step(4, "抓拍取证与违规记录：确认绑定责任人 / 忽略")
    for violation in (ppe_violation, intrusion_violation):
        detail = api.get(f"/violations/{violation['id']}", admin_token)
        if not detail.get("snapshot_url"):
            raise DemoError(f"违规#{violation['id']} 没有抓拍地址")
        status, _, body = _get_absolute(origin + detail["snapshot_url"])
        if status != 200 or not body:
            raise DemoError(
                f"抓拍图 {detail['snapshot_url']} 无法访问：HTTP {status}"
            )
    print("两条违规抓拍图均可通过 /media 访问（HTTP 200）")
    confirmed = api.put(
        f"/violations/{ppe_violation['id']}/confirm",
        {
            "user_id": student_id,
            "remark": "[M11流程] 管理员确认并绑定李培强",
        },
        token=admin_token,
    )
    ignored = api.put(
        f"/violations/{intrusion_violation['id']}/ignore",
        {"remark": "[M11流程] 演示忽略"},
        token=admin_token,
    )
    orders = api.get(
        "/rectifications?page=1&page_size=200", admin_token
    )["items"]
    order = next(
        (item for item in orders if item["violation_id"] == ppe_violation["id"]),
        None,
    )
    if order is None:
        raise DemoError("确认违规后未自动生成整改单")
    print(
        f"违规#{ppe_violation['id']} 已确认并绑定 {confirmed['user_name']}，"
        f"自动生成整改单 {order['order_no']}；"
        f"入侵违规#{intrusion_violation['id']} 已忽略（{ignored['status']}）"
    )

    # ===== 5. 整改复查闭环 =====
    _step(5, "整改复查闭环：开始处理 → 提交整改 → 复核通过")
    started = api.post(
        f"/rectifications/{order['id']}/start", {}, token=student_token
    )
    submitted = api.post(
        f"/rectifications/{order['id']}/submit",
        {"measures": "[M11流程] 已佩戴护目镜并完成安全复查"},
        token=student_token,
    )
    reviewed = api.post(
        f"/rectifications/{order['id']}/review",
        {"approved": True, "comment": "[M11流程] 整改到位，复核通过"},
        token=admin_token,
    )
    order_detail = api.get(
        f"/rectifications/{order['id']}", admin_token
    )
    actions = [log["action"] for log in order_detail.get("logs", [])]
    if order_detail["status"] != "reviewed" or "review_pass" not in actions:
        raise DemoError(
            f"整改单状态异常：{order_detail['status']}，日志 {actions}"
        )
    print(
        f"整改单 {order['order_no']}：{started['status']} → "
        f"{submitted['status']} → {reviewed['status']}；"
        f"日志动作 {actions}"
    )

    # ===== 6. 安全积分 =====
    _step(6, "人员安全积分：违规确认自动扣分与台账追溯")
    point_rules = api.get("/points/rules", admin_token)
    rule = next(
        (
            item
            for item in point_rules
            if item["violation_type"] == "no_goggles"
        ),
        None,
    )
    expected_deduct = (
        rule["deduct_points"]
        if rule is not None and rule.get("enabled", True)
        else 0
    )
    after_points = api.get("/points/me", student_token)["points_balance"]
    expected_points = before_points - expected_deduct
    if after_points != expected_points:
        raise DemoError(
            f"积分未按规则扣分：before={before_points}, "
            f"deduct={expected_deduct}, after={after_points}"
        )
    ledger = api.get(
        f"/points/ledger?violation_id={ppe_violation['id']}&page_size=20",
        student_token,
    )
    if ledger["total"] != 1:
        raise DemoError(f"积分台账记录数量异常：{ledger['total']}")
    print(
        f"积分 {before_points} → {after_points}"
        f"（按规则扣除 {expected_deduct} 分）；"
        f"台账：{ledger['items'][0]['reason']}"
    )

    # ===== 7. 告警通知 =====
    _step(7, "告警通知：未读数、消息内容与标记已读")
    unread_after = api.get(
        "/notifications/unread-count", student_token
    )["unread_count"]
    if unread_after < unread_before + 3:
        raise DemoError(
            f"学生未读数未达到预期：before={unread_before}, "
            f"after={unread_after}"
        )
    notices = api.get(
        "/notifications?page=1&page_size=50", student_token
    )["items"]
    titles = {item["title"] for item in notices}
    required_titles = {"违规确认通知", "新的整改任务", "整改复核通过"}
    missing = required_titles - titles
    if missing:
        raise DemoError(f"缺少通知：{sorted(missing)}")
    unread_notice = next(
        (item for item in notices if item["read_at"] is None), None
    )
    if unread_notice is None:
        raise DemoError("没有可标记的未读通知")
    marked = api.post(
        f"/notifications/{unread_notice['id']}/read",
        token=student_token,
    )
    unread_after_read = api.get(
        "/notifications/unread-count", student_token
    )["unread_count"]
    if unread_after_read != unread_after - 1:
        raise DemoError(
            f"标记已读后未读数异常：{unread_after} → {unread_after_read}"
        )
    print(
        f"学生未读数 {unread_before} → {unread_after}；"
        f"收到通知包含 {sorted(required_titles)}；"
        f"标记「{marked['title']}」已读后未读 {unread_after_read}"
    )

    # ===== 8. 统计分析 =====
    _step(8, "统计分析与报表：总览、图表与 CSV/XLSX 导出")
    range_start = now - timedelta(days=14)
    range_end = now + timedelta(days=1)
    query = urllib.parse.urlencode(
        {
            "lab_id": lab["id"],
            "start_time": range_start.isoformat(timespec="seconds"),
            "end_time": range_end.isoformat(timespec="seconds"),
        }
    )
    dashboard = api.get(f"/reports/dashboard?{query}", admin_token)
    overview = dashboard["overview"]
    if (
        overview["total_violations"] < 1
        or overview["total_rectifications"] < 1
        or overview["reviewed_rectifications"] < 1
    ):
        raise DemoError(f"统计总览未包含本次演示数据：{overview}")
    if not any(item["type"] == "no_goggles" for item in dashboard["by_type"]):
        raise DemoError("违规类型分布缺少未佩戴护目镜")
    if sum(item["violations"] for item in dashboard["trend"]) < 1:
        raise DemoError("违规趋势数据为空")
    if not dashboard["by_lab"] or not dashboard["efficiency_by_lab"]:
        raise DemoError("实验室分布或处置效率数据为空")
    status, _, csv_bytes = api.request(
        "GET",
        f"/reports/export/violations?format=csv&{query}",
        token=admin_token,
        raw=True,
    )
    if (
        status != 200
        or not csv_bytes.startswith(b"\xef\xbb\xbf")
        or "违规ID" not in csv_bytes.decode("utf-8-sig")
    ):
        raise DemoError("违规 CSV 导出文件格式异常")
    status, _, xlsx_bytes = api.request(
        "GET",
        f"/reports/export/violations?format=xlsx&{query}",
        token=admin_token,
        raw=True,
    )
    if status != 200 or not xlsx_bytes.startswith(b"PK"):
        raise DemoError("违规 XLSX 导出文件格式异常")
    print(
        f"统计总览：今日违规 {overview['today_violations']} 条，"
        f"待处理整改单 {overview['pending_rectifications']} 张，"
        f"整改完成率 {overview['rectification_completion_rate']}%，"
        f"低分预警 {overview['low_score_count']} 人"
    )
    print(
        f"违规导出：CSV {len(csv_bytes)} 字节（UTF-8 BOM + 表头），"
        f"XLSX {len(xlsx_bytes)} 字节（PK 文件头）"
    )

    # 收尾：签退本次准入记录，避免留下进行中的预约
    checkout = api.post(
        f"/access-registrations/{registration_id}/checkout",
        token=student_token,
    )
    print(f"\n收尾：准入记录#{registration_id} 已签退（{checkout['status']}）")
    print(
        f"全部 8 个模块演示流程通过！本次生成：违规#{ppe_violation['id']}、"
        f"违规#{intrusion_violation['id']}、整改单 {order['order_no']}。"
    )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="明安实验室系统 8 模块端到端演示")
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000/api/v1",
        help="后端 API 地址（默认 http://127.0.0.1:8000/api/v1）",
    )
    args = parser.parse_args()
    try:
        run_demo(args.base_url)
    except DemoError as exc:
        print(f"\n[FAIL] {exc}")
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
