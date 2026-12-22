"""Demo 业务线 API Client：只负责发请求，不做业务断言。"""

from __future__ import annotations

import urllib.parse
from typing import Any

from lib.http_transport import ApiHttpResponse
from tests.biz.demo.api.transport import request_json


class DemoClient:
    """Demo API 的薄客户端。"""

    def __init__(self, access_token: str | None = None, timeout: float = 30.0) -> None:
        self._access_token = access_token
        self._timeout = timeout

    def with_token(self, access_token: str) -> "DemoClient":
        """返回携带指定 token 的新客户端实例。"""
        return DemoClient(access_token=access_token, timeout=self._timeout)

    def login(self, username: str, password: str) -> ApiHttpResponse:
        """POST /api/auth/login。"""
        return request_json(
            "POST",
            "/api/auth/login",
            json_body={"username": username, "password": password},
            timeout=self._timeout,
        )

    def me(self) -> ApiHttpResponse:
        """GET /api/auth/me（需要 token）。"""
        return request_json("GET", "/api/auth/me", access_token=self._access_token, timeout=self._timeout)

    def list_items(
        self,
        *,
        status: str | None = None,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 10,
    ) -> ApiHttpResponse:
        """GET /api/items（支持状态、关键字与分页）。"""
        params: dict[str, Any] = {"page": page, "page_size": page_size}
        if status:
            params["status"] = status
        if keyword:
            params["keyword"] = keyword
        query = urllib.parse.urlencode(params)
        return request_json("GET", f"/api/items?{query}", access_token=self._access_token, timeout=self._timeout)

    def get_item(self, item_id: str) -> ApiHttpResponse:
        """GET /api/items/{id}。"""
        safe_id = urllib.parse.quote(item_id, safe="")
        return request_json("GET", f"/api/items/{safe_id}", access_token=self._access_token, timeout=self._timeout)

    def create_item(
        self,
        *,
        name: str,
        status: str = "draft",
        category: str = "general",
        owner: str = "demo-owner-1",
    ) -> ApiHttpResponse:
        """POST /api/items。"""
        return request_json(
            "POST",
            "/api/items",
            access_token=self._access_token,
            json_body={"name": name, "status": status, "category": category, "owner": owner},
            timeout=self._timeout,
        )

    def export_items(self, *, mode: str = "list", fmt: str = "csv") -> ApiHttpResponse:
        """POST /api/items/export。"""
        return request_json(
            "POST",
            "/api/items/export",
            access_token=self._access_token,
            json_body={"mode": mode, "format": fmt},
            timeout=self._timeout,
        )
