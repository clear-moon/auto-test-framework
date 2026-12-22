"""为 openapi-python-client 预处理 OpenAPI，规避 Windows 超长 enum 文件名与重复 title 撞名。"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any

# openapi-python-client 会用 enum 值拼接 module_name；超过此长度则剥离 enum
_MAX_ENUM_JOIN_LEN = 80
_MAX_SCHEMA_NAME_LEN = 80
# 内联 array→items 嵌套过深时，OPC 会拼出超长 models/*.py 名（Windows MAX_PATH 失败）
_MAX_ARRAY_ITEMS_NEST = 2
_COLLAPSED_DEEP_ITEMS = {"type": "object", "additionalProperties": True}


def _slug(text: str) -> str:
    """将文本转为近似 snake_case（仅用于长度估算）。"""
    text = re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "_", str(text)).strip("_")
    return text.lower()


def _enum_join_len(enum_values: list[Any]) -> int:
    """估算 openapi-python-client 可能生成的 module_name 长度。"""
    return len("_".join(_slug(v) for v in enum_values))


def _strip_long_enum(schema: dict[str, Any]) -> bool:
    """
    若 enum 拼接过长则删除 enum，保留 type。

    Returns:
        是否发生了修改。
    """
    enum_values = schema.get("enum")
    if not isinstance(enum_values, list) or not enum_values:
        return False
    if _enum_join_len(enum_values) <= _MAX_ENUM_JOIN_LEN:
        return False
    schema.pop("enum", None)
    schema.pop("x-enum-varnames", None)
    schema.pop("x-enum-descriptions", None)
    if "type" not in schema:
        # 根据首个值推断
        first = enum_values[0]
        if isinstance(first, bool):
            schema["type"] = "boolean"
        elif isinstance(first, int) and not isinstance(first, bool):
            schema["type"] = "integer"
        elif isinstance(first, float):
            schema["type"] = "number"
        else:
            schema["type"] = "string"
    return True


def _walk_schema(node: Any, *, changed: list[int]) -> None:
    """递归遍历 schema 节点，剥离过长 enum。"""
    if isinstance(node, dict):
        if _strip_long_enum(node):
            changed[0] += 1
        for value in node.values():
            _walk_schema(value, changed=changed)
    elif isinstance(node, list):
        for item in node:
            _walk_schema(item, changed=changed)


def _rename_long_schema_keys(schemas: dict[str, Any], *, changed: list[int]) -> dict[str, str]:
    """
    缩短过长的 schema 名，返回 old->new 映射。

    仅处理 components.schemas 的 key；引用替换由调用方完成。
    """
    mapping: dict[str, str] = {}
    for name in list(schemas.keys()):
        if len(name) <= _MAX_SCHEMA_NAME_LEN:
            continue
        digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:10]
        new_name = f"Schema_{digest}"
        while new_name in schemas or new_name in mapping.values():
            digest = hashlib.sha1((new_name + name).encode("utf-8")).hexdigest()[:10]
            new_name = f"Schema_{digest}"
        mapping[name] = new_name
        schemas[new_name] = schemas.pop(name)
        changed[0] += 1
    return mapping


def _replace_refs(node: Any, mapping: dict[str, str]) -> None:
    """替换 $ref 中的 schema 名。"""
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            old = ref.rsplit("/", 1)[-1]
            if old in mapping:
                node["$ref"] = f"#/components/schemas/{mapping[old]}"
        for value in node.values():
            _replace_refs(value, mapping)
    elif isinstance(node, list):
        for item in node:
            _replace_refs(item, mapping)


def _shorten_long_schema_titles(schemas: dict[str, Any], *, changed: list[int]) -> None:
    """
    将超长的 components.schemas title 回退为组件名。

    openapi-python-client 以 title 作为模型类名与文件名；Apifox 常把整段 gRPC
    注释写进 title（可达数百字符），生成 ``models/*.py`` 时文件名超过 Windows
    单段 255 字符上限，报 FileNotFoundError。组件名已在前面按长度收敛，直接复用。

    Args:
        schemas: components.schemas 字典（就地修改）
        changed: 修改计数器（单元素列表）
    """
    for name, schema in schemas.items():
        if not isinstance(schema, dict):
            continue
        title = schema.get("title")
        if not isinstance(title, str) or title == name:
            continue
        if len(title) <= _MAX_SCHEMA_NAME_LEN:
            continue
        schema["title"] = name
        changed[0] += 1


def _uniquify_duplicate_schema_titles(schemas: dict[str, Any], *, changed: list[int]) -> None:
    """
    将 components.schemas 中重复的 title 改写为 schema 组件名（key）。

    openapi-python-client 用 title 作为模型名；Apifox 导出常出现大量 schema 共用「请求」「响应」等 title，
    导致 duplicate model name 并跳过 endpoint 生成。

    Args:
        schemas: components.schemas 字典（就地修改）
        changed: 修改计数器（单元素列表）
    """
    title_to_keys: dict[str, list[str]] = {}
    for name, schema in schemas.items():
        if not isinstance(schema, dict):
            continue
        title = schema.get("title")
        if title is None:
            continue
        title_to_keys.setdefault(str(title), []).append(name)

    for keys in title_to_keys.values():
        if len(keys) <= 1:
            continue
        for key in keys:
            schema = schemas.get(key)
            if not isinstance(schema, dict):
                continue
            if schema.get("title") == key:
                continue
            schema["title"] = key
            changed[0] += 1


def _collapse_deep_array_items(node: Any, *, depth: int, changed: list[int]) -> None:
    """
    限制内联 schema 中 array.items 的嵌套深度。

    Apifox 常把树形结构展开成 8~10 层 items→items；openapi-python-client
    会按路径生成
    ``..._items_item_items_item_...`` 模型文件名，在 Windows 上触发
    FileNotFoundError（路径过长）。超过 ``_MAX_ARRAY_ITEMS_NEST`` 的
    items 对象折叠为 ``additionalProperties: true``。
    """
    if isinstance(node, list):
        for item in node:
            _collapse_deep_array_items(item, depth=depth, changed=changed)
        return
    if not isinstance(node, dict):
        return

    items = node.get("items")
    if node.get("type") == "array" and isinstance(items, dict):
        if depth >= _MAX_ARRAY_ITEMS_NEST:
            if items != _COLLAPSED_DEEP_ITEMS and items.get("$ref") is None:
                node["items"] = dict(_COLLAPSED_DEEP_ITEMS)
                changed[0] += 1
            return
        _collapse_deep_array_items(items, depth=depth + 1, changed=changed)

    for key, value in node.items():
        if key == "items" and node.get("type") == "array":
            continue
        _collapse_deep_array_items(value, depth=depth, changed=changed)


def _strip_response_vendor_extensions(doc: dict[str, Any], *, changed: list[int]) -> None:
    """
    剥离 operation.responses 下的 x-* 扩展键。

    Apifox 会在 responses 中写入如 x-apifox-additional-responses（值为 list），
    openapi-python-client 会将其误解析为 Response（路径 *.responses.*.other）并校验失败。
    这些扩展不影响 HTTP Client 生成，生成前直接删除。
    """
    paths = doc.get("paths")
    if not isinstance(paths, dict):
        return
    for item in paths.values():
        if not isinstance(item, dict):
            continue
        for op in item.values():
            if not isinstance(op, dict):
                continue
            responses = op.get("responses")
            if not isinstance(responses, dict):
                continue
            for key in [k for k in responses if isinstance(k, str) and k.startswith("x-")]:
                responses.pop(key, None)
                changed[0] += 1


def _normalize_schema_key(name: str) -> str:
    """按 openapi-python-client 的模块名折叠规则归一化 schema 名（仅用于冲突检测）。"""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _dedupe_schema_name_collisions(
    schemas: dict[str, Any], *, changed: list[int]
) -> dict[str, str]:
    """
    消解归一化后同名的 schema 组件冲突，返回 old->new 映射。

    Apifox 常同时存在 `DataMaker` 与 `DataMAKER` 这类仅大小写不同的组件，
    openapi-python-client 会把它们折叠到同一个 models/data_maker.py，导致
    后写入覆盖前者，而 models/__init__.py 仍导出两个名字，整包 ImportError。

    处理：每个冲突组保留名字最短（同长取字典序最小）的一个，其余追加 V2/V3 后缀，
    并保证新名归一化后仍不冲突。
    """
    mapping: dict[str, str] = {}
    groups: dict[str, list[str]] = {}
    for name in schemas:
        groups.setdefault(_normalize_schema_key(name), []).append(name)

    taken = set(groups)
    for names in groups.values():
        if len(names) <= 1:
            continue
        keep = sorted(names, key=lambda n: (len(n), n))[0]
        index = 2
        for name in names:
            if name == keep:
                continue
            candidate = f"{name}V{index}"
            while _normalize_schema_key(candidate) in taken:
                index += 1
                candidate = f"{name}V{index}"
            index += 1
            taken.add(_normalize_schema_key(candidate))
            schemas[candidate] = schemas.pop(name)
            mapping[name] = candidate
            changed[0] += 1
    return mapping


def preprocess_openapi_for_client(spec: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """
    深拷贝并预处理 OpenAPI，返回 (新文档, 修改次数)。

    主要处理：过长 schema 名缩短、同名 schema 冲突消解、超长 title 回退、重复 title 去重、
    过长 enum 剥离、过深 array.items 嵌套折叠、responses 下破坏性 Apifox x-* 扩展剥离。
    """
    doc = copy.deepcopy(spec)
    changed = [0]
    components = doc.setdefault("components", {})
    schemas = components.get("schemas")
    if isinstance(schemas, dict):
        mapping = _rename_long_schema_keys(schemas, changed=changed)
        if mapping:
            _replace_refs(doc, mapping)
        collision_mapping = _dedupe_schema_name_collisions(schemas, changed=changed)
        if collision_mapping:
            _replace_refs(doc, collision_mapping)
        _shorten_long_schema_titles(schemas, changed=changed)
        _uniquify_duplicate_schema_titles(schemas, changed=changed)
    _strip_response_vendor_extensions(doc, changed=changed)
    _collapse_deep_array_items(doc, depth=0, changed=changed)
    _walk_schema(doc, changed=changed)
    return doc, changed[0]


def write_preprocessed_spec(source_path: Path, dest_path: Path) -> int:
    """
    读取源 OpenAPI，预处理后写入 dest_path。

    Returns:
        修改次数。
    """
    raw = json.loads(source_path.read_text(encoding="utf-8"))
    doc, count = preprocess_openapi_for_client(raw)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return count
