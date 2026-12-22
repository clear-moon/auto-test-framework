"""独立 cache / pytest --lf 命令组装。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lib.run_warehouse.rerun import (
    build_pytest_argv,
    run_pytest_lastfailed,
    sanitize_extra_args,
    split_run_ids_and_extra,
    write_rerun_lastfailed,
)


def test_sanitize_strips_lf_and_cache_dir() -> None:
    """透传里的 --lf / --cache-dir 必须剥掉。"""
    assert sanitize_extra_args(
        ["-q", "--lf", "--cache-dir", "x", "--lfnf=all", "--env=test"]
    ) == ["-q", "--env=test"]


def test_split_run_ids_moves_dashed_positionals() -> None:
    """`--` 之后的 -q 不能当成 run_id。"""
    ids, extra = split_run_ids_and_extra(
        ["abc", "-q", "--env=test"],
        ["--", "-vv"],
    )
    assert ids == ["abc"]
    assert extra == ["-q", "--env=test", "-vv"]


def test_write_rerun_lastfailed(tmp_path: Path) -> None:
    """lastfailed JSON 与 pytest cacheprovider 同形。"""
    path = write_rerun_lastfailed(tmp_path, ["a.py::test_x", "b.py::test_y"])
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == {"a.py::test_x": True, "b.py::test_y": True}


def test_build_pytest_argv_injects_env_and_empty_marker(tmp_path: Path) -> None:
    """无透传时注入 --env 与空 -m，覆盖 ini 标记反选。"""
    argv = build_pytest_argv(tmp_path, env="test")
    pytest_at = argv.index("pytest")
    after = argv[pytest_at + 1 :]
    assert "--lf" in after
    assert "--lfnf=none" in after
    assert f"--cache-dir={tmp_path}" in after
    assert "--env=test" in after
    marker_at = after.index("-m")
    assert after[marker_at + 1] == ""


def test_build_pytest_argv_keeps_user_env_and_marker(tmp_path: Path) -> None:
    """透传已有 --env / -m 时不重复注入。"""
    argv = build_pytest_argv(
        tmp_path,
        extra_args=["--env=dev", "-m", "smoke"],
        env="test",
    )
    after = argv[argv.index("pytest") + 1 :]
    assert "--env=test" not in after
    assert "--env=dev" in after
    assert after.count("-m") == 1
    assert after[after.index("-m") + 1] == "smoke"


def test_run_pytest_lastfailed_empty_raises() -> None:
    """名单空则不调 pytest。"""
    with pytest.raises(ValueError, match="没有可复跑"):
        run_pytest_lastfailed([])


def test_run_pytest_lastfailed_calls_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    """写入临时 cache 后调用 pytest，返回码原样传出。"""
    seen: dict[str, object] = {}

    def fake_run(argv: list[str], cwd: str | None = None):
        seen["argv"] = argv
        seen["cwd"] = cwd

        class _Result:
            returncode = 7

        return _Result()

    monkeypatch.setattr("lib.run_warehouse.rerun.subprocess.run", fake_run)
    code = run_pytest_lastfailed(["t.py::test_x"], extra_args=["-q"], env="test")
    assert code == 7
    argv = seen["argv"]
    assert isinstance(argv, list)
    assert "--lf" in argv
    assert "-q" in argv
    assert "--env=test" in argv
    assert seen["cwd"]
