"""预检门禁的端到端测试：失败整场中止且不留下跑次记录。"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from lib.path import BASE_DIR

# dev 环境节未配置 api_base_url，预检必然报 CONFIG_MISSING，不依赖网络状态
_FAIL_ENV = "dev"

_SAMPLE = (
    "tests/biz/demo/testcases/条目/test_export_parametrize.py"
)


def _run_pytest(
    target: str, extra: list[str], env_name: str = "test"
) -> subprocess.CompletedProcess:
    """在子进程中跑 pytest，隔离环境参数由调用方给定。

    Args:
        target: 测试目标路径
        extra: 追加给 pytest 的参数
        env_name: pytest --env 值

    Returns:
        子进程结果
    """
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        target,
        "-q",
        "--override-ini=addopts=",
        f"--env={env_name}",
        *extra,
    ]
    return subprocess.run(
        cmd,
        cwd=BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _count_runs(db_path: Path) -> int:
    """统计隔离跑次仓中的记录数。

    Args:
        db_path: SQLite 路径

    Returns:
        记录数；库不存在时返回 0
    """
    if not db_path.exists():
        return 0
    with sqlite3.connect(db_path) as conn:
        return conn.execute("select count(*) from runs").fetchone()[0]


@pytest.fixture()
def isolated_warehouse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """把跑次仓切到临时目录，避免污染真实台账。

    Args:
        tmp_path: pytest 临时目录
        monkeypatch: 环境变量打补丁

    Returns:
        临时 SQLite 路径
    """
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    db_path = data_dir / "platform.db"
    monkeypatch.setenv("AUTO_TEST_WAREHOUSE_DB_PATH", str(db_path))
    monkeypatch.setenv("AUTO_TEST_WAREHOUSE_DATA_DIR", str(data_dir))
    return db_path


def test_preflight_failure_exits_2_without_run_record(isolated_warehouse: Path) -> None:
    """预检失败：退出码 2，一条用例都不跑，跑次仓不新增记录。"""
    before = _count_runs(isolated_warehouse)

    proc = _run_pytest(_SAMPLE, [], env_name=_FAIL_ENV)

    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "预检失败" in proc.stdout
    assert "CONFIG_MISSING" in proc.stdout
    assert "no tests ran" in proc.stdout
    assert _count_runs(isolated_warehouse) == before


def test_skip_preflight_lets_cases_run(isolated_warehouse: Path) -> None:
    """--skip-preflight 生效时不因预检失败而中止。"""
    proc = _run_pytest(_SAMPLE, ["--skip-preflight", "--collect-only"], env_name=_FAIL_ENV)

    # collect-only 不执行用例；只要没被预检打断，退出码就是 0
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "test_导出任务按参数返回文件信息" in proc.stdout


def test_non_biz_targets_skip_preflight(
    isolated_warehouse: Path, tmp_path: Path
) -> None:
    """不在 tests/biz 下的用例不触发预检，也不被阻断（如基建单测）。"""
    test_file = tmp_path / "test_plain.py"
    test_file.write_text(
        """
def test_plain_ok():
    assert True
""",
        encoding="utf-8",
    )
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        str(test_file),
        "-q",
        "--override-ini=addopts=",
    ]
    proc = subprocess.run(
        cmd,
        cwd=BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "1 passed" in proc.stdout
