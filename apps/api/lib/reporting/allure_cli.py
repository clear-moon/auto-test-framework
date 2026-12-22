"""全局 Allure 3 CLI 封装（PATH 上的 `allure` 命令）。"""

from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from lib.path import ALLURE_AGENT_OUTPUT_DIR, ALLURERC_PATH, BASE_DIR

_MIN_AGENT = (3, 12, 0)


class AllureCliError(RuntimeError):
    """找不到可用的 Allure CLI，或版本过低。"""


def resolve_allure_bin() -> str:
    """
    解析 PATH 上的 allure 可执行文件。

    Returns:
        全局 allure 路径

    Raises:
        AllureCliError: PATH 中没有 allure
    """
    found = shutil.which("allure")
    if found:
        return found
    raise AllureCliError(
        "未找到 Allure CLI。请执行 npm install -g allure，并确认 allure --version >= 3.12。"
    )


def parse_allure_version(raw: str) -> tuple[int, int, int] | None:
    """从 `allure --version` 文本解析主.次.补丁。"""
    for token in raw.replace(",", " ").split():
        parts = token.strip().split(".")
        if len(parts) >= 2 and all(p.isdigit() for p in parts[:3]):
            nums = [int(p) for p in parts[:3]]
            while len(nums) < 3:
                nums.append(0)
            return nums[0], nums[1], nums[2]
    return None


def require_allure_bin(*, min_version: tuple[int, int, int] = _MIN_AGENT) -> str:
    """解析 CLI 并校验最低版本（Agent Mode 需要 3.12+）。"""
    bin_path = resolve_allure_bin()
    result = _run_cmd([bin_path, "--version"])
    text = (result.stdout or "") + (result.stderr or "")
    version = parse_allure_version(text)
    if version is None:
        return bin_path
    if version < min_version:
        pretty = ".".join(str(n) for n in version)
        need = ".".join(str(n) for n in min_version)
        raise AllureCliError(
            f"Allure CLI {pretty} 过低（需要 >={need}）。请执行 npm install -g allure。"
        )
    return bin_path


def _run_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    """调用命令；Windows 下 npm 全局脚本需 shell 才能解析。"""
    return subprocess.run(
        cmd if sys.platform != "win32" else subprocess.list2cmdline(cmd),
        cwd=BASE_DIR,
        capture_output=True,
        text=True,
        check=False,
        shell=(sys.platform == "win32"),
    )


def run_allure(args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """
    调用全局 Allure CLI。

    Args:
        args: generate / agent inspect 等子命令参数，不含可执行文件名
    """
    bin_path = require_allure_bin()
    return _run_cmd([bin_path, *args])


def build_generate_args(
    result_dirs: Sequence[Path | str],
    *,
    output_dir: Path | str | None = None,
    config: Path | str | None = None,
) -> list[str]:
    """构造 `allure generate` 参数。"""
    args = ["generate", *[str(path) for path in result_dirs], "--config", str(config or ALLURERC_PATH)]
    if output_dir is not None:
        args.extend(["-o", str(output_dir)])
    return args


def build_inspect_args(
    result_dirs: Sequence[Path | str],
    *,
    output_dir: Path | str | None = None,
) -> list[str]:
    """构造 `allure agent inspect` 参数（--report off，避免覆盖人看的 HTML）。"""
    out = str(output_dir or ALLURE_AGENT_OUTPUT_DIR)
    return [
        "agent",
        "inspect",
        *[str(path) for path in result_dirs],
        "--output",
        out,
        "--report",
        "off",
    ]


def generate_from_results(
    result_dirs: Sequence[Path | str],
    *,
    output_dir: Path | str | None = None,
    config: Path | str | None = None,
) -> subprocess.CompletedProcess[str]:
    """对一个或多个 allure-results 目录执行 generate。"""
    return run_allure(
        build_generate_args(result_dirs, output_dir=output_dir, config=config)
    )


def inspect_from_results(
    result_dirs: Sequence[Path | str],
    *,
    output_dir: Path | str | None = None,
) -> subprocess.CompletedProcess[str]:
    """
    对已有 allure-results 生成 Agent Mode 产物。

    每次先清空输出目录，避免混入上一轮 inspect。
    """
    out = Path(output_dir or ALLURE_AGENT_OUTPUT_DIR)
    if out.exists():
        shutil.rmtree(out, ignore_errors=True)
    return run_allure(build_inspect_args(result_dirs, output_dir=out))
