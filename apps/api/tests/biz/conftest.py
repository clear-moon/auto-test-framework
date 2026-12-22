"""业务测试公共 helper：并行共享登录信息读取与通用登录封装。

业务线自己的登录 fixture 写在 `tests/biz/<biz>/conftest.py`，本模块不硬编码业务线。
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.biz.login_registry import (
    AccountNotConfiguredError,
    enable_yaml_token_env,
    login_biz,
    login_biz_with,
)


def load_shared_user_info(biz_key: str, user_info_model, env_name: str | None = None):
    """加载并行运行时主进程预登录写入的共享 UserInfo。

    Args:
        biz_key: 业务线标识
        user_info_model: UserInfo 模型类（需支持 `model_validate_json`）
        env_name: 共享文件环境变量名；缺省为 `AUTO_TEST_SHARED_USER_INFO_<BIZ>`。

    Returns:
        UserInfo 实例；无环境变量时返回 None（表示串行运行，走正常登录）。
    """
    env_name = env_name or f"AUTO_TEST_SHARED_USER_INFO_{biz_key.upper()}"
    shared_path = (os.environ.get(env_name) or "").strip()
    if not shared_path:
        return None
    path = Path(shared_path)
    if not path.is_file():
        pytest.fail(f"并行共享登录文件不存在: {path}")
    try:
        return user_info_model.model_validate_json(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"读取并行共享登录信息失败: {exc}")


def login_or_skip(biz_key: str, user_info_model):
    """优先复用共享登录信息；否则用配置中的账号登录，未配置则 skip。"""
    shared = load_shared_user_info(biz_key, user_info_model)
    if shared is not None:
        return shared
    try:
        return login_biz(biz_key)
    except AccountNotConfiguredError as exc:
        pytest.skip(f"{exc}，跳过登录用例")
    except ValueError as exc:
        pytest.fail(f"{biz_key} 登录失败: {exc}")


__all__ = [
    "AccountNotConfiguredError",
    "enable_yaml_token_env",
    "load_shared_user_info",
    "login_biz",
    "login_biz_with",
    "login_or_skip",
]
