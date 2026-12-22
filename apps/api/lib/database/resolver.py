"""
逻辑库名与环境解析

将逻辑库名 + 运行环境解析为 mysql.yaml 的 connections 段中的物理连接名，
再委托 lib.database.manager.get_db 获取连接实例。
"""

from __future__ import annotations

import os
from typing import Dict, Optional

from lib.config.config_utils import load_yaml
from lib.path import BASE_DIR

from lib.database.manager import get_db


class LogicalDbResolver:
    """逻辑库配置加载与环境解析"""

    _configs: Optional[Dict[str, Dict[str, str]]] = None
    _config_dir: Optional[str] = None

    @classmethod
    def _get_config_dir(cls) -> str:
        """获取数据库配置目录路径"""
        if cls._config_dir is None:
            cls._config_dir = os.path.join(BASE_DIR, "config", "databases")
        return cls._config_dir

    @classmethod
    def _load_configs(cls) -> Dict[str, Dict[str, str]]:
        """加载逻辑库映射配置（mysql.yaml 的 logical 段）"""
        if cls._configs is None:
            config_path = os.path.join(cls._get_config_dir(), "mysql.yaml")
            if not os.path.exists(config_path):
                raise FileNotFoundError(f"MySQL 配置文件不存在: {config_path}")

            mysql_config = load_yaml(config_path)
            if not mysql_config:
                raise ValueError(f"MySQL 配置文件为空: {config_path}")

            raw = mysql_config.get("logical", {}) or {}
            if not raw:
                raise ValueError(f"MySQL 配置文件中 logical 段为空: {config_path}")

            configs: Dict[str, Dict[str, str]] = {}
            for logical_name, env_map in raw.items():
                if not isinstance(env_map, dict):
                    continue
                configs[logical_name] = {
                    str(env): str(connection_name)
                    for env, connection_name in env_map.items()
                }

            cls._configs = configs

        return cls._configs

    @classmethod
    def refresh_config(cls) -> None:
        """刷新配置缓存，重新加载配置文件"""
        cls._configs = None

    @classmethod
    def resolve_connection_name(cls, logical_name: str, env: str) -> str:
        """
        将逻辑库名与运行环境解析为物理连接名。

        Args:
            logical_name: 逻辑库名，如 demo_db
            env: 运行环境，如 test、beta

        Returns:
            mysql.yaml 的 connections 段中注册的物理连接名

        Raises:
            ValueError: 逻辑库未注册或该环境无映射
        """
        configs = cls._load_configs()
        if logical_name not in configs:
            available = list(configs.keys())
            raise ValueError(
                f"逻辑库 '{logical_name}' 未配置。可用逻辑库: {available}"
            )

        env_map = configs[logical_name]
        normalized_env = env.lower()
        env_connections = {key.lower(): value for key, value in env_map.items()}
        if normalized_env not in env_connections:
            available_envs = sorted(env_map.keys())
            raise ValueError(
                f"逻辑库 '{logical_name}' 在环境 '{env}' 下无连接映射。"
                f"可用环境: {available_envs}"
            )

        return env_connections[normalized_env]


def resolve_connection_name(logical_name: str, env: str) -> str:
    """
    逻辑库名 + 环境 -> 物理连接名（不创建连接）。

    Args:
        logical_name: 逻辑库名，如 demo_db
        env: 运行环境，如 test、beta

    Returns:
        mysql.yaml 的 connections 段中注册的物理连接名
    """
    return LogicalDbResolver.resolve_connection_name(logical_name, env)


def get_db_for_env(logical_name: str, env: str | None = None):
    """
    按逻辑库名与运行环境获取数据库实例。

    env 省略时从 cm.get_current_env() 读取（适用于 pytest --env）。

    Args:
        logical_name: 逻辑库名，如 demo_db
        env: 运行环境；省略则使用当前 pytest/脚本初始化环境

    Returns:
        MysqlDB: 数据库连接实例
    """
    if env is None:
        from lib.config.config_settings import cm

        env = cm.get_current_env()

    connection_name = resolve_connection_name(logical_name, env)
    try:
        return get_db(connection_name)
    except ValueError as exc:
        raise ValueError(
            f"逻辑库 '{logical_name}' 在环境 '{env}' 解析为连接 '{connection_name}'，"
            f"但物理连接不可用: {exc}"
        ) from exc


__all__ = [
    "LogicalDbResolver",
    "get_db_for_env",
    "resolve_connection_name",
]
