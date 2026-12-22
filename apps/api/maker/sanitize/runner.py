"""本地 OpenAPI JSON 清洗执行器。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from maker.config_loader import load_codegen_config, resolve_spec_path
from maker.config_utils import normalize_biz_names
from maker.console import emit, emit_error, emit_success, emit_warning
from maker.sanitize.go_enum import sanitize_openapi_document
from maker.sanitize.validation import validate_openapi_document


@dataclass
class SanitizeRunResult:
    """OpenAPI 清洗结果汇总。"""

    success: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """判断是否全部业务线清洗成功。"""
        total = len(self.success) + len(self.failed)
        return total > 0 and len(self.failed) == 0


def _atomic_write_json(spec_path: str | Path, data: dict[str, Any]) -> None:
    """原子写入 OpenAPI JSON 文件。"""
    target = Path(spec_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_path = target.with_suffix(target.suffix + ".tmp")
    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=4)
    temp_path.replace(target)


def _resolve_target_bizs(
    biz_names: Optional[list[str]],
    sanitize_all: bool,
    bizs_config: dict[str, Any],
    console,
) -> dict[str, dict[str, Any]]:
    """解析待清洗业务线配置。"""
    if sanitize_all or not biz_names:
        return dict(bizs_config)

    resolved_names, invalid_names = normalize_biz_names(biz_names, bizs_config)
    if invalid_names:
        emit_warning(console, f"以下业务线名称无效或未在配置中找到: {invalid_names}")
    return {name: bizs_config[name] for name in resolved_names}


def sanitize_single_spec(spec_path: str | Path, console=None) -> None:
    """
    清洗单个 OpenAPI JSON 文件并就地写回。

    异常:
        ValueError: 文档无效
        FileNotFoundError: 文件不存在
    """
    path = Path(spec_path)
    if not path.exists():
        raise FileNotFoundError(f"规范文件不存在: {path}")

    with path.open("r", encoding="utf-8") as file:
        document = json.load(file)
    validate_openapi_document(document)
    sanitize_result = sanitize_openapi_document(document)
    if sanitize_result.values_normalized:
        emit_warning(
            console,
            f"{path} 已清洗 Go enum: {sanitize_result.values_normalized} 项",
        )
    _atomic_write_json(path, document)


def sanitize_bizs_openapi(
    biz_names: Optional[list[str]] = None,
    *,
    sanitize_all: bool = False,
    console=None,
) -> SanitizeRunResult:
    """
    按 codegen 配置批量清洗业务线的 OpenAPI JSON。

    参数:
        biz_names: 指定业务线名列表
        sanitize_all: 是否清洗配置中全部业务线
        console: 可选 Rich Console

    返回:
        SanitizeRunResult: 清洗结果汇总
    """
    result = SanitizeRunResult()
    try:
        config_data = load_codegen_config()
        bizs_config = config_data.get("bizs", {}) or {}
    except Exception as exc:
        emit_error(console, f"加载配置文件失败: {exc}")
        return result

    if not biz_names and not sanitize_all:
        emit_warning(console, "未指定业务线且未开启 sanitize_all")
        return result

    target_bizs = _resolve_target_bizs(
        biz_names, sanitize_all, bizs_config, console
    )
    if not target_bizs:
        emit_warning(console, "没有有效的业务线需要清洗。")
        return result

    emit(console, f"开始清洗 {len(target_bizs)} 个业务线 OpenAPI JSON...")
    for biz_name, config in target_bizs.items():
        spec_path = config.get("spec_path")
        if not spec_path:
            result.failed.append(biz_name)
            emit_error(console, f"业务线 '{biz_name}' 未配置 spec_path，跳过")
            continue

        resolved_spec_path = resolve_spec_path(spec_path)
        try:
            emit(console, f"正在清洗: {biz_name} -> {resolved_spec_path}")
            sanitize_single_spec(resolved_spec_path, console=console)
            result.success.append(biz_name)
            emit_success(console, f"{biz_name} 清洗成功 -> {resolved_spec_path}")
        except Exception as exc:
            result.failed.append(biz_name)
            emit_error(console, f"{biz_name} 清洗失败: {exc}")

    emit(console, f"\n清洗完成: 成功 {len(result.success)}，失败 {len(result.failed)}")
    return result
