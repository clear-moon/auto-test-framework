from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import yaml

APP_ROOT = Path(__file__).resolve().parents[1]
MONOREPO_ROOT = APP_ROOT.parents[1]
CODEGEN_CONFIG_FILE = APP_ROOT / "maker" / "codegen" / "codegen_config.yaml"
OPENAPI_PYTHON_CLIENT_CONFIG = APP_ROOT / "maker" / "codegen" / "openapi_python_client_config.yaml"


def resolve_spec_path(raw_path: str | Path) -> Path:
    """将 OpenAPI 规范路径按 monorepo 根目录解析为绝对路径。"""
    path = Path(raw_path)
    return path if path.is_absolute() else (MONOREPO_ROOT / path).resolve()


def resolve_client_output_dir(raw_path: str | Path) -> Path:
    """将 API Client 输出目录按 apps/api 根目录解析为绝对路径。"""
    path = Path(raw_path)
    return path if path.is_absolute() else (APP_ROOT / path).resolve()


def load_codegen_config() -> Dict[str, Any]:
    """加载 API 代码生成配置。"""
    if not CODEGEN_CONFIG_FILE.exists():
        raise FileNotFoundError(f"生成配置文件不存在: {CODEGEN_CONFIG_FILE}")
    try:
        with open(CODEGEN_CONFIG_FILE, "r", encoding="utf-8") as file:
            return yaml.safe_load(file)
    except yaml.YAMLError as e:
        raise ValueError(f"配置文件格式错误: {e}") from e
