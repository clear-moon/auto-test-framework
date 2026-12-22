"""pytest 全局入口：命令行参数、配置初始化、日志、Allure 标签与证据钩子。

放在 `apps/api/conftest.py`（而非 `tests/biz/conftest.py`），保证无论跑业务用例
（`tests/biz/...`）还是框架单元测试（`lib/.../tests`、`runner/tests`），
`--env` 等自定义参数都可用。
"""

from __future__ import annotations

import os
from pathlib import Path

import allure
import pytest

from lib.config.config_settings import cm
from lib.log import AutoTestLogger
from lib.log import logger as log

# pytest_runtest_logreport 钩子拿不到 config，configure 时暂存（单进程单会话）
_PLUGIN_CONFIG = None
BASE_DIR = Path(__file__).resolve().parent


def pytest_report_header(config):
    """运行时头部追加环境信息。"""
    info = []
    env: str = getattr(config, "_current_test_env", "unknown")
    env_source: str = getattr(config, "_env_source", "未知来源")
    info.append(f"运行环境: {env}")
    info.append(f"环境来源: {env_source}")
    if config.get_verbosity() > 0:
        info.append("verbosity信息")
    return info


def pytest_configure(config):
    """配置开始：加载 .env、初始化配置管理器与日志级别。"""
    global _PLUGIN_CONFIG
    _PLUGIN_CONFIG = config
    AutoTestLogger.clear_debug_log()
    # debug.log 级别固定 debug（排查 SSOT，不随 --file-level 变动）
    AutoTestLogger.change_debug_file_level("debug")
    log.info("[pytest] 配置开始")

    # 终态结果索引：nodeid → outcome（rerun 场景后到覆盖先到，sessionfinish 汇总）
    config._evidence_results = {}

    from dotenv import load_dotenv

    # 1. 加载 apps/api/.env（可选，不存在也不报错）
    load_dotenv(os.path.join(BASE_DIR, ".env"))

    # 2. 确定测试环境（--env 优先；pytest.ini addopts 提供默认值）
    env_name = config.getoption("--env")
    if not env_name:
        raise pytest.UsageError(
            "未指定测试环境！请通过命令行参数 --env=xxx 指定，"
            "或确保 pytest.ini 中配置了默认环境 (addopts = --env=xxx)。"
        )

    # 2.1 并行运行防错配：runner 主进程预登录环境须与本进程执行环境一致
    parallel_env = (os.environ.get("AUTO_TEST_PARALLEL_ENV") or "").strip()
    if parallel_env and parallel_env != env_name:
        raise pytest.UsageError(
            f"并行预登录环境（{parallel_env}）与用例执行环境（{env_name}）不一致，"
            "请用 runner 的 --env 统一指定环境。"
        )

    # 2.2 命令行免登开关：置位后写入进程环境变量，login_biz 据此走 yaml access_token 免登
    if config.getoption("use_yaml_token"):
        from tests.biz.login_registry import enable_yaml_token_env

        enable_yaml_token_env()
        log.info("已开启 --use-yaml-token 免登（使用当前环境节 access_token）")

    # 2.3 日志级别
    log_level = config.getoption("terminal_level")
    if log_level:
        log.info(f"设置终端日志级别为: {log_level}")
        AutoTestLogger.change_level(log_level)

    file_log_level = config.getoption("file_level")
    if file_log_level:
        log.info(f"设置文件日志级别为: {file_log_level}")
        AutoTestLogger.change_file_level(file_log_level)

    allure_log_level = config.getoption("allure_level")
    if allure_log_level:
        log.info(f"设置Allure日志级别为: {allure_log_level}")
        AutoTestLogger.change_allure_level(allure_log_level)

    # 3. 初始化项目配置（扫描 tests/biz/*/conf 与 tests/shared/conf）
    cm.initialize(env=env_name)

    # 4. 记录来源并缓存到 config
    config._current_test_env = env_name
    config._env_source = f"命令行参数/配置 --env={env_name}"
    log.info(f"当前测试环境: {env_name} (来源: {config._env_source})")


def pytest_sessionstart(session):
    """测试会话开始：只执行一次。"""
    log.info("[pytest] 测试会话开始")


def pytest_runtest_setup(item):
    """每个测试用例开始前绑定证据上下文。"""
    from lib.evidence import bind_test, emit

    bind_test(item.nodeid)
    env = getattr(item.config, "_current_test_env", None)
    emit(
        "PYTEST",
        "start",
        {"nodeid": item.nodeid, "env": env, "display_name": item.name},
        attach=False,
    )


def _report_outcome(report) -> str | None:
    """从 pytest report 提取结果语义（与跑次仓 plugin 口径一致）。"""
    wasxfail = getattr(report, "wasxfail", None)
    if report.failed:
        return "failed"
    if report.skipped:
        return "xfailed" if wasxfail else "skipped"
    if report.passed:
        return "xpassed" if wasxfail else "passed"
    return None


_REPORT_LEVEL_BY_OUTCOME = {
    "failed": "error",
    "error": "error",
    "xfailed": "warning",
    "skipped": "warning",
    "xpassed": "warning",
    "passed": "info",
}


