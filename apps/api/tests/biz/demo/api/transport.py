"""Demo 业务线 HTTP transport：基于 lib.http_transport.HttpTransport 的薄封装。

统一走框架的 HTTP 证据（[HTTP] 日志 / Allure 附件）与 ApiHttpResponse 返回结构。
"""

from __future__ import annotations

from typing import Any

import httpx

from lib.config.config_settings import cm
from lib.http_transport import (
    ApiHttpResponse,
    HttpTransport,
    get_biz_api_base_url,
    resolve_access_token,
)


# httpx.Client 初始化会加载系统 CA 证书（Windows 上约 1~2 秒/次）；
# 按 (base_url, access_token, timeout) 复用客户端，避免每个请求重复初始化。
_HTTP_CLIENTS: dict[tuple[str, str | None, float], httpx.Client] = {}


def _shared_http_client(base_url: str, access_token: str | None, timeout: float) -> httpx.Client:
    """按 (base_url, token, timeout) 复用 httpx.Client。

    每次取用前清空 Cookie：登录响应会下发 demo_session Cookie，若被复用的客户端
    自动携带，会让「未登录请求」误判为已认证。API 侧只认 Authorization: Bearer。
    """
    key = (base_url, access_token, timeout)
    client = _HTTP_CLIENTS.get(key)
    if client is None or client.is_closed:
        headers: dict[str, str] = {}
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        client = httpx.Client(base_url=base_url, headers=headers, timeout=timeout)
        _HTTP_CLIENTS[key] = client
    client.cookies.clear()
    return client


def close_demo_clients() -> None:
    """关闭本进程缓存的 Demo httpx 客户端（会话结束时调用）。"""
    for client in _HTTP_CLIENTS.values():
        try:
            client.close()
        except Exception:  # noqa: BLE001 - 清理阶段忽略关闭异常
            pass
    _HTTP_CLIENTS.clear()


class _DemoClient:
    """最小 httpx 客户端包装，满足 HttpTransport 的 build_client 调用约定。"""

    def __init__(self, *, base_url: str, access_token: str | None = None, timeout: float = 30.0) -> None:
        self._client = _shared_http_client(base_url, access_token, timeout)

    def get_httpx_client(self) -> httpx.Client:
        """返回底层 httpx.Client。"""
        return self._client


def _build_client(*, access_token: str | None = None, timeout: float = 30.0) -> _DemoClient:
    """构造 Demo 客户端：base_url 来自当前环境配置，token 显式传入。"""
    return _DemoClient(
        base_url=get_biz_api_base_url("demo"),
        access_token=resolve_access_token("demo", access_token, fallback=False),
        timeout=timeout,
    )


transport = HttpTransport(build_client=_build_client)


def request_json(
    method: str,
    path: str,
    *,
    access_token: str | None = None,
    json_body: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> ApiHttpResponse:
    """发送 JSON 请求（GET / POST），统一返回 ApiHttpResponse。

    Args:
        method: HTTP 方法（GET / POST）
        path: 相对 api_base_url 的路径（以 / 开头）
        access_token: 可选 Bearer token
        json_body: POST 请求体
        timeout: 超时秒数

    Returns:
        ApiHttpResponse
    """
    verb = method.upper()
    if verb == "GET":
        return transport.get_json(path, access_token=access_token, timeout=timeout)
    if verb == "POST":
        return transport.post_json(
            path, json_body=json_body or {}, access_token=access_token, timeout=timeout
        )
    raise ValueError(f"不支持的方法: {method}")


def current_env_account() -> tuple[str, str]:
    """读取当前环境配置的账号与密码（用于登录用例）。"""
    biz_cm = cm.get_biz("demo")
    account = str(biz_cm.get_env("account_config.account", "") or "")
    password = str(biz_cm.get_env("account_config.password", "") or "")
    return account, password
