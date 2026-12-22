"""pytest 插件：会话结束后自动归档本次 Allure 报告。

行为
----
1. 在 ``pytest_unconfigure`` 阶段执行——此时 allure-pytest 已写完结果文件、
   run_warehouse 插件已完成跑次收尾（finalize），两者都落盘。
2. 调用独立测试平台 ``apps/test_platform``：
   同步复制 allure-results（避免下一轮 ``--clean-alluredir`` 冲掉），
   ``allure generate`` 放到后台，不堵住 pytest 收尾。
3. 以下情况跳过，不打扰跑测：
   - ``--collect-only``（不产生用例结果）
   - 并行分片（``AUTO_TEST_WORKER_ID`` 存在，分片结果由 runner 汇总）
   - 环境变量 ``AUTO_TEST_NO_ARCHIVE=1``
4. 复制成功、匹配失败、无结果、generate 失败都会打印一行，不再静默。
5. 归档失败只打印警告，绝不改变 pytest 退出码。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

# 仓库根：apps/api/lib/report_archive/plugin.py -> 上溯 5 层
REPO_ROOT = Path(__file__).resolve().parents[4]

# 独立测试平台应用目录
PLATFORM_ROOT = REPO_ROOT / "apps" / "test_platform"


def _archive_command() -> list[str]:
    return [sys.executable, "-m", "test_platform", "archive", "--latest", "--detach"]

# 归档子进程超时（秒）：只覆盖复制 results，generate 已 detach
ARCHIVE_TIMEOUT = 120


def pytest_unconfigure(config) -> None:
    """会话完全收尾后自动归档本次 Allure 报告。

    参数：
        config: pytest 配置对象，用于判断是否为 collect-only 会话。
    """
    if getattr(config.option, "collectonly", False):
        return
    if os.environ.get("AUTO_TEST_NO_ARCHIVE"):
        return
    if (os.environ.get("AUTO_TEST_WORKER_ID") or "").strip():
        return
    if not PLATFORM_ROOT.is_dir():
        print(f"[report-archive] 跳过：找不到 {PLATFORM_ROOT}", file=sys.stderr)
        return

    try:
        proc = subprocess.run(
            _archive_command(),
            cwd=str(PLATFORM_ROOT),
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=ARCHIVE_TIMEOUT,
        )
    except Exception as exc:
        print(f"[report-archive] 自动归档异常：{exc}", file=sys.stderr)
        return

    detail = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip().splitlines()
    last = detail[-1] if detail else "无输出"
    if proc.returncode == 0:
        print(f"[report-archive] {last}", flush=True)
        return
    if proc.returncode == 2:
        print(f"[report-archive] 跳过：无 allure-results（{last}）", flush=True)
        return
    if proc.returncode == 1:
        print(f"[report-archive] 跳过：未能匹配跑次（{last}）", file=sys.stderr)
        return
    print(
        f"[report-archive] 自动归档失败(exit={proc.returncode})：{last}",
        file=sys.stderr,
    )
