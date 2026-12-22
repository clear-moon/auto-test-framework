# --coding:utf-8--
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from lib.config.config_settings import cm
from lib.log import logger
from lib.path import ALLURE_AGENT_OUTPUT_DIR, ALLURE_HTML_DIR, ALLURE_RESULTS_DIR
from lib.reporting.allure_cli import AllureCliError, generate_from_results, inspect_from_results


def _log_report_message(message: str, level: str = "info") -> None:
    """使用项目日志系统输出报告生成阶段消息。"""
    log_func = getattr(logger, level, logger.info)
    log_func(f"<LibReport> {message}")


def _open_allure_report() -> None:
    """用系统默认浏览器打开单文件 Allure 报告（等价于 Windows 的 Invoke-Item）。

    打开失败仅记录 warning，不中断报告生成主流程。
    """
    report_path = Path(ALLURE_HTML_DIR) / "index.html"
    if not report_path.is_file():
        _log_report_message(f"Allure 报告文件不存在，跳过自动打开: {report_path}", level="warning")
        return

    path_str = str(report_path)
    try:
        if sys.platform == "win32":
            os.startfile(path_str)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.run(["open", path_str], check=False)
        else:
            subprocess.run(["xdg-open", path_str], check=False)
    except OSError as exc:
        _log_report_message(f"自动打开 Allure 报告失败: {exc}", level="warning")


def gen_allure(is_clear: bool = True) -> bool:
    """调用 Allure 3 CLI 将原始结果生成 HTML 报告，并自动打开单文件 index.html。

    输出目录由项目根目录 allurerc.json 的 output 字段统一管理。
    单文件模式下用系统默认程序直接打开，不依赖 allure open 或 generate --open。
    is_clear 参数保留以兼容既有调用方；Allure 3 下不再映射到 CLI 的 clean 语义。
    """
    allure_results_dir = Path(ALLURE_RESULTS_DIR)
    if not allure_results_dir.exists():
        _log_report_message(f"Allure 结果目录不存在，跳过报告生成: {allure_results_dir}", level="warning")
        return False
    if not list(allure_results_dir.rglob("*-result.json")):
        _log_report_message(f"Allure 结果目录中没有用例结果文件，跳过报告生成: {allure_results_dir}", level="warning")
        return False

    try:
        result = generate_from_results([allure_results_dir])
    except AllureCliError as exc:
        _log_report_message(str(exc), level="error")
        return False
    if result.returncode == 0:
        _inspect_agent_output([allure_results_dir])
        _open_allure_report()
        return True

    error_lines = [
        "测试报告收集失败!",
        f"返回码: {result.returncode}",
    ]
    if result.stdout:
        error_lines.append(f"标准输出:\n{result.stdout.strip()}")
    if result.stderr:
        error_lines.append(f"标准错误:\n{result.stderr.strip()}")
    error_lines.extend(
        [
            "请检查:",
            "1. 是否已全局安装 Allure CLI（npm install -g allure）",
            "2. allure --version 是否 >= 3.12",
        ]
    )
    for line in error_lines:
        _log_report_message(line, level="error")
    return False


def _inspect_agent_output(result_dirs: list[Path]) -> None:
    """生成 Agent Mode 产物；失败只记日志。"""
    try:
        result = inspect_from_results(result_dirs)
    except AllureCliError as exc:
        _log_report_message(f"Allure agent inspect 跳过: {exc}", level="warning")
        return
    if result.returncode != 0:
        _log_report_message(
            f"Allure agent inspect 失败: {(result.stderr or result.stdout or '').strip()}",
            level="warning",
        )
        return
    _log_report_message(f"Agent Mode 产物: {ALLURE_AGENT_OUTPUT_DIR}")


def allure_env_prop(pytest_config: Any = None) -> None:
    """向 Allure results 写入运行环境信息。"""
    content = _build_environment_properties(pytest_config)
    if not content:
        return

    os.makedirs(ALLURE_RESULTS_DIR, exist_ok=True)
    env_file = Path(ALLURE_RESULTS_DIR) / "environment.properties"
    with open(env_file, mode="w", encoding="utf-8") as fp:
        fp.write(content)


def _build_environment_properties(pytest_config: Any = None) -> str:
    """构造 Allure environment.properties 的文件内容。"""
    lines = []
    current_env = getattr(pytest_config, "_current_test_env", "") if pytest_config is not None else ""
    env_source = getattr(pytest_config, "_env_source", "") if pytest_config is not None else ""
    if current_env:
        lines.append(f"current_env={current_env}")
    if env_source:
        lines.append(f"env_source={env_source}")

    try:
        for biz_name in cm.list_available_bizs():
            biz_config = cm.get_biz(biz_name)
            api_base_url = biz_config.get_env("api_base_url", default="")
            base_url = biz_config.get_env("base_url", default="")
            if api_base_url:
                lines.append(f"{biz_name}.api_base_url={api_base_url}")
            if base_url:
                lines.append(f"{biz_name}.base_url={base_url}")
    except Exception:
        # 环境信息写入失败不能影响测试报告生成主流程。
        pass

    return "\n".join(lines) + ("\n" if lines else "")
