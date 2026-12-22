"""Demo 业务线本地 mock server（仅标准库）。

用于在无外网、无真实后端的环境下演示 API 自动化分层：
- `python -m tests.biz.demo.mock_server` 可单独启动（默认 127.0.0.1:8765）；
- pytest 会话 fixture 会自动启动并在结束后关闭；若端口已有健康实例则直接复用。
"""

from __future__ import annotations

import json
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
DEMO_USERNAME = "demo"
DEMO_PASSWORD = "demo"  # 合成演示账号
DEMO_TOKEN = "demo-token"
DEMO_COOKIE_NAME = "demo_session"

# 合成数据集（12 条，覆盖 active / archived / draft 三种状态）
_SEED_ITEMS: list[dict[str, Any]] = [
    {"id": "item-001", "name": "Alpha Customer Import", "status": "active", "category": "sales", "owner": "demo-owner-1"},
    {"id": "item-002", "name": "Alpha Order Sync", "status": "active", "category": "sales", "owner": "demo-owner-1"},
    {"id": "item-003", "name": "Beta Invoice Batch", "status": "active", "category": "finance", "owner": "demo-owner-2"},
    {"id": "item-004", "name": "Beta Refund Review", "status": "archived", "category": "finance", "owner": "demo-owner-2"},
    {"id": "item-005", "name": "Gamma Product Catalog", "status": "active", "category": "catalog", "owner": "demo-owner-3"},
    {"id": "item-006", "name": "Gamma Price Update", "status": "draft", "category": "catalog", "owner": "demo-owner-3"},
    {"id": "item-007", "name": "Delta Shipping Notice", "status": "active", "category": "logistics", "owner": "demo-owner-1"},
    {"id": "item-008", "name": "Delta Warehouse Audit", "status": "archived", "category": "logistics", "owner": "demo-owner-4"},
    {"id": "item-009", "name": "Epsilon Survey Export", "status": "draft", "category": "research", "owner": "demo-owner-4"},
    {"id": "item-010", "name": "Epsilon Usage Report", "status": "active", "category": "research", "owner": "demo-owner-5"},
    {"id": "item-011", "name": "Zeta Legacy Archive", "status": "archived", "category": "archive", "owner": "demo-owner-5"},
    {"id": "item-012", "name": "Zeta Onboarding Checklist", "status": "active", "category": "ops", "owner": "demo-owner-5"},
]


