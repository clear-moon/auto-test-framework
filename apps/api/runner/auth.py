"""并行运行预登录：主进程按凭据去重登录，子进程共享 token，避免同账号互踢。

各业务线登录统一经 login_registry 动态发现（见 tests/biz/<biz>/services/auth_service.py），
同账号同密码应得同一 token，故主身份与第二身份都按 (account, password) 分组，
每组只登录一次，组内各 biz 共享同一份 UserInfo。
"""

from __future__ import annotations

import configparser
import os
from collections.abc import Callable, Sequence
from pathlib import Path

from lib.config.config_settings import cm
from lib.path import ALLURE_PARALLEL_RESULTS_DIR, BASE_DIR
from tests.biz.login_registry import (
    YAML_TOKEN_ENV,
    is_token_only_biz,
    login_biz,
    login_biz_with,
    supported_biz_keys,
    use_yaml_token_enabled,
)

# 命令行免登开关：runner 自身参数或透传给 pytest 的参数中出现该 flag 即视为打开
USE_YAML_TOKEN_FLAG = "--use-yaml-token"


def shared_user_info_env_name(biz_key: str) -> str:
    """生成 biz 对应的共享登录环境变量名，如 AUTO_TEST_SHARED_USER_INFO_DEMO。"""
    return f"AUTO_TEST_SHARED_USER_INFO_{biz_key.upper()}"


def shared_no_permission_env_name(biz_key: str) -> str:
    """生成 biz 对应的共享第二身份（无权限账号）环境变量名。"""
    return f"AUTO_TEST_SHARED_NO_PERMISSION_USER_INFO_{biz_key.upper()}"


def group_by_credentials(
    biz_keys: Sequence[str],
    get_credentials: Callable[[str], tuple[str, str] | None],
) -> dict[tuple[str, str], list[str]]:
    """
    按 (account, password) 把 biz 分组；未配置（None）的 biz 跳过。

    Args:
        biz_keys: 业务线列表（保持传入顺序）
        get_credentials: 取某 biz 凭据的回调；未配置返回 None

    Returns:
        {凭据: [biz_key, ...]}，组顺序按首次出现稳定
    """
    groups: dict[tuple[str, str], list[str]] = {}
    for biz_key in biz_keys:
        credentials = get_credentials(biz_key)
        if credentials is None:
            continue
        groups.setdefault(credentials, []).append(biz_key)
    return groups


def _find_env_in_args(args: list[str]) -> str | None:
    """从参数列表中提取 --env 的值（支持 --env=X 与 --env X 两种写法）。"""
    for index, arg in enumerate(args):
        if arg.startswith("--env="):
            return arg.split("=", 1)[1].strip() or None
        if arg == "--env" and index + 1 < len(args):
            return args[index + 1].strip() or None
    return None


def _env_from_pytest_ini() -> str | None:
    """读取 pytest.ini addopts 中配置的默认 --env（无则返回 None）。

    仅覆盖本项目约定的 pytest.ini 单一入口；若日后再引入 pyproject/setup.cfg
    的 pytest 配置，需要同步扩展此函数。
    """
    ini_path = Path(BASE_DIR) / "pytest.ini"
    if not ini_path.is_file():
        return None
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(ini_path, encoding="utf-8-sig")
    except configparser.Error:
        return None
    raw = parser.get("pytest", "addopts", fallback="")
    # 与 pytest 一致：整行注释（含缩进后以 ; 或 # 开头）不参与取值
    lines = [
        line
        for line in raw.splitlines()
        if not line.strip().startswith((";", "#"))
    ]
    return _find_env_in_args(" ".join(lines).split())


def resolve_env_name(extra_args: list[str] | None = None, cli_env: str | None = None) -> str:
    """
    解析并行运行的统一环境名，优先级与子进程 pytest 的参数覆盖规则保持一致：

    runner --env > 透传 pytest 参数中的 --env > pytest.ini addopts > 兜底 local。

    Args:
        extra_args: 透传给 pytest 的额外参数
        cli_env: runner 自身的 --env 参数值

    Returns:
        环境名
    """
    return (
        (cli_env or "").strip()
        or _find_env_in_args(list(extra_args or []))
        or _env_from_pytest_ini()
        or "local"
    )


def strip_env_args(extra_args: list[str]) -> list[str]:
    """剔除参数列表中的 --env 相关项，供 runner 统一强制注入使用。"""
    stripped: list[str] = []
    skip_next = False
    for arg in extra_args:
        if skip_next:
            skip_next = False
            continue
        if arg == "--env":
            skip_next = True
            continue
        if arg.startswith("--env="):
            continue
        stripped.append(arg)
    return stripped


def detect_use_yaml_token(extra_args: list[str] | None = None, cli_flag: bool = False) -> bool:
    """
    判断本次并行运行是否开启 yaml access_token 免登。

    runner 自身的 --use-yaml-token 或透传给 pytest 的参数里出现该 flag，都算打开；
    带值的写法（--use-yaml-token=xxx）一并识别，避免用户写法差异导致静默失效。

    Args:
        extra_args: 透传给 pytest 的额外参数
        cli_flag: runner 自身 --use-yaml-token 的值

    Returns:
        是否开启免登
    """
    if cli_flag:
        return True
    for arg in extra_args or []:
        if arg == USE_YAML_TOKEN_FLAG or arg.startswith(f"{USE_YAML_TOKEN_FLAG}="):
            return True
    return False


