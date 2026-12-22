"""runner 分片 lastfailed 合并。"""

from __future__ import annotations

from pathlib import Path

from runner.cache import merge_shard_lastfailed, read_lastfailed, write_lastfailed


def test_merge_shard_lastfailed_unions_and_overwrites_dest(tmp_path: Path) -> None:
    """各分片 lastfailed 求并集后覆盖目标 cache，丢弃目标里本轮未出现的旧失败。"""
    gw0 = tmp_path / "gw0"
    gw1 = tmp_path / "gw1"
    gw2 = tmp_path / "gw2"
    dest = tmp_path / "dest"
    write_lastfailed(
        gw0,
        {"tests/a.py::test_fail": True, "tests/a.py::test_also": True},
    )
    write_lastfailed(gw1, {"tests/b.py::test_fail": True})
    write_lastfailed(dest, {"tests/old.py::test_stale": True})

    merged = merge_shard_lastfailed([gw0, gw1, gw2], dest)

    assert merged == {
        "tests/a.py::test_fail": True,
        "tests/a.py::test_also": True,
        "tests/b.py::test_fail": True,
    }
    assert read_lastfailed(dest) == merged
    assert "tests/old.py::test_stale" not in merged
