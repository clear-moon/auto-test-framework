"""预检报告渲染与快照测试。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lib.preflight import report as report_mod
from lib.preflight.models import (
    CODE_ES_UNREACHABLE,
    LAYER_CONFIG,
    LAYER_ES,
    STATUS_FAIL,
    STATUS_PASS,
    CheckResult,
    PreflightReport,
)


def _sample_report(ok: bool) -> PreflightReport:
    """构造一份含两个项目的报告，供渲染断言使用。"""
    results = [
        CheckResult(
            biz_key="demo",
            layer=LAYER_CONFIG,
            target="api_base_url",
            status=STATUS_PASS,
            detail="https://demo-api-dev.example.invalid",
        ),
        CheckResult(
            biz_key="demo",
            layer=LAYER_ES,
            target="demo_es -> demo_es_test",
            status=STATUS_PASS if ok else STATUS_FAIL,
            code="" if ok else CODE_ES_UNREACHABLE,
            detail="ES 6.7.0" if ok else "ConnectionTimeout",
            elapsed_ms=12,
        ),
        CheckResult(
            biz_key="demo_a",
            layer=LAYER_CONFIG,
            target="api_base_url",
            status=STATUS_PASS,
            detail="http://api-admin.example.invalid:7031",
        ),
    ]
    return PreflightReport(env="test", biz_keys=["demo", "demo_a"], results=results)


def test_render_text_groups_by_biz() -> None:
    """报告按项目分组输出。"""
    text = report_mod.render_text(_sample_report(ok=True))
    assert "env=test" in text
    assert "demo:" in text
    assert "demo_a:" in text
    assert text.strip().endswith("[预检通过]")


def test_render_text_failure_has_code_and_hint() -> None:
    """失败报告给出类别码与处置提示。"""
    text = report_mod.render_text(_sample_report(ok=False))
    assert "ES_UNREACHABLE" in text
    assert "不要当成产品缺陷" in text
    assert "未记入产品失败" in text


def test_render_text_sorted_by_biz_order() -> None:
    """跨项目时按 biz_keys 顺序分组，不按字母序。"""
    text = report_mod.render_text(_sample_report(ok=True))
    assert text.index("demo:") < text.index("demo_a:")


def test_write_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """快照写到指定目录，内容可 JSON 解析。"""
    monkeypatch.setattr(report_mod, "PREFLIGHT_DIR", str(tmp_path))
    path = report_mod.write_snapshot(_sample_report(ok=False))

    assert path is not None
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    assert payload["env"] == "test"
    assert payload["ok"] is False
    assert payload["failure_codes"] == [CODE_ES_UNREACHABLE]
    assert len(payload["checks"]) == 3


def test_write_snapshot_swallows_oserror(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """快照写失败不阻断跑测。"""
    monkeypatch.setattr(report_mod, "PREFLIGHT_DIR", str(tmp_path / "x"))

    def boom(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(report_mod.json, "dump", boom)
    assert report_mod.write_snapshot(_sample_report(ok=True)) is None
