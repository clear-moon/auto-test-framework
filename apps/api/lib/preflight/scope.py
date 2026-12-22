"""预检范围推导：从 pytest 收集结果识别本次涉及的业务线，并加载其声明。

范围只看收集到的用例路径（tests/biz/<biz>/...），不读命令行原始参数，
因此「点名两个目录」「整跑 tests/biz」「-k 跨 biz 筛中」都走同一套判定。
"""

from __future__ import annotations

import importlib
from collections.abc import Iterable, Sequence

from lib.log import logger as log
from lib.preflight.models import BizSpec

_BIZ_MARKER = "tests/biz/"


def biz_keys_from_nodeids(nodeids: Iterable[str]) -> list[str]:
    """从 pytest nodeid 提取业务线，按首次出现顺序去重。

    Args:
        nodeids: pytest 收集到的 nodeid 序列

    Returns:
        业务线标识列表；无命中时为空列表
    """
    ordered: list[str] = []
    for nodeid in nodeids:
        normalized = str(nodeid).replace("\\", "/")
        idx = normalized.find(_BIZ_MARKER)
        if idx == -1:
            continue
        rest = normalized[idx + len(_BIZ_MARKER) :]
        if not rest or "/" not in rest:
            continue
        biz_key = rest.split("/", 1)[0].lower()
        if biz_key and biz_key not in ordered:
            ordered.append(biz_key)
    return ordered


def biz_keys_from_paths(paths: Iterable[object]) -> list[str]:
    """从文件 / 目录路径提取业务线，按首次出现顺序去重。

    供并行 runner 在分片执行前推导预检范围；与 nodeid 版本口径一致。

    Args:
        paths: 路径序列（str 或 Path）

    Returns:
        业务线标识列表；无命中时为空列表
    """
    ordered: list[str] = []
    for raw in paths:
        normalized = str(raw).replace("\\", "/")
        idx = normalized.find(_BIZ_MARKER)
        if idx == -1:
            continue
        rest = normalized[idx + len(_BIZ_MARKER) :]
        if not rest or "/" not in rest:
            continue
        biz_key = rest.split("/", 1)[0].lower()
        if biz_key and biz_key not in ordered:
            ordered.append(biz_key)
    return ordered


def _as_str_tuple(raw: object, field_name: str, biz_key: str) -> tuple[str, ...]:
    """把声明字段规整为字符串元组，非法结构直接报错。

    Args:
        raw: 声明中的原始值
        field_name: 字段名（报错用）
        biz_key: 业务线标识（报错用）

    Returns:
        归一化后的字符串元组

    Raises:
        ValueError: 字段既不是字符串也不是字符串序列
    """
    if raw is None or raw == "":
        return ()
    if isinstance(raw, str):
        return (raw,)
    if isinstance(raw, Sequence) and not isinstance(raw, (bytes, bytearray)):
        values = tuple(str(item).strip() for item in raw if str(item).strip())
        return values
    raise ValueError(f"{biz_key}.preflight.PREFLIGHT['{field_name}'] 必须是字符串或字符串列表")


def load_biz_spec(biz_key: str) -> BizSpec:
    """加载 tests/biz/<biz>/preflight.py 中的 PREFLIGHT 声明。

    声明缺失时返回空依赖声明（预检不出检查项，由调用方补 warn），
    声明结构非法时抛 ValueError，交给上层记 SPEC_INVALID 阻断。

    Args:
        biz_key: 业务线标识

    Returns:
        BizSpec 实例

    Raises:
        ValueError: 声明结构非法或缺少 PREFLIGHT 变量
    """
    module_name = f"tests.biz.{biz_key}.preflight"
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        # 只吞「声明模块不存在」；声明内部 import 错误必须暴露，否则会静默跳过预检
        if exc.name not in (module_name, f"tests.biz.{biz_key}"):
            raise
        log.warning(f"业务线 {biz_key} 未提供 preflight.py 声明，预检不覆盖该业务线")
        return BizSpec(biz_key=biz_key)

    raw = getattr(module, "PREFLIGHT", None)
    if not isinstance(raw, dict):
        raise ValueError(f"{module_name} 缺少 PREFLIGHT 字典声明")

    return BizSpec(
        biz_key=biz_key,
        http_keys=_as_str_tuple(raw.get("http"), "http", biz_key),
        es_logicals=_as_str_tuple(raw.get("es"), "es", biz_key),
        mysql_logicals=_as_str_tuple(raw.get("mysql"), "mysql", biz_key),
    )


def load_specs(biz_keys: Sequence[str]) -> tuple[list[BizSpec], list[tuple[str, str]]]:
    """批量加载声明，非法声明单独收集，不打断其它业务线。

    Args:
        biz_keys: 业务线标识序列

    Returns:
        (合法声明列表, [(biz_key, 错误信息)]) 二元组
    """
    specs: list[BizSpec] = []
    invalid: list[tuple[str, str]] = []
    for biz_key in biz_keys:
        try:
            specs.append(load_biz_spec(biz_key))
        except ValueError as exc:
            invalid.append((biz_key, str(exc)))
    return specs, invalid
