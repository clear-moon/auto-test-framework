"""runner 测试文件清单：写入、注入 pytest args、命令行不再拼接路径。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from lib.path import BASE_DIR
from runner.executor import _build_pytest_cmd
from runner.filelist import (
    FILELIST_ENV,
    FILELIST_PLUGIN,
    inject_filelist_args,
    read_filelist,
    shard_filelist_path,
    should_ignore_collect,
    write_filelist,
)


def test_write_and_read_filelist_roundtrip(tmp_path: Path) -> None:
    """清单按行写入绝对路径，读回顺序不变。"""
    foo = tmp_path / "test_foo.py"
    bar = tmp_path / "test_bar.py"
    foo.write_text("#", encoding="utf-8")
    bar.write_text("#", encoding="utf-8")
    dest = tmp_path / "files.txt"
    write_filelist([foo, bar], dest)
    assert read_filelist(dest) == [foo.resolve(), bar.resolve()]


def test_inject_filelist_prepends_paths(tmp_path: Path) -> None:
    """设置 AUTO_TEST_FILELIST 后，路径插到 pytest args 开头。"""
    sample = tmp_path / "test_one.py"
    sample.write_text("#", encoding="utf-8")
    listing = write_filelist([sample], tmp_path / "files.txt")
    args = ["--tb=no", "-q"]
    inject_filelist_args(args, env={FILELIST_ENV: str(listing)})
    assert args[0] == str(sample.resolve())
    assert args[-2:] == ["--tb=no", "-q"]


def test_inject_skips_when_env_unset() -> None:
    """未设置环境变量时不改 args。"""
    args = ["--tb=no"]
    inject_filelist_args(args, env={})
    assert args == ["--tb=no"]


def test_inject_missing_filelist_raises(tmp_path: Path) -> None:
    """清单路径不存在时失败，避免回落到 testpaths 全量收集。"""
    args: list[str] = []
    with pytest.raises(FileNotFoundError):
        inject_filelist_args(
            args,
            env={FILELIST_ENV: str(tmp_path / "missing.txt")},
        )


def test_inject_empty_filelist_raises(tmp_path: Path) -> None:
    """清单为空时失败，避免误跑 pytest.ini 的 testpaths。"""
    listing = tmp_path / "empty.txt"
    listing.write_text("", encoding="utf-8")
    args: list[str] = []
    with pytest.raises(ValueError):
        inject_filelist_args(args, env={FILELIST_ENV: str(listing)})


def test_should_ignore_collect_keeps_allowed_and_ancestors(tmp_path: Path) -> None:
    """清单内文件及其祖先目录不忽略，其它路径忽略。"""
    allowed_file = (tmp_path / "keep" / "test_keep.py").resolve()
    allowed = {allowed_file}
    assert should_ignore_collect(allowed_file, allowed) is False
    assert should_ignore_collect(tmp_path / "keep", allowed) is False
    assert should_ignore_collect(tmp_path / "other" / "test_skip.py", allowed) is True
    assert should_ignore_collect(tmp_path, None) is None


def test_pytest_cmd_length_independent_of_file_count() -> None:
    """分片命令行不含测试文件路径，文件再多也不撑长 argv。"""
    short = _build_pytest_cmd(
        allure_dir=Path(".artifacts/api/report/allure/parallel-results/gw0"),
        cache_dir=Path(".artifacts/api/report/allure/parallel-results/_pytest-cache/gw0"),
        extra_args=["--env=test"],
    )
    assert FILELIST_PLUGIN in short
    assert all(not item.endswith(".py") for item in short)
    joined = subprocess.list2cmdline(short)
    assert len(joined) < 4000


def test_shard_filelist_path_is_under_parallel_root() -> None:
    """清单落在并行结果根下的 _filelists，不进 Allure gw* 目录。"""
    path = shard_filelist_path("gw3", ".artifacts/api/report/allure/parallel-results")
    assert path == Path(".artifacts/api/report/allure/parallel-results/_filelists/gw3.txt")


def test_pytest_collects_only_filelist_paths(tmp_path: Path) -> None:
    """真实 pytest -p 插件只收集清单内文件，不走 testpaths 全量。"""
    sample = tmp_path / "test_filelist_probe.py"
    sample.write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    listing = write_filelist([sample], tmp_path / "files.txt")
    ini = tmp_path / "pytest.ini"
    ini.write_text("[pytest]\n", encoding="utf-8")
    env = os.environ.copy()
    env[FILELIST_ENV] = str(listing)
    env["PYTHONPATH"] = str(BASE_DIR) + os.pathsep + env.get("PYTHONPATH", "")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-p",
            FILELIST_PLUGIN,
            "-c",
            str(ini),
            "--rootdir",
            str(tmp_path),
            "--tb=no",
            "-q",
        ],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "test_filelist_probe.py" in output
    assert "collected 1 item" in output or "1 test collected" in output
