"""OpenAPI 文档结构校验。"""
from __future__ import annotations

from typing import Any


def validate_openapi_document(data: Any) -> None:
    """
    校验内容是否为有效 OpenAPI 文档。

    异常:
        ValueError: 文档结构无效
    """
    if not isinstance(data, dict):
        raise ValueError("导出内容不是 JSON 对象")

    if "openapi" not in data and "swagger" not in data:
        raise ValueError("缺少 openapi 或 swagger 字段")

    paths = data.get("paths")
    if paths is None:
        raise ValueError("缺少 paths 字段")
    if not isinstance(paths, dict):
        raise ValueError("paths 必须是对象")
