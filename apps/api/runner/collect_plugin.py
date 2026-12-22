"""仅供 runner 收集用例数时通过 -p 显式加载；普通 pytest 不会启用。"""

from __future__ import annotations

import json
import os
from pathlib import Path

from runner.phase_plugin import SERIAL_MARKER


def pytest_collection_finish(session) -> None:
    """
    收集结束后把各文件选中用例数写成 JSON（并行 / 串行双计数）。

    路径由环境变量 AUTO_TEST_COLLECT_JSON 指定；未设置则什么都不做。
    使用 collection_finish 以纳入 -m / -k 过滤后的选中集。
    格式：{绝对路径: {"parallel": 未标记用例数, "serial": serial 标记用例数}}。
    收集阶段不设置 AUTO_TEST_PHASE，两个桶都统计，供分片权重与串行尾段清单使用。
    """
    target = (os.environ.get("AUTO_TEST_COLLECT_JSON") or "").strip()
    if not target:
        return

    counts: dict[str, dict[str, int]] = {}
    for item in session.items:
        path = Path(str(item.path)).resolve()
        key = str(path)
        entry = counts.setdefault(key, {"parallel": 0, "serial": 0})
        if item.get_closest_marker(SERIAL_MARKER) is not None:
            entry["serial"] += 1
        else:
            entry["parallel"] += 1
    Path(target).write_text(json.dumps(counts, ensure_ascii=False), encoding="utf-8")