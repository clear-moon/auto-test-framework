"""预检报告输出：终端表格 + JSON 快照。

终端输出面向人：按业务线分组，一行一项，失败给类别码与处置提示。
JSON 快照面向排查：落 .artifacts/api/preflight/，供事后核对「当时探了什么」。
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any

from lib.log import logger as log
from lib.path import ARTIFACTS_DIR
from lib.preflight.models import (
    CODE_HINTS,
    CODE_LABELS,
    STATUS_FAIL,
    STATUS_SKIP,
    STATUS_WARN,
    PreflightReport,
)

PREFLIGHT_DIR = os.path.join(ARTIFACTS_DIR, "preflight")

# 终端里 detail 的最大展示长度，避免异常堆栈撑爆控制台
_DETAIL_MAX_LEN = 120


def _shorten(text: str) -> str:
    """压缩单行 detail 长度。"""
    one_line = " ".join(str(text).split())
    if len(one_line) <= _DETAIL_MAX_LEN:
        return one_line
    return one_line[: _DETAIL_MAX_LEN - 3] + "..."


def _status_label(status: str) -> str:
    """状态码转终端展示文本。"""
    return {
        STATUS_FAIL: "FAIL",
        STATUS_WARN: "WARN",
        STATUS_SKIP: "SKIP",
    }.get(status, "PASS")


def render_text(report: PreflightReport) -> str:
    """把预检报告渲染成终端文本。

    Args:
        report: 预检报告

    Returns:
        多行文本（不含结尾换行）
    """
    biz_text = ", ".join(report.biz_keys) if report.biz_keys else "无"
    lines = [f"[预检] env={report.env} 项目={biz_text} 检查项={len(report.results)}"]

    current_biz = None
    for item in report.sorted_results():
        if item.biz_key != current_biz:
            current_biz = item.biz_key
            lines.append(f"  {current_biz}:")
        status = _status_label(item.status)
        detail = f"  {_shorten(item.detail)}" if item.detail else ""
        suffix = f"  {item.elapsed_ms}ms" if item.elapsed_ms else ""
        lines.append(f"    {status:<4} {item.layer:<5} {item.target}{detail}{suffix}")

    if report.ok:
        lines.append("[预检通过]")
        return "\n".join(lines)

    codes = report.failure_codes()
    labels = " / ".join(f"{code}({CODE_LABELS.get(code, code)})" for code in codes)
    lines.append(f"[预检失败] {labels}，已中止，未执行任何用例，未记入产品失败。")
    for code in codes:
        hint = CODE_HINTS.get(code)
        if hint:
            lines.append(f"  处置[{code}]: {hint}")
    return "\n".join(lines)


def to_dict(report: PreflightReport) -> dict[str, Any]:
    """把报告转为可 JSON 序列化的字典。"""
    return {
        "env": report.env,
        "biz_keys": report.biz_keys,
        "ok": report.ok,
        "failure_codes": report.failure_codes(),
        "checks": [
            {
                "biz_key": item.biz_key,
                "layer": item.layer,
                "target": item.target,
                "status": item.status,
                "code": item.code,
                "detail": item.detail,
                "elapsed_ms": item.elapsed_ms,
            }
            for item in report.sorted_results()
        ],
    }


def write_snapshot(report: PreflightReport) -> str | None:
    """把报告写入 JSON 快照文件。

    Args:
        report: 预检报告

    Returns:
        快照绝对路径；写入失败时返回 None（不阻断跑测）
    """
    try:
        os.makedirs(PREFLIGHT_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(PREFLIGHT_DIR, f"preflight_{report.env}_{stamp}.json")
        with open(path, "w", encoding="utf-8") as fp:
            json.dump(to_dict(report), fp, ensure_ascii=False, indent=2)
        return path
    except OSError as exc:
        log.warning(f"预检快照写入失败: {exc}")
        return None


def log_report(report: PreflightReport) -> str:
    """把报告写入日志与快照（终端输出由调用方负责）。

    终端不在此处打印：日志 handler 是否可见取决于 `--terminal-level`，
    且 `AutoTestLogger` 的 AllureHandler 会把 ERROR 级日志再交给标准 logging，
    直接在报告里打日志会造成重复。全文只落 debug.log，info 级只留一行摘要。

    Args:
        report: 预检报告

    Returns:
        渲染后的终端文本
    """
    text = render_text(report)
    log.debug(text)
    summary = (
        f"[预检] env={report.env} 项目={', '.join(report.biz_keys)} "
        f"结果={'通过' if report.ok else '失败(' + ' / '.join(report.failure_codes()) + ')'}"
        f" 检查项={len(report.results)}"
    )
    if report.ok:
        log.info(summary)
    else:
        log.warning(summary)
    snapshot = write_snapshot(report)
    if snapshot:
        log.info(f"[预检] 快照: {snapshot}")
    return text
