"""Demo 业务线登录服务：调用 /api/auth/login 换取 token 并组装 UserInfo。"""

from __future__ import annotations

from tests.biz.demo.api.clients.demo_client import DemoClient
from tests.biz.demo.assertions.response_assertions import assert_success
from tests.biz.demo.models.item import LoginData
from tests.biz.demo.models.user_info import UserInfo


class AuthService:
    """Demo 认证服务。"""

    def login_and_get_info(self, *, account: str, password: str) -> UserInfo:
        """用账号密码登录，成功返回 UserInfo；失败抛 AssertionError（带响应体）。"""
        client = DemoClient()
        resp = client.login(account, password)
        data = assert_success(resp)
        login_data = LoginData.model_validate(data)
        return UserInfo(
            token=login_data.access_token,
            user_id=str(login_data.user.id),
            phone=account,
            password=password,
            nickname=login_data.user.display_name,
            display_name=login_data.user.display_name,
            role=login_data.user.role,
        )

    def get_profile(self, token: str) -> dict:
        """用 token 获取当前登录用户信息。"""
        resp = DemoClient(access_token=token).me()
        return assert_success(resp)


def login(account: str, password: str) -> UserInfo:
    """login_registry 约定入口：账号密码登录。"""
    return AuthService().login_and_get_info(account=account, password=password)


def from_yaml_token(*, token: str, account: str = "", password: str = "") -> UserInfo:
    """login_registry 约定入口：yaml access_token 免登，不发登录请求。"""
    return UserInfo(
        token=token,
        user_id="yaml-token",
        phone=account,
        password=password,
        nickname="Demo User",
    )
