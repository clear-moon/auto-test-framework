"""
项目级数据库管理器

按连接名显式获取数据库实例，配置来自 config/databases/mysql.yaml 的 connections 段。
与业务项目、pytest --env 无关，调用方自行决定使用哪个连接。
"""

import os
from typing import Any, Dict, Optional

from lib.config.config_utils import load_yaml
from lib.database import clear_all_connections, create_mysql_db, get_mysql_db
from lib.log import logger as log
from lib.path import BASE_DIR

_REQUIRED_FIELDS = ("host", "port", "user", "password", "db")


def deep_merge(base: Dict[str, Any], update: Dict[str, Any]) -> Dict[str, Any]:
    """
    递归合并两个字典。
    update 中的值会覆盖 base 中的值。
    如果两个值都是字典，则递归合并。
    """
    result = base.copy()
    for key, value in update.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


class DatabaseHelper:
    """项目数据库辅助类，负责配置加载和实例管理"""

    _configs: Optional[Dict[str, Any]] = None
    _config_dir: Optional[str] = None

    @classmethod
    def _get_config_dir(cls) -> str:
        """获取数据库配置目录路径"""
        if cls._config_dir is None:
            cls._config_dir = os.path.join(BASE_DIR, "config", "databases")
        return cls._config_dir

    @classmethod
    def _validate_connection_config(cls, connection_name: str, config: Dict[str, Any]) -> None:
        """校验连接配置是否包含必填字段"""
        missing = [field for field in _REQUIRED_FIELDS if config.get(field) is None]
        if missing:
            raise ValueError(
                f"数据库连接 '{connection_name}' 配置不完整，缺少字段: {missing}"
            )

    @classmethod
    def _load_configs(cls) -> Dict[str, Any]:
        """加载数据库配置文件（mysql.yaml）"""
        if cls._configs is None:
            cls._configs = {}
            config_dir = cls._get_config_dir()

            mysql_config_path = os.path.join(config_dir, "mysql.yaml")

            if not os.path.exists(mysql_config_path):
                raise FileNotFoundError(f"MySQL 配置文件不存在: {mysql_config_path}")

            mysql_config = load_yaml(mysql_config_path)
            if not mysql_config:
                raise ValueError(f"MySQL 配置文件为空: {mysql_config_path}")

            # 从 mysql.yaml 读取 defaults 和 connections 段
            base_config = mysql_config.get("defaults", {}) or {}
            connections_raw = mysql_config.get("connections", {}) or {}

            if not connections_raw:
                raise ValueError(f"MySQL 配置文件中 connections 段为空: {mysql_config_path}")

            for connection_name, partial_config in connections_raw.items():
                if not isinstance(partial_config, dict):
                    log.warning(
                        f"连接 '{connection_name}' 配置格式错误，应为字典，已跳过"
                    )
                    continue

                merged = deep_merge(base_config, partial_config)
                cls._validate_connection_config(connection_name, merged)
                cls._configs[connection_name] = merged

            log.info(f"成功加载数据库配置，共 {len(cls._configs)} 个连接定义")

        return cls._configs

    @classmethod
    def _get_connection_config(cls, connection_name: str) -> Dict[str, Any]:
        """获取指定连接的配置"""
        configs = cls._load_configs()

        if connection_name not in configs:
            available_connections = list(configs.keys())
            raise ValueError(
                f"数据库连接 '{connection_name}' 未配置。可用连接: {available_connections}"
            )

        return configs[connection_name]

    @classmethod
    def get_db(cls, connection_name: str):
        """
        按连接名获取数据库实例，不存在则创建。

        Args:
            connection_name: 连接名称，如 'demo_db_test'

        Returns:
            MysqlDB: 数据库连接实例

        Example:
            db = DatabaseHelper.get_db('demo_db_test')
            users = db.select_all("SELECT * FROM user LIMIT 10")
        """
        db = get_mysql_db(connection_name)
        if db is None:
            config = cls._get_connection_config(connection_name)
            log.info(
                f"创建数据库连接: {connection_name} -> "
                f"{config.get('host')}:{config.get('port')}/{config.get('db')}"
            )
            db = create_mysql_db(connection_name, config)

        return db

    @classmethod
    def list_available_connections(cls) -> list[str]:
        """列出所有可用的数据库连接名称"""
        configs = cls._load_configs()
        return list(configs.keys())

    @classmethod
    def refresh_config(cls):
        """刷新配置缓存，重新加载配置文件"""
        cls._configs = None


def get_db(connection_name: str):
    """
    按连接名获取数据库实例。

    Args:
        connection_name: 连接名称，如 'demo_db_test'

    Returns:
        MysqlDB: 数据库连接实例

    Example:
        from lib.database.manager import get_db

        db = get_db('demo_db_test')
        user = db.select_one("SELECT * FROM user WHERE id = %s", (123,))
    """
    return DatabaseHelper.get_db(connection_name)


def cleanup_all_db_connections():
    """
    清理所有数据库连接。

    Note:
        通常在程序退出或测试清理时调用
    """
    clear_all_connections()
    DatabaseHelper.refresh_config()


__all__ = ["DatabaseHelper", "get_db", "cleanup_all_db_connections"]
