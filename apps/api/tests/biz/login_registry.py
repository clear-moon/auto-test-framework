"""业务线登录注册表：runner 预登录与业务 conftest 登录 fixture 共用。

设计目标：不硬编码任何业务线名称。
- 默认按约定动态发现 `tests/biz/<biz>/services/auth_service.py` 中的
  `login(account, password)` 与可选的 `from_yaml_token(token, account, password)`；
- 也可在导入期调用 `register_login_provider(...)` 显式注册自定义登录函数；
- 是否仅支持 token 注入由 `env_settings.yaml` 的 `token_only: true` 声明（或注册时指定）。
"""

from __future__ import annotations

import importlib
import os
from typing import Any, Callable

from lib.config.config_settings import cm

# 命令行 --use-yaml-token 对应的进程环境变量名（conftest / runner 主进程写入，子进程继承）
YAML_TOKEN_ENV = "AUTO_TEST_USE_YAML_TOKEN"

# 显式注册的登录函数：biz_key -> (account, password) -> UserInfo
_REGISTRY: dict[str, Callable[..., Any]] = {}
# 仅支持 yaml access_token 注入、不支持账号密码登录的 biz
_TOKEN_ONLY: set[str] = set()


class AccountNotConfiguredError(ValueError):
    """biz 的 account_config 未配置 account/password。"""


def register_login_provider(
    biz_key: str,
    login_fn: Callable[..., Any],
    *,
    from_yaml_token_fn: Callable[..., Any] | None = None,
    token_only: bool = False,
) -> None:
    """显式注册某 biz 的登录实现（可选覆盖约定发现）。

    Args:
        biz_key: 业务线标识
        login_fn: 账号密码登录函数，签名 `(account, password) -> UserInfo`
        from_yaml_token_fn: 可选，用 yaml access_token 构造 UserInfo 的函数，
            签名 `(token, account, password) -> UserInfo`
        token_only: 是否仅支持 token 注入（不支持账号密码登录）
    """
    key = biz_key.lower()
    _REGISTRY[key] = login_fn
    if from_yaml_token_fn is not None:
        _FROM_TOKEN[key] = from_yaml_token_fn
    if token_only:
        _TOKEN_ONLY.add(key)


_FROM_TOKEN: dict[str, Callable[..., Any]] = {}


def _discover(biz_key: str) -> tuple[Callable[..., Any] | None, Callable[..., Any] | None]:
    """按约定从 `tests.biz.<biz>.services.auth_service` 发现登录实现。"""
    key = biz_key.lower()
    module_name = f"tests.biz.{key}.services.auth_service"
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        if exc.name in (module_name, f"tests.biz.{key}.services", f"tests.biz.{key}"):
            return None, None
        raise
    login_fn = getattr(module, "login", None)
    token_fn = getattr(module, "from_yaml_token", None)
    return login_fn, token_fn


def _resolve_login(biz_key: str) -> Callable[..., Any]:
    """取某 biz 的账号密码登录函数；未注册/未发现时抛 KeyError。"""
    key = biz_key.lower()
    if key in _REGISTRY:
        return _REGISTRY[key]
    login_fn, _ = _discover(key)
    if login_fn is None:
        raise KeyError(
            f"biz '{biz_key}' 未找到登录实现：请注册 register_login_provider，"
            f"或在 tests/biz/{key}/services/auth_service.py 提供 login(account, password)"
        )
    return login_fn


def _resolve_from_token(biz_key: str) -> Callable[..., Any] | None:
    """取某 biz 的 yaml token 构造函数；无则返回 None（由调用方用默认模型）。"""
    key = biz_key.lower()
    if key in _FROM_TOKEN:
        return _FROM_TOKEN[key]
    _, token_fn = _discover(key)
    return token_fn


def _biz_config(biz_key: str):
    """读取 biz 配置集。"""
    return cm.get_biz(biz_key.lower())


