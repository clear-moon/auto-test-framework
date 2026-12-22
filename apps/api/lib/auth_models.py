"""UserInfo 基础模型：yaml token 免登时使用的通用结构。

业务线可定义自己的 UserInfo（字段扩展），只要满足 `model_dump_json` / `model_validate_json`
接口即可被共享登录逻辑与 runner 预登录复用。
"""

from __future__ import annotations

from pydantic import BaseModel


class BaseUserInfo(BaseModel):
    """通用用户信息模型。"""

    token: str
    refresh_token: str | None = None
    phone: str = ""
    user_id: str = "yaml-token"
    nickname: str | None = None
    password: str = ""
