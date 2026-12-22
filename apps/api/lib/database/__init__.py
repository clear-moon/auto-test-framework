"""
lib 数据库模块

提供数据库连接的工厂函数和实例管理能力，支持连接实例的缓存和复用。
"""

from threading import Lock
from typing import Any, Dict, Optional

from .mysql_db import MysqlDB

# 全局实例缓存，存储已创建的数据库连接实例
_db_instances: Dict[str, MysqlDB] = {}

# 线程锁，确保多线程环境下的实例创建安全
_lock = Lock()


def create_mysql_db(connection_name: str, config: Dict[str, Any]) -> MysqlDB:
    """
    创建并缓存MySQL数据库实例的工厂函数

    Args:
        connection_name (str): 连接名称，用作缓存的键
        config (Dict[str, Any]): 数据库连接配置，包含host、port、user、password等

    Returns:
        MysqlDB: 数据库连接实例

    Note:
        如果指定名称的实例已存在，将返回缓存的实例而不会重新创建
        这确保了相同连接名对应的是同一个连接池
    """
    with _lock:
        if connection_name not in _db_instances:
            _db_instances[connection_name] = MysqlDB(**config)
        return _db_instances[connection_name]


def get_mysql_db(connection_name: str) -> Optional[MysqlDB]:
    """
    获取已创建的数据库实例

    Args:
        connection_name (str): 连接名称

    Returns:
        Optional[MysqlDB]: 如果存在则返回数据库实例，否则返回None
    """
    return _db_instances.get(connection_name)


def clear_all_connections() -> None:
    """
    清理所有数据库连接实例

    Note:
        这个函数会调用每个连接的close_all_pools方法来关闭连接池
        然后清空实例缓存，通常在程序退出或测试清理时调用
    """
    with _lock:
        # 尝试关闭所有连接池
        for db_instance in _db_instances.values():
            try:
                # 调用连接池的关闭方法
                if hasattr(db_instance, "_pool"):
                    # 通过MysqlDB实例访问MySQLConnection的类方法
                    from .mysql_db import MySQLConnection

                    MySQLConnection.close_all_pools()
                    break  # 只需要调用一次类方法即可关闭所有池
            except Exception as e:
                # 记录错误但不中断清理过程
                print(f"警告：关闭数据库连接池时出错: {e}")

        # 清空实例缓存
        _db_instances.clear()


# 导出主要的类和函数
__all__ = [
    "MysqlDB",
    "create_mysql_db",
    "get_mysql_db",
    "clear_all_connections",
]
