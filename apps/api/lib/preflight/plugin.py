"""pytest 预检插件：收集完成后、执行前做环境门禁。

挂点选择 `pytest_collection_finish` + tryfirst：
- 此时才知道本次真正收集到哪些业务线的用例，范围不靠命令行参数猜；
- 早于跑次仓插件的建 run 时点，预检失败不会留下「全失败」的跑次记录，
  也就不会污染 bugs.md 与通过率统计。

失败用 `pytest.exit(..., returncode=2)` 收场，与 runner 预登录失败同口径。
"""

from __future__ import annotations

import pytest

from lib.log import logger as log
from lib.preflight.models import PreflightReport
from lib.preflight.runner import (
    log_skipped,
    report_text,
    run_preflight_for_nodeids,
)
from lib.preflight.scope import biz_keys_from_nodeids

_GROUP_NAME = "环境预检"

# 预检报告的 config 缓存键，便于其它插件 / 报告引用
REPORT_ATTR = "_preflight_report"


def pytest_addoption(parser: pytest.Parser) -> None:
    """注册预检相关命令行参数。

    Args:
        parser: pytest 参数解析器
    """
    group = parser.getgroup(_GROUP_NAME, "环境预检（配置 / HTTP / ES / MySQL 连通性）")
    group.addoption(
        "--skip-preflight",
        dest="skip_preflight",
        action="store_true",
        default=False,
        help="跳过环境预检（已知环境就绪时使用）",
    )
    group.addoption(
        "--preflight-only",
        dest="preflight_only",
        action="store_true",
        default=False,
        help="只做环境预检，不执行用例；通过退出码 0，失败退出码 2",
    )


@pytest.hookimpl(tryfirst=True)
def pytest_collection_finish(session: pytest.Session) -> None:
    """收集结束后执行环境预检，未通过则整场中止。

    Args:
        session: pytest 会话
    """
    config = session.config

    nodeids = [item.nodeid for item in session.items]
    biz_keys = biz_keys_from_nodeids(nodeids)
    setattr(config, "_preflight_biz_keys", biz_keys)

    if not biz_keys:
        log.info("[预检] 本次收集结果不含 tests/biz 用例，跳过环境预检")
        return

    if getattr(config.option, "collectonly", False):
        # 只收集不执行时常用于统计用例数 / 查 nodeid，不做联网探活
        log.info("[预检] --collect-only 会话，跳过环境预检")
        return

    if config.getoption("skip_preflight"):
        if config.getoption("preflight_only"):
            # 两个开关语义冲突：--preflight-only 的目的就是探活，跳过则无事可做
            log.warning("[预检] --preflight-only 优先于 --skip-preflight，仍执行探活")
        else:
            log_skipped(biz_keys, "--skip-preflight")
            return

    env = getattr(config, "_current_test_env", None)
    if not env:
        # --env 未生效说明 conftest 未初始化配置（例如跑基建单测、或入口被替换）。
        # 环境名校验是 conftest 的职责，预检不在这里兜底，直接跳过以免误伤无关跑测。
        log.warning("[预检] 未取得当前运行环境（--env 未生效），跳过环境预检")
        return

    report: PreflightReport = run_preflight_for_nodeids(
        nodeids, env, emit_report=False
    )
    setattr(config, REPORT_ATTR, report)

    if config.getoption("preflight_only"):
        if report.ok:
            log.info("[预检] --preflight-only 通过，按预期不执行用例")
            pytest.exit("预检通过（--preflight-only）", returncode=0)
        pytest.exit(
            f"预检失败：{' / '.join(report.failure_codes())}（--preflight-only）",
            returncode=2,
        )

    if not report.ok:
        # 失败打整块表格（含类别码与处置），不要只给一句结论
        print(report_text(report), flush=True)
        codes = " / ".join(report.failure_codes())
        pytest.exit(
            f"环境预检未通过（{codes}），已中止 {len(session.items)} 条用例；"
            "本次不记为产品失败，处置见上方预检报告",
            returncode=2,
        )

    # 通过时只留一行，避免每次跑测都刷一整块表格
    print(
        f"[预检] 通过 env={report.env} 项目={', '.join(report.biz_keys)} "
        f"检查项={len(report.results)}",
        flush=True,
    )


def pytest_report_header(config: pytest.Config) -> str:
    """在 pytest 头部标注预检开关状态（预检发生在收集之后）。

    Args:
        config: pytest 配置对象

    Returns:
        单行说明
    """
    if config.getoption("skip_preflight") and not config.getoption("preflight_only"):
        return "环境预检: 已跳过（--skip-preflight）"
    if config.getoption("preflight_only"):
        return "环境预检: 仅预检（--preflight-only），收集后执行"
    return "环境预检: 开启，收集完成后按命中项目执行"