"""预检范围与声明加载的单元测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from lib.preflight.scope import (
    biz_keys_from_nodeids,
    biz_keys_from_paths,
    load_biz_spec,
    load_specs,
)


def test_biz_keys_from_nodeids_single() -> None:
    """单业务线收集结果只返回一个 biz。"""
    nodeids = [
        "tests/biz/demo/testcases/a/test_x.py::test_one",
        "tests/biz/demo/testcases/b/test_y.py::test_two",
    ]
    assert biz_keys_from_nodeids(nodeids) == ["demo"]


def test_biz_keys_from_nodeids_mixed_keeps_order() -> None:
    """跨项目时按首次出现顺序返回，且不重复。"""
    nodeids = [
        "tests/biz/demo/testcases/a/test_x.py::test_one",
        "tests/biz/demo_a/testcases/b/test_y.py::test_two",
        "tests/biz/demo/testcases/c/test_z.py::test_three",
    ]
    assert biz_keys_from_nodeids(nodeids) == ["demo", "demo_a"]


def test_biz_keys_from_nodeids_ignores_non_biz() -> None:
    """非业务目录用例不参与预检。"""
    nodeids = ["lib/run_warehouse/tests/test_cli.py::test_x"]
    assert biz_keys_from_nodeids(nodeids) == []


def test_biz_keys_from_paths_handles_backslash() -> None:
    """Windows 反斜杠路径同样能识别业务线。"""
    paths = [Path(r"C:\repo\apps\api\tests\biz\demo\testcases\a\test_x.py")]
    assert biz_keys_from_paths(paths) == ["demo"]


def test_load_biz_spec_reads_declaration(monkeypatch: pytest.MonkeyPatch) -> None:
    """已声明的业务线能读出依赖清单（用合成模块，不依赖真实业务线）。"""
    import sys
    import types

    module = types.ModuleType("tests.biz.preflight_fixture.preflight")
    module.PREFLIGHT = {"http": ["api_base_url"], "es": ["demo_es"], "mysql": ["demo_db"]}
    monkeypatch.setitem(sys.modules, "tests.biz.preflight_fixture.preflight", module)

    spec = load_biz_spec("preflight_fixture")
    assert spec.biz_key == "preflight_fixture"
    assert "api_base_url" in spec.http_keys
    assert "demo_es" in spec.es_logicals
    assert "demo_db" in spec.mysql_logicals
    assert spec.is_empty() is False


def test_load_biz_spec_demo_declares_http() -> None:
    """Demo 业务线声明了 api_base_url 的 HTTP 预检项。"""
    spec = load_biz_spec("demo")
    assert spec.biz_key == "demo"
    assert "api_base_url" in spec.http_keys
    assert spec.is_empty() is False


def test_load_biz_spec_missing_module_returns_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """未提供声明的业务线返回空声明，不抛异常。"""
    spec = load_biz_spec("demo_cms")
    assert spec.is_empty() is True


def test_load_specs_collects_invalid_without_breaking_others(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """非法声明单独收集，合法声明照常返回。"""

    def fake_load(biz_key: str):
        if biz_key == "broken":
            raise ValueError("broken.preflight.PREFLIGHT 缺少 http 结构")
        return load_biz_spec("demo")

    monkeypatch.setattr("lib.preflight.scope.load_biz_spec", fake_load)
    specs, invalid = load_specs(["demo", "broken"])

    assert [spec.biz_key for spec in specs] == ["demo"]
    assert invalid[0][0] == "broken"
