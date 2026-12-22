"""Go 风格 OpenAPI enum（Key:中文）清洗工具。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SanitizeResult:
    """OpenAPI 文档 Go enum 清洗结果。"""

    schemas_affected: int = 0
    values_normalized: int = 0
    paths: list[str] = field(default_factory=list)


def _is_go_enum_schema(schema: dict[str, Any]) -> bool:
    """判断 schema 是否为待清洗的 Go 风格 enum。"""
    default = schema.get("default")
    enum = schema.get("enum")
    if default is None or not isinstance(enum, list):
        return False
    return any(
        isinstance(value, str) and ":" in value and value.split(":", 1)[0] == default
        for value in enum
    )


def _has_unsanitized_go_enum(schema: dict[str, Any]) -> bool:
    """判断 schema 是否仍含未清洗的 Go 风格 enum 值。"""
    if not _is_go_enum_schema(schema):
        return False
    enum = schema.get("enum")
    if not isinstance(enum, list):
        return False
    return any(isinstance(value, str) and ":" in value for value in enum)


def sanitize_go_enum_schema(schema: dict[str, Any]) -> int:
    """
    就地清洗单个 schema 中的 Go 风格 enum 值。

    返回:
        int: 本 schema 中被归一化的 enum 项数量
    """
    if not _is_go_enum_schema(schema):
        return 0

    enum = schema.get("enum")
    if not isinstance(enum, list):
        return 0

    normalized_count = 0
    new_enum: list[Any] = []
    for value in enum:
        if isinstance(value, str) and ":" in value:
            new_enum.append(value.split(":", 1)[0])
            normalized_count += 1
        else:
            new_enum.append(value)

    if normalized_count:
        schema["enum"] = new_enum
    return normalized_count


def _walk_document(
    node: Any,
    path: str,
    *,
    on_schema,
) -> None:
    """深度遍历 OpenAPI 文档并回调每个 dict 节点。"""
    if isinstance(node, dict):
        on_schema(node, path)
        for key, value in node.items():
            child_path = f"{path}.{key}" if path else key
            _walk_document(value, child_path, on_schema=on_schema)
    elif isinstance(node, list):
        for index, item in enumerate(node):
            _walk_document(item, f"{path}[{index}]", on_schema=on_schema)


def sanitize_openapi_document(doc: dict[str, Any]) -> SanitizeResult:
    """
    深度清洗 OpenAPI 文档中的 Go 风格 enum。

    返回:
        SanitizeResult: 清洗统计信息
    """
    result = SanitizeResult()

    def _sanitize_schema(schema: dict[str, Any], path: str) -> None:
        normalized = sanitize_go_enum_schema(schema)
        if normalized:
            result.schemas_affected += 1
            result.values_normalized += normalized
            result.paths.append(path)

    _walk_document(doc, "", on_schema=_sanitize_schema)
    return result


def count_go_enum_pollution(doc: dict[str, Any]) -> int:
    """统计文档中尚未清洗的 Go 风格 enum schema 数量。"""
    count = 0

    def _check_schema(schema: dict[str, Any], _path: str) -> None:
        nonlocal count
        if _has_unsanitized_go_enum(schema):
            count += 1

    _walk_document(doc, "", on_schema=_check_schema)
    return count


def find_go_enum_pollution(
    doc: dict[str, Any],
    *,
    limit: int = 5,
) -> list[str]:
    """
    检测文档中尚未清洗的 Go 风格 enum 位置。

    返回:
        list[str]: JSON 路径列表（最多 limit 条，用于示例展示）
    """
    polluted_paths: list[str] = []

    def _check_schema(schema: dict[str, Any], path: str) -> None:
        if _has_unsanitized_go_enum(schema):
            polluted_paths.append(path or "<root>")

    _walk_document(doc, "", on_schema=_check_schema)
    return polluted_paths[:limit]
