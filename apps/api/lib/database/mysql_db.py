from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional, Union

import pymysql
from dbutils.pooled_db import PooledDB

from lib.evidence import emit
from lib.log import logger as log


class MySQLConnection:
    """MySQL连接池管理类"""

    _pools: Dict[str, PooledDB] = {}

    @classmethod
    def get_pool(
        cls, pool_config: Optional[Dict[str, Any]] = None, **db_config
    ) -> PooledDB:
        """获取或创建数据库连接池"""
        pool_key = (
            f"{db_config.get('host')}:{db_config.get('port')}:{db_config.get('db')}"
        )

        if pool_key not in cls._pools:
            log.info(f"为 {pool_key} 创建新的数据库连接池...")
            default_pool_config = {
                "maxconnections": 10,
                "mincached": 2,
                "maxcached": 5,
                "blocking": True,
                "reset": True,
                "ping": 1,
            }
            if pool_config:
                default_pool_config.update(pool_config)

            cls._pools[pool_key] = PooledDB(
                creator=pymysql, **default_pool_config, **db_config
            )
        return cls._pools[pool_key]

    @classmethod
    def close_all_pools(cls) -> None:
        """关闭所有连接池，通常在程序退出时调用"""
        log.info("关闭所有数据库连接池...")
        for pool in cls._pools.values():
            pool.close()
        cls._pools.clear()


def _quote_db_name(db: str) -> str:
    """将库名转为反引号包裹的 MySQL 标识符，内部反引号按 `` 转义，防标识符注入。"""
    return "`" + db.replace("`", "``") + "`"


