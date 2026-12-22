"""从路径推断 biz、环境等跑次元数据。"""

from __future__ import annotations

import os
from pathlib import Path

from lib.path import BIZ_DIR


def infer_biz_from_paths(paths: list[str]) -> str:
    """
    从路径列表推断业务线；跨 biz 则 mixed。

    Args:
        paths: 目录或文件路径列表

    Returns:
        biz_key 或 mixed
    """
    biz_keys: set[str] = set()
    biz_root = Path(BIZ_DIR).resolve()
    for raw in paths:
        try:
            p = Path(raw).resolve()
        except OSError:
            p = Path(raw)
        if not p.is_absolute():
            p = Path(os.getcwd()) / p
            try:
                p = p.resolve()
            except OSError:
                pass
        try:
            rel = p.relative_to(biz_root)
        except ValueError:
            continue
        parts = rel.parts
        if parts:
            biz_keys.add(parts[0].lower())
    if not biz_keys:
        return "unknown"
    if len(biz_keys) == 1:
        return next(iter(biz_keys))
    return "mixed"


def infer_biz_from_nodeids(nodeids: list[str]) -> str:
    """
    从 pytest nodeid 推断 biz（取 tests/biz/<biz>/ 段）。

    Args:
        nodeids: pytest nodeid 列表

    Returns:
        biz_key 或 mixed 或 unknown
    """
    biz_keys: set[str] = set()
    marker = "tests/biz/"
    for nodeid in nodeids:
        idx = nodeid.find(marker)
        if idx == -1:
            continue
        rest = nodeid[idx + len(marker) :]
        if "/" in rest:
            biz_keys.add(rest.split("/", 1)[0].lower())
        elif rest:
            biz_keys.add(rest.lower())
    if not biz_keys:
        return "unknown"
    if len(biz_keys) == 1:
        return next(iter(biz_keys))
    return "mixed"


def collection_has_biz_tests(items: list) -> bool:
    """
    判断收集项是否包含 tests/biz/ 下的用例。

    Args:
        items: pytest 收集到的 Item 列表

    Returns:
        是否应记账
    """
    for item in items:
        fspath = getattr(item, "fspath", None)
        if fspath is None:
            continue
        path_str = str(fspath).replace("\\", "/")
        if "/tests/biz/" in path_str or path_str.endswith("/tests/biz"):
            return True
    return False
