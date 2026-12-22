"""Demo 业务线登录接口用例。

测试目标：验证账号密码登录、token 访问受保护接口、错误凭据与未认证访问的错误码。
测试步骤：
1. 使用配置账号调用 POST /api/auth/login，校验返回 token 与用户信息；
2. 携带 token 调用 GET /api/auth/me，校验用户身份；
3. 使用错误密码 / 不存在账号登录，期望 401 与业务 code=401；
4. 不携带 token 访问 /api/items，期望 401。
测试备注：全部依赖本地 mock server（tests/biz/demo/mock_server.py），不访问外网。
"""

from __future__ import annotations

import pytest

from tests.biz.demo.api.clients.demo_client import DemoClient
from tests.biz.demo.api.transport import current_env_account
from tests.biz.demo.assertions.response_assertions import assert_error, assert_success
from tests.biz.demo.models.item import LoginData
from tests.biz.demo.services.auth_service import AuthService


@pytest.mark.smoke
def test_登录成功返回token与用户信息():
    """正确账号密码登录成功，返回 token 与用户信息，且 token 可访问受保护接口。"""
    account, password = current_env_account()
    client = DemoClient()
    resp = client.login(account, password)
    data = assert_success(resp)
    login_data = LoginData.model_validate(data)

    assert login_data.access_token
    assert login_data.token_type == "Bearer"
    assert login_data.user.username == account
    assert login_data.user.role == "tester"

    me_resp = client.with_token(login_data.access_token).me()
    me = assert_success(me_resp)
    assert me["username"] == account
    assert me["display_name"] == login_data.user.display_name


def test_服务层登录返回UserInfo(demo_token):
    """通过登录服务（login_registry 约定入口）返回的 UserInfo 带有效 token。"""
    account, password = current_env_account()
    user_info = AuthService().login_and_get_info(account=account, password=password)
    assert user_info.token == demo_token
    assert user_info.phone == account
    assert user_info.nickname == "Demo User"


@pytest.mark.parametrize(
    "username,password,case_id",
    [
        ("demo", "wrong-password", "wrong-password"),
        ("unknown-user", "demo", "unknown-user"),
        ("", "", "empty-credentials"),
    ],
    ids=lambda value: value if isinstance(value, str) else None,
)
def test_凭据错误返回401(username, password, case_id):
    """错误凭据登录返回 HTTP 401 与业务 code=401。"""
    resp = DemoClient().login(username, password)
    body = assert_error(resp, expected_status=401, expected_code=401, message_contains="invalid credentials")
    assert body["data"] is None


def test_未携带token访问受保护接口返回401():
    """不带 token 访问 /api/items 返回 401。"""
    resp = DemoClient().list_items()
    assert_error(resp, expected_status=401, expected_code=401, message_contains="unauthorized")