class DemoStore:
    """进程内数据仓库：线程安全地维护条目与导出自增编号。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.items: list[dict[str, Any]] = [dict(item) for item in _SEED_ITEMS]
        self._export_seq = 0

    def list_items(
        self,
        *,
        status: str | None = None,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 10,
    ) -> dict[str, Any]:
        """按状态 / 关键字过滤并分页，返回统一的列表结构。"""
        rows = list(self.items)
        if status:
            rows = [row for row in rows if row["status"] == status]
        if keyword:
            needle = keyword.lower()
            rows = [
                row for row in rows
                if needle in row["name"].lower() or needle in row["category"].lower()
            ]
        total = len(rows)
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        start = (page - 1) * page_size
        return {
            "items": rows[start : start + page_size],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def get_item(self, item_id: str) -> dict[str, Any] | None:
        """按 id 取单条，不存在返回 None。"""
        for row in self.items:
            if row["id"] == item_id:
                return dict(row)
        return None

    def create_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        """新增条目并分配自增 id。"""
        with self._lock:
            next_no = len(self.items) + 1
            item = {
                "id": f"item-{next_no:03d}",
                "name": str(payload.get("name", "")).strip(),
                "status": str(payload.get("status") or "draft"),
                "category": str(payload.get("category") or "general"),
                "owner": str(payload.get("owner") or "demo-owner-1"),
            }
            self.items.append(item)
            return dict(item)

    def next_export_task(self, mode: str, fmt: str, row_count: int) -> dict[str, Any]:
        """生成一个同步完成的导出任务描述（演示用）。"""
        with self._lock:
            self._export_seq += 1
            task_id = f"exp-{self._export_seq:04d}"
        return {
            "task_id": task_id,
            "status": "completed",
            "mode": mode,
            "format": fmt,
            "file_name": f"items-export.{fmt}",
            "row_count": row_count,
        }


STORE = DemoStore()


def _is_authorized(headers: Any) -> bool:
    """校验 Bearer token 或会话 Cookie。"""
    auth = (headers.get("Authorization") or "").strip()
    if auth.lower().startswith("bearer ") and auth[7:].strip() == DEMO_TOKEN:
        return True
    cookie = headers.get("Cookie") or ""
    return f"{DEMO_COOKIE_NAME}={DEMO_TOKEN}" in cookie


class DemoRequestHandler(BaseHTTPRequestHandler):
    """Demo mock API 路由处理。"""

    server_version = "DemoMockServer/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - 基类签名
        """静默访问日志，避免测试输出噪声。"""

    def _send_json(self, status: int, payload: dict[str, Any], *, headers: dict[str, str] | None = None) -> None:
        """输出 JSON 响应。"""
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        """读取请求体 JSON；非法 JSON 返回空字典。"""
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b""
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def _ok(self, data: Any, *, status: int = 200, headers: dict[str, str] | None = None) -> None:
        """统一成功信封。"""
        self._send_json(status, {"code": 0, "message": "ok", "data": data}, headers=headers)

    def _error(self, status: int, code: int, message: str) -> None:
        """统一失败信封。"""
        self._send_json(status, {"code": code, "message": message, "data": None})

    def do_GET(self) -> None:  # noqa: N802 - 基类命名
        """处理 GET 路由。"""
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path == "/health":
            self._ok({"status": "ok"})
            return

        if path == "/api/auth/me":
            if not _is_authorized(self.headers):
                self._error(401, 401, "unauthorized")
                return
            self._ok({"id": 1, "username": DEMO_USERNAME, "display_name": "Demo User", "role": "tester"})
            return

        if path == "/api/items":
            if not _is_authorized(self.headers):
                self._error(401, 401, "unauthorized")
                return
            try:
                page = int((query.get("page") or ["1"])[0])
                page_size = int((query.get("page_size") or ["10"])[0])
            except ValueError:
                self._error(400, 400, "page and page_size must be integers")
                return
            result = STORE.list_items(
                status=(query.get("status") or [None])[0],
                keyword=(query.get("keyword") or [None])[0],
                page=page,
                page_size=page_size,
            )
            self._ok(result)
            return

        if path.startswith("/api/items/"):
            if not _is_authorized(self.headers):
                self._error(401, 401, "unauthorized")
                return
            item_id = urllib.parse.unquote(path.split("/api/items/", 1)[1])
            item = STORE.get_item(item_id)
            if item is None:
                self._error(404, 404, "item not found")
                return
            self._ok(item)
            return

        self._error(404, 404, "not found")

    def do_POST(self) -> None:  # noqa: N802 - 基类命名
        """处理 POST 路由。"""
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/auth/login":
            body = self._read_json()
            if body.get("username") == DEMO_USERNAME and body.get("password") == DEMO_PASSWORD:
                self._ok(
                    {
                        "access_token": DEMO_TOKEN,
                        "token_type": "Bearer",
                        "user": {
                            "id": 1,
                            "username": DEMO_USERNAME,
                            "display_name": "Demo User",
                            "role": "tester",
                        },
                    },
                    headers={"Set-Cookie": f"{DEMO_COOKIE_NAME}={DEMO_TOKEN}; Path=/; Max-Age=3600; SameSite=Lax"},
                )
            else:
                self._error(401, 401, "invalid credentials")
            return

        if path == "/api/items":
            if not _is_authorized(self.headers):
                self._error(401, 401, "unauthorized")
                return
            body = self._read_json()
            if not str(body.get("name") or "").strip():
                self._error(400, 400, "name is required")
                return
            item = STORE.create_item(body)
            self._ok(item, status=201)
            return

        if path == "/api/items/export":
            if not _is_authorized(self.headers):
                self._error(401, 401, "unauthorized")
                return
            body = self._read_json()
            mode = str(body.get("mode") or "list")
            fmt = str(body.get("format") or "csv")
            if mode not in ("list", "custom"):
                self._error(400, 400, "mode must be list or custom")
                return
            if fmt not in ("csv", "xlsx"):
                self._error(400, 400, "format must be csv or xlsx")
                return
            row_count = STORE.list_items(page=1, page_size=100)["total"]
            task = STORE.next_export_task(mode, fmt, row_count)
            self._ok(task)
            return

        self._error(404, 404, "not found")


class MockServerHandle:
    """mock server 句柄：可优雅关闭；外部已运行实例则为 no-op。"""

    def __init__(self, server: ThreadingHTTPServer | None = None, thread: threading.Thread | None = None) -> None:
        self._server = server
        self._thread = thread

    @property
    def owned(self) -> bool:
        """是否由当前进程启动（外部复用实例为 False）。"""
        return self._server is not None

    def shutdown(self) -> None:
        """关闭本进程启动的 server 并等待线程退出。"""
        if self._server is None:
            return
        self._server.shutdown()
        self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)


def is_healthy(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, timeout: float = 0.5) -> bool:
    """探测目标地址是否已有健康的 mock server。"""
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/health", timeout=timeout) as resp:
            return resp.status == 200
    except Exception:  # noqa: BLE001
        return False


def ensure_mock_server(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> MockServerHandle:
    """确保本地 mock server 可用：已运行则复用，否则启动后台线程服务。"""
    if is_healthy(host, port):
        return MockServerHandle()
    server = ThreadingHTTPServer((host, port), DemoRequestHandler)
    thread = threading.Thread(target=server.serve_forever, name="demo-mock-server", daemon=True)
    thread.start()
    return MockServerHandle(server, thread)


def main() -> None:
    """命令行入口：独立启动 mock server（前台阻塞）。"""
    server = ThreadingHTTPServer((DEFAULT_HOST, DEFAULT_PORT), DemoRequestHandler)
    print(f"Demo mock server listening on http://{DEFAULT_HOST}:{DEFAULT_PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