def supported_biz_keys() -> list[str]:
    """返回所有可登录的 biz_key：自动发现的业务线目录 + 显式注册项（保持稳定顺序）。"""
    keys: list[str] = []
    try:
        for name in cm.list_available_bizs():
            if name != "shared" and name not in keys:
                keys.append(name)
    except Exception:  # noqa: BLE001 - 配置未初始化时退回注册表
        pass
    for key in list(_REGISTRY) + sorted(_TOKEN_ONLY):
        if key not in keys:
            keys.append(key)
    return keys


def is_token_only_biz(biz_key: str) -> bool:
    """该 biz 是否只支持 yaml access_token 注入、没有账号密码登录。"""
    key = biz_key.lower()
    if key in _TOKEN_ONLY:
        return True
    try:
        return bool(_biz_config(key).get_env("token_only", False))
    except Exception:  # noqa: BLE001
        return False


def enable_yaml_token_env() -> None:
    """把命令行 --use-yaml-token 落到当前进程环境变量，供本进程与子进程读取。"""
    os.environ[YAML_TOKEN_ENV] = "1"


def use_yaml_token_enabled() -> bool:
    """进程环境变量 AUTO_TEST_USE_YAML_TOKEN 是否为 1/true。"""
    return (os.environ.get(YAML_TOKEN_ENV) or "").strip().lower() in ("1", "true")


def _default_user_info(token: str, account: str, password: str):
    """默认 UserInfo 模型：优先业务线自定义模型，否则使用 lib 内置基础模型。"""
    from lib.auth_models import BaseUserInfo

    return BaseUserInfo(
        token=token,
        refresh_token=None,
        phone=account,
        user_id="yaml-token",
        nickname=None,
        password=password,
    )


def _login_with_yaml_token(biz_key: str, biz_cm):
    """用当前环境节的 access_token 构造 UserInfo，不发任何登录 HTTP。"""
    token = str(biz_cm.get_env("access_token", "") or "").strip()
    if not token:
        raise ValueError(
            f"{biz_key} 当前环境 access_token 为空，"
            f"请检查 tests/biz/{biz_key}/conf/env_settings.yaml 当前环境节"
        )
    account = str(biz_cm.get_env("account_config.account", "") or "")
    password = str(biz_cm.get_env("account_config.password", "") or "")
    token_fn = _resolve_from_token(biz_key)
    if token_fn is not None:
        return token_fn(token=token, account=account, password=password)
    return _default_user_info(token, account, password)


def login_biz(biz_key: str):
    """读取 cm.<biz> 配置并返回 UserInfo。

    - token-only 业务线：只用当前环境节 `access_token` 构造 UserInfo；
    - 开启 `--use-yaml-token` 时：同样直接用 `access_token` 免登；
    - 否则：读 `account_config.account/password` 走账号密码登录。
    """
    biz_cm = _biz_config(biz_key)
    if is_token_only_biz(biz_key):
        return _login_with_yaml_token(biz_key, biz_cm)
    if use_yaml_token_enabled():
        return _login_with_yaml_token(biz_key, biz_cm)

    account = biz_cm.get_env("account_config.account", "")
    password = biz_cm.get_env("account_config.password", "")
    if not account or not password:
        raise AccountNotConfiguredError(f"{biz_key} account_config 未配置 account/password")
    login_fn = _resolve_login(biz_key)
    return login_fn(account=str(account), password=str(password))


def login_biz_with(biz_key: str, account: str, password: str):
    """用指定账号密码登录（第二身份等场景），不走 yaml token 免登。"""
    if is_token_only_biz(biz_key):
        raise AccountNotConfiguredError(
            f"{biz_key} 当前仅支持 yaml access_token 注入，不支持账号密码登录"
        )
    if not account or not password:
        raise AccountNotConfiguredError(f"{biz_key} 指定账号未配置 account/password")
    login_fn = _resolve_login(biz_key)
    return login_fn(account=account, password=password)
