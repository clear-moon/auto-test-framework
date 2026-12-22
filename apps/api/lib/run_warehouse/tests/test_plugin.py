"""pytest 插件测试。"""

from __future__ import annotations

import os
import subprocess
import sys


from lib.path import BASE_DIR
from lib.run_warehouse.plugin import _report_message
from lib.run_warehouse.sidecar import recording_disabled
from lib.run_warehouse.stamp import read_run_id
from lib.run_warehouse.store import list_runs, nonpass_report


def _run_pytest_subprocess(
    test_target: str,
    warehouse_db,
    *,
    extra_env: dict[str, str] | None = None,
) -> int:
    """在子进程跑 pytest；插件由 pyproject pytest11 入口加载，勿再 -p 重复注册。"""
    data_dir = warehouse_db.parent
    env = {
        "AUTO_TEST_WAREHOUSE_DB_PATH": str(warehouse_db),
        "AUTO_TEST_WAREHOUSE_DATA_DIR": str(data_dir),
        "AUTO_TEST_WAREHOUSE_SIDECAR_DIR": str(data_dir / "sidecars"),
        "AUTO_TEST_NO_ARCHIVE": "1",
        "AUTO_TEST_ALLURE_RESULTS_DIR": str(data_dir / "allure-results"),
    }
    if extra_env:
        env.update(extra_env)
    merged = {**os.environ, **env}
    merged.pop("AUTO_TEST_NO_RECORD", None)
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        test_target,
        "--override-ini=addopts=",
    ]
    proc = subprocess.run(
        cmd,
        cwd=BASE_DIR,
        env={**merged},
        capture_output=True,
    )
    return proc.returncode


class _FakeReport:
    """构造 pytest report 替身，供提取原因。"""

    def __init__(
        self,
        *,
        failed: bool = False,
        skipped: bool = False,
        passed: bool = False,
        wasxfail: str | None = None,
        longrepr: object = None,
    ) -> None:
        self.failed = failed
        self.skipped = skipped
        self.passed = passed
        self.wasxfail = wasxfail
        self.longrepr = longrepr


def test_report_message_skip_tuple() -> None:
    """skip 的 (file, line, reason) longrepr 取第三段。"""
    report = _FakeReport(
        skipped=True,
        longrepr=("/tmp/t.py", 3, "Skipped: 环境门禁"),
    )
    assert _report_message(report) == "Skipped: 环境门禁"


def test_report_message_xfail_prefers_wasxfail() -> None:
    """xfail 优先用 wasxfail 原因，而不是异常正文。"""
    report = _FakeReport(
        skipped=True,
        wasxfail="服务端暂未上线",
        longrepr="AssertionError: boom",
    )
    assert _report_message(report) == "服务端暂未上线"


def test_plugin_serial_records_run(warehouse_db, tmp_path) -> None:
    """串行 pytest 在 tests/biz 下应记一条跑次。"""
    test_file = tmp_path / "tests" / "biz" / "demo" / "testcases" / "test_wh.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text(
        """
def test_ok():
    assert True

def test_fail():
    assert False
""",
        encoding="utf-8",
    )
    ret = _run_pytest_subprocess(str(test_file), warehouse_db)
    assert ret != 0
    runs = list_runs(limit=5)
    assert len(runs) == 1
    assert runs[0]["trigger"] == "pytest"
    assert runs[0]["summary"]["tests"] == 2
    assert runs[0]["summary"]["failed"] == 1
    stamped = read_run_id(warehouse_db.parent / "allure-results")
    assert stamped == runs[0]["id"]


def test_plugin_records_skip_and_xfail(warehouse_db, tmp_path) -> None:
    """setup 阶段 skip / xfail 要落仓，并带上原因。"""
    test_file = tmp_path / "tests" / "biz" / "demo" / "testcases" / "test_wh_skip.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text(
        """
import pytest

def test_ok():
    assert True

@pytest.mark.skip(reason="环境门禁")
def test_skip():
    assert True

@pytest.mark.xfail(reason="服务端暂未上线")
def test_xfail():
    assert False
""",
        encoding="utf-8",
    )
    ret = _run_pytest_subprocess(str(test_file), warehouse_db)
    assert ret == 0
    runs = list_runs(limit=5)
    assert len(runs) == 1
    summary = runs[0]["summary"]
    assert summary["passed"] == 1
    assert summary["skipped"] == 1
    assert summary["xfailed"] == 1
    report = nonpass_report(runs[0]["id"])
    by_outcome = {item["outcome"]: item for item in report["items"]}
    assert "环境门禁" in (by_outcome["skipped"]["message"] or "")
    assert "服务端暂未上线" in (by_outcome["xfailed"]["message"] or "")


def test_no_record_skips(monkeypatch) -> None:
    """AUTO_TEST_NO_RECORD 时不记账。"""
    monkeypatch.setenv("AUTO_TEST_NO_RECORD", "1")
    assert recording_disabled()


def test_non_biz_collection_no_run(warehouse_db, tmp_path) -> None:
    """非 tests/biz 收集不建跑次。"""
    test_file = tmp_path / "test_outside.py"
    test_file.write_text("def test_ok(): assert True", encoding="utf-8")
    _run_pytest_subprocess(str(test_file), warehouse_db)
    assert len(list_runs(limit=5)) == 0
