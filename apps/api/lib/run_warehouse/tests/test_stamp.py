"""allure-results 跑次标记读写。"""

from __future__ import annotations

from lib.run_warehouse.stamp import read_run_id, write_run_id


def test_write_and_read_run_id(tmp_path) -> None:
    """写入 .run_id 与 environment.properties 后可读回。"""
    dest = tmp_path / "allure-results"
    path = write_run_id("abc123def", dest)
    assert path.read_text(encoding="utf-8").strip() == "abc123def"
    env = (dest / "environment.properties").read_text(encoding="utf-8")
    assert "run.id=abc123def" in env
    assert read_run_id(dest) == "abc123def"


def test_read_run_id_from_environment_only(tmp_path) -> None:
    """没有 .run_id 时回退 environment.properties。"""
    dest = tmp_path / "allure-results"
    dest.mkdir()
    (dest / "environment.properties").write_text("current_env=beta\nrun.id=from-env\n", encoding="utf-8")
    assert read_run_id(dest) == "from-env"


def test_write_run_id_keeps_other_env_keys(tmp_path) -> None:
    """upsert run.id 时保留其它 environment 行。"""
    dest = tmp_path / "allure-results"
    dest.mkdir()
    (dest / "environment.properties").write_text("current_env=beta\nrun.id=old\n", encoding="utf-8")
    write_run_id("new-id", dest)
    text = (dest / "environment.properties").read_text(encoding="utf-8")
    assert "current_env=beta" in text
    assert "run.id=new-id" in text
    assert "run.id=old" not in text


def test_read_run_id_missing(tmp_path) -> None:
    """目录不存在或没有标记时返回 None。"""
    assert read_run_id(tmp_path / "missing") is None
    dest = tmp_path / "empty"
    dest.mkdir()
    assert read_run_id(dest) is None
