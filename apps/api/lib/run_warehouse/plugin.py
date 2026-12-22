"""pytest 跑次仓插件：串行直写 SQLite，分片写 JSONL。"""

from __future__ import annotations

import logging
import os
import sys
from typing import Any

from lib.run_warehouse.infer import collection_has_biz_tests, infer_biz_from_nodeids
from lib.run_warehouse.sidecar import append_case_record, recording_disabled
from lib.run_warehouse.stamp import write_run_id
from lib.run_warehouse.store import create_run, finalize_run, upsert_case

logger = logging.getLogger(__name__)

_run_id: str | None = None
_mode: str | None = None  # serial | sidecar


def _env_run_id() -> str | None:
    """从环境变量读取父跑次 id。"""
    return (os.environ.get("AUTO_TEST_RUN_ID") or "").strip() or None


def _env_worker_id() -> str | None:
    """从环境变量读取分片 id。"""
    return (os.environ.get("AUTO_TEST_WORKER_ID") or "").strip() or None


def _report_outcome(report: Any) -> str | None:
    """从 pytest report 提取 outcome。"""
    wasxfail = getattr(report, "wasxfail", None)
    if report.failed:
        return "failed"
    if report.skipped:
        if wasxfail:
            return "xfailed"
        return "skipped"
    if report.passed:
        if wasxfail:
            return "xpassed"
        return "passed"
    return None


def _report_message(report: Any) -> str | None:
    """提取失败 / skip / xfail 原因文本。"""
    wasxfail = getattr(report, "wasxfail", None)
    if report.skipped and wasxfail:
        return str(wasxfail) or None
    if not (report.failed or report.skipped or wasxfail):
        return None
    lr = report.longrepr
    if lr is None:
        return str(wasxfail) if wasxfail else None
    if isinstance(lr, (tuple, list)) and len(lr) >= 3:
        return str(lr[2])
    reason = getattr(lr, "reason", None)
    if reason:
        return str(reason)
    text = str(lr)
    return text or (str(wasxfail) if wasxfail else None)


def pytest_collection_finish(session: Any) -> None:
    """收集结束后决定是否建跑次。"""
    global _run_id, _mode
    if recording_disabled():
        return
    items = session.items
    if not collection_has_biz_tests(items):
        return

    worker_id = _env_worker_id()
    parent_run_id = _env_run_id()

    if worker_id and parent_run_id:
        _run_id = parent_run_id
        _mode = "sidecar"
        return

    if worker_id and not parent_run_id:
        _mode = "serial"
    else:
        _mode = "serial"

    try:
        config = session.config
        env = getattr(config.option, "env", None) or "beta"
        nodeids = [item.nodeid for item in items]
        biz = infer_biz_from_nodeids(nodeids)
        paths = list({str(item.fspath) for item in items if getattr(item, "fspath", None)})
        marker = getattr(config.option, "markexpr", None) or None
        if marker == "":
            marker = None
        run = create_run(
            biz=biz,
            env=env,
            paths=paths or ["tests/biz"],
            trigger=os.environ.get("AUTO_TEST_TRIGGER") or "pytest",
            shard_count=1,
            command=" ".join(sys.argv),
            marker=marker,
        )
        _run_id = run["id"]
        _stamp_run_id(_run_id)
    except Exception as exc:
        logger.warning("跑次仓建跑次失败: %s", exc)
        _run_id = None
        _mode = None


def _stamp_run_id(run_id: str) -> None:
    """把 run_id 写入当前 allure-results，失败只记日志。"""
    try:
        write_run_id(run_id)
    except Exception as exc:
        logger.warning("写入 allure run_id 标记失败: %s", exc)


def pytest_runtest_logreport(report: Any) -> None:
    """记录每条用例结果。"""
    if _run_id is None or _mode is None:
        return
    if report.when == "teardown":
        return

    when = report.when
    outcome = _report_outcome(report)
    if outcome is None and when == "setup" and report.failed:
        outcome = "failed"
    if outcome is None and when == "setup" and hasattr(report, "longrepr") and report.longrepr:
        outcome = "error"
    if outcome is None:
        return

    # call 阶段覆盖 setup；setup 失败 / 错误 / 跳过且无 call 时仍记一行
    if when == "setup" and outcome not in ("failed", "error", "skipped", "xfailed"):
        return

    nodeid = report.nodeid
    duration = getattr(report, "duration", 0.0) or 0.0
    message = _report_message(report)
    worker_id = _env_worker_id()

    try:
        if _mode == "sidecar" and worker_id:
            append_case_record(_run_id, worker_id, nodeid, outcome, duration, message)
        else:
            upsert_case(_run_id, nodeid, outcome, duration, message, worker_id)
    except Exception as exc:
        logger.warning("跑次仓记录用例失败 %s: %s", nodeid, exc)


def pytest_sessionfinish(session: Any, exitstatus: int) -> None:
    """串行会话结束时收尾跑次。"""
    global _run_id, _mode
    if _run_id is None or _mode != "serial":
        _run_id = None
        _mode = None
        return
    try:
        _stamp_run_id(_run_id)
        finalize_run(_run_id, exitstatus)
    except Exception as exc:
        logger.warning("跑次仓收尾失败: %s", exc)
    _run_id = None
    _mode = None
