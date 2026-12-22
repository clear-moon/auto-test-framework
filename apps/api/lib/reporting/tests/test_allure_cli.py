"""Allure CLI 参数与版本解析测试。"""

from __future__ import annotations

from pathlib import Path

from lib.reporting.allure_cli import (
    build_generate_args,
    build_inspect_args,
    parse_allure_version,
)


def test_parse_allure_version_plain() -> None:
    """纯版本号可解析。"""
    assert parse_allure_version("3.20.1\n") == (3, 20, 1)
    assert parse_allure_version("3.9.0") == (3, 9, 0)


def test_parse_allure_version_missing() -> None:
    """无数字版本时返回 None。"""
    assert parse_allure_version("allure") is None


def test_build_generate_args_includes_config_and_output() -> None:
    """generate 带上结果目录、config 与 -o。"""
    args = build_generate_args(
        [Path("r1"), Path("r2")],
        output_dir=Path("out"),
        config=Path("allurerc.json"),
    )
    assert args[:3] == ["generate", "r1", "r2"]
    assert "--config" in args
    assert args[args.index("-o") + 1] == "out"


def test_build_inspect_args_report_off() -> None:
    """inspect 写入独立目录且关闭人看报告。"""
    args = build_inspect_args([Path("allure-results")], output_dir=Path("agent-output"))
    assert args[:2] == ["agent", "inspect"]
    assert "--report" in args
    assert args[args.index("--report") + 1] == "off"
    assert args[args.index("--output") + 1] == "agent-output"