class MysqlDB:
    """
    MySQL数据库操作类，通过连接池高效、安全地管理连接。
    每次数据库操作都会从池中获取连接，并在完成后自动归还，确保资源隔离和释放。
    """

    def __init__(
        self,
        host: str,
        port: int,
        user: str,
        password: str,
        db: str,
        charset: str = "utf8mb4",
        auto_commit: bool = True,
        pool_config: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        """初始化时，指定默认数据库和连接池配置"""
        self.connection_params = {
            "host": host,
            "port": port,
            "user": user,
            "password": password,
            "db": db,
            "charset": charset,
            "autocommit": auto_commit,
            **kwargs,
        }
        self._pool = MySQLConnection.get_pool(pool_config, **self.connection_params)
        log.info(f"MysqlDB 实例已初始化，默认连接到 {host}:{port}/{db}")

    @property
    def default_db(self) -> str:
        """返回连接配置里的默认库名（可能与逻辑库名不同，如 demo_db -> demo-db）。"""
        return self.connection_params["db"]

    @contextmanager
    def get_cursor(
        self, db: Optional[str] = None
    ) -> Iterator[pymysql.cursors.DictCursor]:
        """
        上下文管理器，用于获取连接和游标。
        支持在单次操作中临时切换数据库，确保操作完成后恢复默认数据库。

        切库经游标执行标准 USE 语句实现：DBUtils 3.x 的 SteadyDBConnection
        不透传 select_db，直接调用会抛 AttributeError。
        """
        connection = None
        db_switched = False
        default_db = self.connection_params["db"]
        try:
            connection = self._pool.connection()

            with connection.cursor(pymysql.cursors.DictCursor) as cursor:
                # 只有当指定的数据库与默认数据库不同时才切换
                if db and db != default_db:
                    cursor.execute(f"USE {_quote_db_name(db)}")
                    db_switched = True
                    log.debug(f"临时切换数据库: {default_db} -> {db}")

                yield cursor

        except Exception as e:
            if connection:
                connection.rollback()
            log.error(f"数据库操作异常: {e}")
            raise
        finally:
            if connection:
                # 恢复到默认数据库，确保连接池中的连接状态一致
                if db_switched:
                    try:
                        with connection.cursor() as restore_cursor:
                            restore_cursor.execute(f"USE {_quote_db_name(default_db)}")
                        log.debug(
                            f"恢复默认数据库: {db} -> {default_db}"
                        )
                    except Exception as restore_error:
                        log.warning(f"恢复默认数据库失败: {restore_error}")

                connection.close()  # 归还连接到池

    def execute(
        self,
        query: str,
        params: Union[tuple, dict, None] = None,
        db: Optional[str] = None,
        fetch: bool = True,
    ) -> Dict[str, Any]:
        """
        执行SQL查询的核心方法。

        :param query: SQL语句
        :param params: 参数
        :param db: 临时切换的目标数据库名
        :param fetch: 是否获取查询结果
        :return:
          - rows_affected: 影响行数
          - result: 查询结果
        """
        with self.get_cursor(db=db) as cursor:
            effective_db = db or self.connection_params["db"]
            try:
                # params 直传：None 时 pymysql 跳过 % 格式化，
                # 传空元组会使含字面量 % 的 SQL（如 LIKE 'xx%'）报错
                rows_affected = cursor.execute(query, params)
                result = cursor.fetchall() if fetch else []
                emit(
                    "MYSQL",
                    f"执行成功 {effective_db}",
                    {
                        "db": effective_db,
                        "sql": query,
                        "params": params,
                        "rows_affected": rows_affected,
                        "result": result,
                    },
                    # 全量结果只落 debug.log（log.log 为 info 级）
                    level="debug",
                )
                return {"rows_affected": rows_affected, "result": result}
            except pymysql.MySQLError as e:
                emit(
                    "MYSQL",
                    f"执行失败 {effective_db}",
                    {
                        "db": effective_db,
                        "sql": query,
                        "params": params,
                        "error": str(e),
                    },
                )
                log.error(
                    f"SQL执行失败 - DB: {effective_db} | 语句: {query} | 错误: {e}"
                )
                raise

    def select_one(
        self,
        query: str,
        params: Union[tuple, dict, None] = None,
        db: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """查询单条记录"""
        res = self.execute(query, params, db=db)
        return res["result"][0] if res["result"] else None

    def select_all(
        self,
        query: str,
        params: Union[tuple, dict, None] = None,
        db: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """查询多条记录"""
        res = self.execute(query, params, db=db)
        return res["result"]

    # insert, update, delete 方法也类似地添加 db 参数
    def insert(self, table: str, data: Dict[str, Any], db: Optional[str] = None) -> int:
        """插入数据"""
        columns = ", ".join(f"`{k}`" for k in data.keys())
        placeholders = ", ".join(["%s"] * len(data))
        query = f"INSERT INTO `{table}` ({columns}) VALUES ({placeholders})"
        res = self.execute(query, tuple(data.values()), db=db, fetch=False)
        return res["rows_affected"]

    def update_many(
        self,
        table: str,
        data: Dict[str, Any],
        where: str,
        where_params: Union[tuple, dict, None] = None,
        db: Optional[str] = None,
    ) -> int:
        """更新数据"""
        set_clause = ", ".join([f"`{k}` = %s" for k in data.keys()])
        query = f"UPDATE `{table}` SET {set_clause} WHERE {where}"

        # 确保 where_params 是元组，以便拼接
        if where_params is None:
            w_params = ()
        elif isinstance(where_params, (list, tuple)):
            w_params = tuple(where_params)
        else:
            w_params = (where_params,)  # 兼容单个参数的情况

        params = tuple(data.values()) + w_params
        res = self.execute(query, params, db=db, fetch=False)
        return res["rows_affected"]

    def update_one(
        self,
        table: str,
        data: Dict[str, Any],
        where: str,
        where_params: Union[tuple, dict, None] = None,
        db: Optional[str] = None,
    ) -> int:
        """
        更新单条数据

        :param table: 表名
        :param data: 要更新的数据字典
        :param where: WHERE条件
        :param where_params: WHERE条件的参数
        :param db: 临时切换的目标数据库名
        :return: 影响的行数（应该为1）
        :raises ValueError: 当影响行数不为1时抛出异常
        """
        rows_affected = self.update_many(table, data, where, where_params, db=db)

        if rows_affected == 0:
            raise ValueError(f"未找到匹配的记录进行更新：表 {table}, 条件 {where}")
        elif rows_affected > 1:
            raise ValueError(
                f"更新了多条记录（{rows_affected}条），预期只更新1条：表 {table}, 条件 {where}"
            )

        return rows_affected

    def delete_many(
        self,
        table: str,
        where: str,
        params: Union[tuple, dict, None] = None,
        db: Optional[str] = None,
    ) -> int:
        """删除数据

        :param table: 表名
        :param where: WHERE条件
        :param params: WHERE条件的参数
        :param db: 临时切换的目标数据库名
        :return: 影响的行数
        """

        query = f"DELETE FROM `{table}` WHERE {where}"
        res = self.execute(query, params, db=db, fetch=False)
        return res["rows_affected"]

    def delete_one(
        self,
        table: str,
        where: str,
        params: Union[tuple, dict, None] = None,
        db: Optional[str] = None,
    ) -> int:
        """
        删除单条数据

        :param table: 表名
        :param where: WHERE条件
        :param params: WHERE条件的参数
        :param db: 临时切换的目标数据库名
        :return: 影响的行数（应该为1）
        :raises ValueError: 当影响行数不为1时抛出异常
        """
        rows_affected = self.delete_many(table, where, params, db=db)

        if rows_affected == 0:
            raise ValueError(f"未找到匹配的记录进行删除：表 {table}, 条件 {where}")
        elif rows_affected > 1:
            raise ValueError(
                f"删除了多条记录（{rows_affected}条），预期只删除1条：表 {table}, 条件 {where}"
            )

        return rows_affected

    def __enter__(self):
        """支持上下文管理器"""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器退出"""
        # 连接池管理连接，这里不需要特殊处理
        return False
