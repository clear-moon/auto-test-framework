"""Demo 业务线用户信息模型（登录 fixture 与 runner 共享登录共用）。"""

from __future__ import annotations

from lib.auth_models import BaseUserInfo


class UserInfo(BaseUserInfo):
    """在通用 BaseUserInfo 上补充展示名与角色。"""

    display_name: str = "Demo User"
    role: str = "tester"
