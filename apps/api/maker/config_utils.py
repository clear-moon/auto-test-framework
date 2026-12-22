from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from maker.config_loader import load_codegen_config, resolve_client_output_dir, resolve_spec_path


class ConfigIssueLevel(str, Enum):
    """配置校验问题等级。"""

    ERROR = "ERROR"
    WARNING = "WARNING"


@dataclass(frozen=True)
class ConfigIssue:
    """单条配置校验问题。"""

    level: ConfigIssueLevel
    message: str


def resolve_biz_key(name: str, bizs: dict[str, Any]) -> str | None:
    """按大小写不敏感方式解析业务线配置 key。"""
    if name in bizs:
        return name
    lowered = name.lower()
    for key in bizs:
        if key.lower() == lowered:
            return key
    return None


def normalize_biz_names(names: list[str], bizs: dict[str, Any]) -> tuple[list[str], list[str]]:
    """
    将 CLI 入参业务线名规范化为配置 key。

    返回:
        (resolved_names, invalid_names)
    """
    resolved: list[str] = []
    invalid: list[str] = []
    seen: set[str] = set()
    for name in names:
        key = resolve_biz_key(name, bizs)
        if key is None:
            invalid.append(name)
            continue
        if key not in seen:
            resolved.append(key)
            seen.add(key)
    return resolved, invalid


def validate_codegen_config() -> list[ConfigIssue]:
    """校验 codegen_config.yaml 中各业务线配置完整性。"""
    issues: list[ConfigIssue] = []
    codegen_config = load_codegen_config()
    codegen_bizs = codegen_config.get("bizs", {}) or {}

    for name, biz_data in codegen_bizs.items():
        if not biz_data.get("spec_path"):
            issues.append(
                ConfigIssue(
                    level=ConfigIssueLevel.ERROR,
                    message=f"业务线 '{name}' 缺少必需配置项: spec_path",
                )
            )

        spec_path = biz_data.get("spec_path")
        if spec_path and not resolve_spec_path(spec_path).exists():
            issues.append(
                ConfigIssue(
                    level=ConfigIssueLevel.ERROR,
                    message=f"业务线 '{name}' 的 spec_path 文件不存在: {spec_path}",
                )
            )

        if not biz_data.get("client_output_dir"):
            issues.append(
                ConfigIssue(
                    level=ConfigIssueLevel.ERROR,
                    message=f"业务线 '{name}' 缺少必需配置项: client_output_dir",
                )
            )

        client_output_dir = biz_data.get("client_output_dir")
        if client_output_dir and not resolve_client_output_dir(client_output_dir).exists():
            issues.append(
                ConfigIssue(
                    level=ConfigIssueLevel.WARNING,
                    message=f"业务线 '{name}' 的 client_output_dir 尚不存在: {client_output_dir}",
                )
            )

    return issues


def has_config_errors(issues: list[ConfigIssue]) -> bool:
    """判断是否存在 ERROR 级别配置问题。"""
    return any(issue.level == ConfigIssueLevel.ERROR for issue in issues)