def pytest_runtest_logreport(report):
    """逐阶段结果落日志 [PYTEST] result，并记录终态结果索引。"""
    from lib.evidence import emit

    outcome = _report_outcome(report)
    if outcome is None:
        return

    if report.when == "call":
        pass
    elif report.when == "setup":
        if outcome not in ("failed", "skipped", "xfailed"):
            return
        if outcome == "failed":
            outcome = "error"
    else:
        return

    display_name = report.nodeid.split("::")[-1]
    message = None
    if outcome in ("failed", "error", "xfailed", "xpassed"):
        longrepr = getattr(report, "longrepr", None)
        message = str(longrepr) if longrepr is not None else None

    level = _REPORT_LEVEL_BY_OUTCOME.get(outcome, "info")
    payload = {
        "nodeid": report.nodeid,
        "display_name": display_name,
        "when": report.when,
        "outcome": outcome,
        "duration_seconds": round(report.duration, 3),
    }
    if message:
        payload["message"] = message
    emit("PYTEST", "result", payload, attach=False, level=level)

    config = _PLUGIN_CONFIG
    if config is not None:
        results = getattr(config, "_evidence_results", None)
        if results is not None:
            results[report.nodeid] = outcome


def pytest_runtest_teardown(item):
    """每个测试用例结束后解除证据上下文。"""
    from lib.evidence import unbind_test

    unbind_test()


def _decode_escaped_unicode_for_display(value: str) -> str:
    """仅在字符串包含转义片段时解码，避免正常中文被二次错误转码。"""
    if not any(token in value for token in ("\\u", "\\U", "\\x")):
        return value
    try:
        return value.encode("utf-8").decode("unicode_escape")
    except UnicodeDecodeError:
        return value


def pytest_collection_modifyitems(items):
    """收集完成后修复展示名中的转义中文，并动态补充 Allure feature / epic 标签。

    - feature：`tests/biz/<biz>/testcases/` 下一级目录名（模块名）
    - epic：`tests/biz/<biz>/` 中的 `<biz>` 目录名
    """
    for item in items:
        item.name = _decode_escaped_unicode_for_display(item.name)
        try:
            if hasattr(item, "path"):
                item_path = item.path
            else:
                item_path = Path(str(item.fspath))

            parts = Path(item_path).parts
            if "testcases" in parts:
                tc_idx = parts.index("testcases")
                feature_name = (
                    parts[tc_idx + 1]
                    if tc_idx + 1 < len(parts)
                    else item_path.parent.name
                )
            else:
                feature_name = item_path.parent.name
            item.add_marker(allure.feature(feature_name))

            current_dir = item_path.parent
            biz_key = None
            for _ in range(20):
                if current_dir.parent.name == "biz":
                    biz_key = current_dir.name
                    break
                if current_dir.name == "biz" or current_dir.parent == current_dir:
                    break
                current_dir = current_dir.parent
            if biz_key:
                item.add_marker(allure.epic(biz_key))
        except Exception as exc:  # noqa: BLE001 - 标签失败不得影响用例执行
            log.warning(f"动态添加 Allure 标签失败: {item.nodeid}, 错误: {exc}")


def pytest_sessionfinish(session, exitstatus):
    """测试会话结束：落 summary / failed_list，并清理数据库与 ES 连接。"""
    from lib.evidence import emit

    config = session.config
    results = getattr(config, "_evidence_results", None) or {}
    counts: dict[str, int] = {}
    for outcome in results.values():
        counts[outcome] = counts.get(outcome, 0) + 1
    emit(
        "PYTEST",
        "summary",
        {"exitstatus": str(exitstatus), "total": len(results), "counts": counts},
        attach=False,
    )
    failed_nodeids = [
        nodeid for nodeid, outcome in results.items() if outcome in ("failed", "error")
    ]
    if failed_nodeids:
        emit(
            "PYTEST",
            "failed_list",
            {"count": len(failed_nodeids), "nodeids": failed_nodeids},
            attach=False,
            level="error",
        )

    from lib.database.manager import cleanup_all_db_connections
    from lib.es.manager import cleanup_all_es_connections

    cleanup_all_db_connections()
    cleanup_all_es_connections()
    log.info("[pytest] 测试会话结束")


# ------------------------------------命令行相关------------------------------------
def pytest_addoption(parser, pluginmanager=None):
    """注册项目自定义命令行参数。"""
    parser.addoption("--env", action="store", default=None, help="测试环境（如 local / test / prod）")
    parser.addoption(
        "--use-yaml-token",
        dest="use_yaml_token",
        action="store_true",
        default=False,
        help="用 env_settings.yaml 当前环境节的 access_token 免登（跳过账号密码登录）",
    )

    group = parser.getgroup("lib", "项目基建配置")
    levels = [
        "trace", "debug", "info", "success", "warning", "error", "critical",
        "TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL",
    ]
    group.addoption(
        "--terminal-level",
        dest="terminal_level",
        action="store",
        default="debug",
        help="设置终端日志级别 (trace < debug < info < success < warning < error < critical)",
        choices=levels,
    )
    group.addoption(
        "--file-level",
        dest="file_level",
        action="store",
        default="debug",
        help="设置文件日志级别 (trace < debug < info < success < warning < error < critical)",
        choices=levels,
    )
    group.addoption(
        "--allure-level",
        dest="allure_level",
        action="store",
        default="debug",
        help="设置 Allure 日志级别 (trace < debug < info < success < warning < error < critical)",
        choices=levels,
    )
