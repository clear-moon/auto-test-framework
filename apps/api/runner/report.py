"""并行运行 Allure 报告收口。"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from lib.path import ALLURE_AGENT_OUTPUT_DIR, ALLURE_HTML_DIR
from lib.reporting.allure_cli import (
    AllureCliError,
    generate_from_results,
    inspect_from_results,
)


def _open_report(report_dir: Path) -> None:
    """用系统默认浏览器打开 Allure 报告 index.html。"""
    index = report_dir / "index.html"
    if not index.is_file():
        print(f"[runner] 报告文件不存在，跳过打开: {index}", flush=True)
        return
    path_str = str(index)
    try:
        if sys.platform == "win32":
            os.startfile(path_str)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.run(["open", path_str], check=False)
        else:
            subprocess.run(["xdg-open", path_str], check=False)
    except OSError as exc:
        print(f"[runner] 打开报告失败: {exc}", flush=True)


def generate_parallel_report(
    result_dirs: list[Path],
    *,
    output_dir: Path | None = None,
    open_report: bool = False,
) -> bool:
    """
    清理旧报告后，对多分片 Allure 结果目录执行 allure generate。

    Args:
        result_dirs: 各分片 alluredir 路径列表
        output_dir: HTML 输出目录；默认 ALLURE_HTML_DIR
        open_report: 生成成功后是否打开 index.html

    Returns:
        是否生成成功
    """
    existing = [path for path in result_dirs if path.is_dir()]
    if not existing:
        print("[runner] 无可用的 Allure 分片结果目录，跳过报告生成", flush=True)
        return False

    has_results = any(list(path.rglob("*-result.json")) for path in existing)
    if not has_results:
        print("[runner] 分片结果目录中无 *-result.json，跳过报告生成", flush=True)
        return False

    report_dir = Path(output_dir or ALLURE_HTML_DIR)
    if report_dir.exists():
        shutil.rmtree(report_dir, ignore_errors=True)

    print(f"[runner] 生成报告: allure generate {' '.join(str(p) for p in existing)}", flush=True)
    try:
        result = generate_from_results(existing, output_dir=report_dir)
    except AllureCliError as exc:
        print(f"[runner] Allure CLI 不可用: {exc}", flush=True)
        return False
    if result.returncode != 0:
        print("[runner] Allure 报告生成失败", flush=True)
        if result.stdout:
            print(result.stdout, flush=True)
        if result.stderr:
            print(result.stderr, flush=True)
        return False

    print(f"[runner] Allure 报告已生成: {report_dir / 'index.html'}", flush=True)
    _inspect_agent_output(existing)
    if open_report:
        _open_report(report_dir)
    return True


def _inspect_agent_output(result_dirs: list[Path]) -> None:
    """生成 Agent Mode 产物；失败只告警，不挡 HTML 报告。"""
    try:
        result = inspect_from_results(result_dirs)
    except AllureCliError as exc:
        print(f"[runner] Allure agent inspect 跳过: {exc}", flush=True)
        return
    if result.returncode != 0:
        print("[runner] Allure agent inspect 失败", flush=True)
        if result.stdout:
            print(result.stdout, flush=True)
        if result.stderr:
            print(result.stderr, flush=True)
        return
    print(f"[runner] Agent Mode 产物: {ALLURE_AGENT_OUTPUT_DIR}", flush=True)
