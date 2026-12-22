"""预检编排：串起「范围 → 声明 → 检查 → 报告」。

pytest 钩子、并行 runner 主进程、独立命令都只调本模块，判定逻辑只维护一份。
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from lib.log import logger as log
from lib.preflight.checks import run_checks
from lib.preflight.models import (
    CODE_NO_SPEC,
    CODE_SPEC_INVALID,
    LAYER_CONFIG,
    STATUS_FAIL,
    STATUS_WARN,
    CheckResult,
    PreflightReport,
)
from lib.preflight.report import log_report, render_text
from lib.preflight.scope import biz_keys_from_nodeids, load_specs


def build_report(biz_keys: Sequence[str], env: str) -> PreflightReport:
    """按业务线集合执行预检并组装报告。

    Args:
        biz_keys: 本次涉及的业务线（来自收集结果）
        env: 当前运行环境名

    Returns:
        PreflightReport；biz_keys 为空时返回空报告（视为通过）
    """
    report = PreflightReport(env=env, biz_keys=list(biz_keys))
    if not biz_keys:
        return report

    specs, invalid = load_specs(biz_keys)
    for biz_key, error in invalid:
        report.results.append(
            CheckResult(
                biz_key=biz_key,
                layer=LAYER_CONFIG,
                target="preflight.py",
                status=STATUS_FAIL,
                code=CODE_SPEC_INVALID,
                detail=error,
            )
        )

    for spec in specs:
        if spec.is_empty():
            report.results.append(
                CheckResult(
                    biz_key=spec.biz_key,
                    layer=LAYER_CONFIG,
                    target="preflight.py",
                    status=STATUS_WARN,
                    code=CODE_NO_SPEC,
                    detail="该业务线未声明预检依赖，未被覆盖",
                )
            )

    report.results.extend(run_checks(specs, env))
    return report


def run_preflight(
    biz_keys: Sequence[str], env: str, *, emit_report: bool = True
) -> PreflightReport:
    """执行预检并输出报告。

    Args:
        biz_keys: 本次涉及的业务线
        env: 当前运行环境名
        emit_report: 是否输出到日志 / 终端并落快照

    Returns:
        PreflightReport
    """
    report = build_report(biz_keys, env)
    if emit_report:
        text = log_report(report)
        # 终端单独 print：日志 handler 受 --terminal-level 控制，不能用它保证可见
        print(text, flush=True)
    return report


def report_text(report: PreflightReport) -> str:
    """返回报告的终端文本（调用方自行决定是否打印）。

    Args:
        report: 预检报告

    Returns:
        渲染后的终端文本
    """
    return render_text(report)


def run_preflight_for_nodeids(
    nodeids: Iterable[str], env: str, *, emit_report: bool = True
) -> PreflightReport:
    """从 nodeid 集合推导业务线后执行预检（pytest 钩子用）。

    Args:
        nodeids: pytest 收集到的 nodeid
        env: 当前运行环境名
        emit_report: 是否输出报告

    Returns:
        PreflightReport
    """
    return run_preflight(biz_keys_from_nodeids(nodeids), env, emit_report=emit_report)


def log_skipped(biz_keys: Sequence[str], reason: str) -> None:
    """开关关闭时输出一行说明，避免用户误以为预检跑过。

    Args:
        biz_keys: 本次涉及的业务线
        reason: 跳过原因
    """
    biz_text = ", ".join(biz_keys) if biz_keys else "无"
    log.warning(f"[预检] 已跳过（{reason}）项目={biz_text}")
