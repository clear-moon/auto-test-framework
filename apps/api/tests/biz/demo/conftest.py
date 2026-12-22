"""Demo 业务线 fixtures：本地 mock server、登录会话与客户端。"""

from __future__ import annotations

import urllib.parse

import pytest

from lib.http_transport import get_biz_api_base_url
from tests.biz.conftest import load_shared_user_info
from tests.biz.demo.api.clients.demo_client import DemoClient
from tests.biz.demo.api.transport import close_demo_clients
from tests.biz.demo.mock_server import ensure_mock_server
from tests.biz.demo.models.user_info import UserInfo
from tests.biz.login_registry import login_biz


def _configured_host_port() -> tuple[str, int]:
    """从当前环境配置的 api_base_url 解析 mock server 的 host 与 port。"""
    parsed = urllib.parse.urlparse(get_biz_api_base_url("demo"))
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 8765
    return host, port


@pytest.fixture(scope="session", autouse=True)
def demo_mock_server():
    """会话级启动本地 mock server；若目标端口已有健康实例则复用（不负责关闭）。"""
    host, port = _configured_host_port()
    handle = ensure_mock_server(host, port)
    yield handle
    close_demo_clients()
    handle.shutdown()


@pytest.fixture(scope="session")
def demo_user_info(demo_mock_server) -> UserInfo:
    """登录 Demo 业务线并返回 UserInfo（并行运行时优先复用 runner 共享登录信息）。"""
    shared = load_shared_user_info("demo", UserInfo)
    if shared is not None:
        return shared
    return login_biz("demo")


@pytest.fixture(scope="session")
def demo_token(demo_user_info: UserInfo) -> str:
    """当前会话的访问 token。"""
    return demo_user_info.token


@pytest.fixture()
def demo_client(demo_token: str) -> DemoClient:
    """携带当前会话 token 的 Demo API 客户端。"""
    return DemoClient(access_token=demo_token)
