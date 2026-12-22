"""环境预检（preflight）：跑测前判定项目依赖的环境是否就绪。

只回答「配没配、通不通」，不涉及登录与业务断言；不通过则整场中止，
不记为产品失败。公共入口：

- pytest 自动门禁：`lib/preflight/plugin.py`
- 独立命令：`python -m lib.preflight --env test --biz demo`
"""

from __future__ import annotations

from lib.preflight.models import BizSpec, CheckResult, PreflightReport
from lib.preflight.runner import (
    build_report,
    run_preflight,
    run_preflight_for_nodeids,
)
from lib.preflight.scope import biz_keys_from_nodeids, load_biz_spec

__all__ = [
    "BizSpec",
    "CheckResult",
    "PreflightReport",
    "build_report",
    "biz_keys_from_nodeids",
    "load_biz_spec",
    "run_preflight",
    "run_preflight_for_nodeids",
]