def strip_use_yaml_token_args(extra_args: list[str]) -> list[str]:
    """剔除参数列表中的 --use-yaml-token 相关项，供 runner 统一强制注入无值 flag。"""
    return [
        arg
        for arg in extra_args
        if arg != USE_YAML_TOKEN_FLAG and not arg.startswith(f"{USE_YAML_TOKEN_FLAG}=")
    ]


def detect_biz_keys(roots: Path | Sequence[Path]) -> list[str]:
    """
    按测试路径命中需要预登录的 biz（路径段与注册表取交集）。

    Args:
        roots: 测试根目录，或多个根目录

    Returns:
        命中的 biz_key 列表（按注册表顺序）
    """
    items = [roots] if isinstance(roots, Path) else list(roots)
    parts: set[str] = set()
    for item in items:
        parts.update(Path(item).resolve().parts)
    return [biz_key for biz_key in supported_biz_keys() if biz_key in parts]


def _write_shared_user(target_dir: Path, biz_key: str, user_info) -> Path:
    """把 UserInfo 写成 biz 对应的共享 JSON，返回路径。"""
    target = target_dir / f".shared_{biz_key}_user.json"
    target.write_text(user_info.model_dump_json(indent=2), encoding="utf-8")
    return target


def prepare_shared_logins(
    biz_keys: list[str],
    *,
    env_name: str,
    output_dir: Path | None = None,
) -> dict[str, str]:
    """
    主进程为各 biz 预登录，将 UserInfo 写入 JSON，并组装子进程环境变量。

    主身份：账号密码模式下按 (account, password) 去重，同凭据只登一次、组内共享
    （四 biz 登录委托同一用户中心流程，同凭据必同 token）；免登模式各 biz 用
    自己的 yaml access_token 组 UserInfo，不发登录 HTTP。
    第二身份（无权限账号）：始终按凭据去重真实登录并共享；未配置的 biz 跳过，
    由 conftest fixture 自行 skip。

    Args:
        biz_keys: 需要预登录的 biz 列表（通常来自 detect_biz_keys）
        env_name: 运行环境（local/test/...）
        output_dir: 共享文件目录；默认 parallel-results/

    Returns:
        {环境变量名: 共享 JSON 路径}，供子进程 env 注入；开启免登时额外带上
        AUTO_TEST_USE_YAML_TOKEN=1

    Raises:
        ValueError: 任一 biz 主账号未配置或登录失败
    """
    from dotenv import load_dotenv

    from lib.config.config_exceptions import ConfigError

    dotenv_path = os.path.join(BASE_DIR, "tests", "biz", ".env")
    load_dotenv(dotenv_path)
    # 调用方（runner 主进程的环境预检）可能已初始化过配置，重复初始化会打无意义警告
    try:
        cm.get_current_env()
    except ConfigError:
        cm.initialize(env=env_name)

    target_dir = output_dir or Path(ALLURE_PARALLEL_RESULTS_DIR)
    target_dir.mkdir(parents=True, exist_ok=True)

    def _credentials(biz_key: str, prefix: str) -> tuple[str, str] | None:
        biz_cm = getattr(cm, biz_key)
        account = str(biz_cm.get_env(f"account_config.{prefix}account", "") or "").strip()
        password = str(
            biz_cm.get_env(f"account_config.{prefix}password", "") or ""
        ).strip()
        if not account or not password:
            return None
        return (account, password)

    env: dict[str, str] = {}
    yaml_mode = use_yaml_token_enabled()
    token_only = [biz_key for biz_key in biz_keys if is_token_only_biz(biz_key)]
    password_bizs = [biz_key for biz_key in biz_keys if not is_token_only_biz(biz_key)]

    for biz_key in token_only:
        user_info = login_biz(biz_key)
        env[shared_user_info_env_name(biz_key)] = str(
            _write_shared_user(target_dir, biz_key, user_info)
        )

    if yaml_mode:
        for biz_key in password_bizs:
            user_info = login_biz(biz_key)
            env[shared_user_info_env_name(biz_key)] = str(
                _write_shared_user(target_dir, biz_key, user_info)
            )
    elif password_bizs:
        missing = [
            biz_key for biz_key in password_bizs if _credentials(biz_key, "") is None
        ]
        if missing:
            raise ValueError(f"account_config 未配置 account/password: {missing}")
        groups = group_by_credentials(password_bizs, lambda biz: _credentials(biz, ""))
        for (account, password), members in groups.items():
            user_info = login_biz_with(members[0], account, password)
            for biz_key in members:
                env[shared_user_info_env_name(biz_key)] = str(
                    _write_shared_user(target_dir, biz_key, user_info)
                )

    # 第二身份：免登模式下也真实登录一次共享，避免各分片自行登录互踢
    np_groups = group_by_credentials(
        password_bizs, lambda biz: _credentials(biz, "no_permission_")
    )
    for (account, password), members in np_groups.items():
        user_info = login_biz_with(members[0], account, password)
        for biz_key in members:
            target = target_dir / f".shared_{biz_key}_no_permission_user.json"
            target.write_text(user_info.model_dump_json(indent=2), encoding="utf-8")
            env[shared_no_permission_env_name(biz_key)] = str(target)

    # 子进程 conftest 用此变量校验「执行环境 == 预登录环境」，防止 token 环境错配
    env["AUTO_TEST_PARALLEL_ENV"] = env_name
    # 免登开关显式下发给分片，避免只依赖主进程环境继承
    if yaml_mode:
        env[YAML_TOKEN_ENV] = "1"
    return env
