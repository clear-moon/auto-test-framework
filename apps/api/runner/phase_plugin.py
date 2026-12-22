"""仅供 runner 通过 -p 显式加载；按 AUTO_TEST_PHASE 把 serial 标记用例分到对应阶段。

相位约定：
- parallel：并行段，反选所有 serial 标记用例；
- serial：串行尾段，只保留 serial 标记用例；
- 未设置 / 其他值：不干预（普通 pytest 与 --no-tail 旧行为）。

过滤放在 pytest_collection_modifyitems（tryfirst），先于 conftest 的展示名 /
Allure 标签处理；被反选的用例通过 pytest_deselected 正常上报，不计入失败。
"""

from __future__ import annotations

import os

import pytest

# 阶段环境变量名与取值（runner 主进程注入子进程）
PHASE_ENV = "AUTO_TEST_PHASE"
PHASE_PARALLEL = "parallel"
PHASE_SERIAL = "serial"

# 不可并行用例标记（注册在 pytest.ini markers）
SERIAL_MARKER = "serial"

# 供 pytest -p 加载
PHASE_PLUGIN = "runner.phase_plugin"


def select_by_phase(marked: list[bool], phase: str) -> tuple[list[int], list[int]]:
    """
    按相位把用例分成保留 / 反选两组下标（纯函数，便于自测）。

    Args:
        marked: 每条用例是否带 serial 标记（与 items 等长）
        phase: 相位取值；非 parallel/serial 时不干预

    Returns:
        (保留下标列表, 反选下标列表)；不干预时反选列表为空
    """
    if phase not in (PHASE_PARALLEL, PHASE_SERIAL):
        return list(range(len(marked))), []
    keep: list[int] = []
    drop: list[int] = []
    for index, is_serial in enumerate(marked):
        if (phase == PHASE_SERIAL) == is_serial:
            keep.append(index)
        else:
            drop.append(index)
    return keep, drop


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config, items):
    """按 AUTO_TEST_PHASE 过滤 serial 标记用例；未设置相位时不干预。"""
    phase = (os.environ.get(PHASE_ENV) or "").strip()
    if phase not in (PHASE_PARALLEL, PHASE_SERIAL):
        return
    marked = [item.get_closest_marker(SERIAL_MARKER) is not None for item in items]
    keep, drop = select_by_phase(marked, phase)
    if not drop:
        return
    config.hook.pytest_deselected(items=[items[index] for index in drop])
    items[:] = [items[index] for index in keep]