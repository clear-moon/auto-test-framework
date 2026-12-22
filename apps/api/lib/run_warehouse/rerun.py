"""按历史跑次组装独立 cache，调用 pytest --lf 复跑失败用例。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from lib.path import BASE_DIR

_LF_EXACT = {"--lf", "--last-failed", "--ff", "--failed-first"}
_LF_VALUE_FLAGS = {"--lfnf", "--last-failed-no-failures", "--cache-dir"}


def sanitize_extra_args(extra_args: Sequence[str]) -> list[str]:
    """去掉会干扰独立 cache / --lf 的透传参数。"""
    out: list[str] = []
    skip_next = False
    for arg in extra_args:
        if skip_next:
            skip_next = False
            continue
        if arg in _LF_VALUE_FLAGS:
            skip_next = True
            continue
        if any(arg.startswith(f"{flag}=") for flag in _LF_VALUE_FLAGS):
            continue
        if arg in _LF_EXACT:
            continue
        out.append(arg)
    return out


def split_run_ids_and_extra(
    run_ids: Sequence[str],
    ctx_args: Sequence[str] = (),
) -> tuple[list[str], list[str]]:
    """
    把 CLI 位置参数拆成跑次 id 与 pytest 透传。

    以 `-` 开头的位置参数（含 `--` 之后的 `-q`）不当成 run_id，
    避免与可变数量 Argument 抢参数。
    """
    ids: list[str] = []
    extra: list[str] = []
    for item in run_ids:
        stripped = str(item).strip()
        if not stripped or stripped == "--":
            continue
        if stripped.startswith("-"):
            extra.append(stripped)
        else:
            ids.append(stripped)
    for item in ctx_args:
        if item != "--":
            extra.append(item)
    return ids, extra


def extra_has_option(extra_args: Sequence[str], *names: str) -> bool:
    """判断透传参数里是否已有指定选项。"""
    for arg in extra_args:
        for name in names:
            if arg == name or arg.startswith(f"{name}="):
                return True
    return False


def write_rerun_lastfailed(cache_dir: Path, nodeids: Sequence[str]) -> Path:
    """把失败 nodeid 写成 pytest cacheprovider 可识别的 lastfailed。"""
    path = cache_dir / "v" / "cache" / "lastfailed"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {nodeid: True for nodeid in nodeids}
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def build_pytest_argv(
    cache_dir: Path,
    extra_args: Sequence[str] = (),
    env: str | None = None,
) -> list[str]:
    """
    组装 pytest 命令：独立 cache + --lf，不污染默认 .pytest_cache。

    默认传空 -m 覆盖 ini 里的标记反选，避免导出等失败用例被挡掉；
    透传里已有 -m / --env 时不再注入。
    """
    extra = sanitize_extra_args(extra_args)
    argv = [
        sys.executable,
        "-m",
        "pytest",
        f"--cache-dir={cache_dir}",
        "--lf",
        "--lfnf=none",
    ]
    if env and not extra_has_option(extra, "--env"):
        argv.append(f"--env={env}")
    if not extra_has_option(extra, "-m"):
        argv.extend(["-m", ""])
    argv.extend(extra)
    return argv


def run_pytest_lastfailed(
    nodeids: Sequence[str],
    *,
    extra_args: Sequence[str] = (),
    env: str | None = None,
) -> int:
    """在临时 cache-dir 写入 lastfailed 并调用 pytest --lf。"""
    if not nodeids:
        raise ValueError("没有可复跑的失败用例")
    with tempfile.TemporaryDirectory(
        prefix="warehouse-rerun-",
        ignore_cleanup_errors=True,
    ) as tmp:
        cache_dir = Path(tmp)
        write_rerun_lastfailed(cache_dir, nodeids)
        argv = build_pytest_argv(cache_dir, extra_args, env)
        completed = subprocess.run(argv, cwd=BASE_DIR)
        return int(completed.returncode)
