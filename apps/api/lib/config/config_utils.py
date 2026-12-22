from pathlib import Path
from typing import Any

import yaml


def load_yaml(path: str) -> dict:
    """读取 YAML 文件，不存在或内容为空时返回空字典。"""
    file_path = Path(path)
    if not file_path.exists():
        return {}

    with open(file_path, "r", encoding="utf-8") as fp:
        data = yaml.safe_load(fp)

    return data if isinstance(data, dict) else {}


def deep_get(data: dict, key: str, default: Any = None) -> Any:
    """按点号路径读取嵌套配置，例如 account_config.account。"""
    if not key:
        return default

    current: Any = data
    for part in key.split("."):
        if not isinstance(current, dict) or part not in current:
            return default
        current = current[part]

    return current


def get_env_section(env_data: dict, env_name: str) -> dict:
    """按环境名读取 env_settings.yaml 中的对应节，环境名大小写不敏感。"""
    normalized_env = env_name.lower()
    for section_name, section_value in env_data.items():
        if str(section_name).lower() == normalized_env:
            if section_value is None:
                return {}
            if not isinstance(section_value, dict):
                raise ValueError(f"环境节 '{section_name}' 必须是字典")
            return section_value

    available = ", ".join(str(name) for name in env_data.keys())
    raise KeyError(f"环境 '{env_name}' 不存在，可用环境: {available}")
