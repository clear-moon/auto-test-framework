"""
逻辑 ES 连接名与环境解析

将逻辑 ES 连接名 + 运行环境解析为 es.yaml 的 connections 段中的物理连接名，
再委托 lib.es.manager.get_es 获取客户端实例。
"""

from __future__ import annotations

import os
from typing import Any, Dict, Optional

from lib.config.config_utils import load_yaml
from lib.path import BASE_DIR

from lib.es.manager import es_aggregate, es_count, es_search, get_es


class LogicalEsResolver:
    """逻辑 ES 连接配置加载与环境解析"""

    _configs: Optional[Dict[str, Dict[str, str]]] = None
    _config_dir: Optional[str] = None

    @classmethod
    def _get_config_dir(cls) -> str:
        """获取 ES 配置目录路径。"""
        if cls._config_dir is None:
            cls._config_dir = os.path.join(BASE_DIR, "config", "databases")
        return cls._config_dir

    @classmethod
    def _load_configs(cls) -> Dict[str, Dict[str, str]]:
        """加载逻辑 ES 连接映射配置（es.yaml 的 logical 段）。"""
        if cls._configs is None:
            config_path = os.path.join(cls._get_config_dir(), "es.yaml")
            if not os.path.exists(config_path):
                raise FileNotFoundError(f"ES 配置文件不存在: {config_path}")

            es_config = load_yaml(config_path)
            if not es_config:
                raise ValueError(f"ES 配置文件为空: {config_path}")

            raw = es_config.get("logical", {}) or {}
            if not raw:
                raise ValueError(f"ES 配置文件中 logical 段为空: {config_path}")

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
        """刷新配置缓存，重新加载配置文件。"""
        cls._configs = None

    @classmethod
    def resolve_connection_name(cls, logical_name: str, env: str) -> str:
        """
        将逻辑 ES 连接名与运行环境解析为物理连接名。

        Args:
            logical_name: 逻辑 ES 连接名，如 demo_es
            env: 运行环境，如 test、beta

        Returns:
            es.yaml 的 connections 段中注册的物理连接名

        Raises:
            ValueError: 逻辑连接未注册或该环境无映射
        """
        configs = cls._load_configs()
        if logical_name not in configs:
            available = list(configs.keys())
            raise ValueError(
                f"逻辑 ES 连接 '{logical_name}' 未配置。可用逻辑连接: {available}"
            )

        env_map = configs[logical_name]
        normalized_env = env.lower()
        env_connections = {key.lower(): value for key, value in env_map.items()}
        if normalized_env not in env_connections:
            available_envs = sorted(env_map.keys())
            raise ValueError(
                f"逻辑 ES 连接 '{logical_name}' 在环境 '{env}' 下无连接映射。"
                f"可用环境: {available_envs}"
            )

        return env_connections[normalized_env]


def resolve_es_connection_name(logical_name: str, env: str) -> str:
    """
    逻辑 ES 连接名 + 环境 -> 物理连接名（不创建连接）。

    Args:
        logical_name: 逻辑 ES 连接名，如 demo_es
        env: 运行环境，如 test、beta

    Returns:
        es.yaml 的 connections 段中注册的物理连接名
    """
    return LogicalEsResolver.resolve_connection_name(logical_name, env)


def get_es_for_env(logical_name: str, env: str | None = None):
    """
    按逻辑 ES 连接名与运行环境获取 ES 客户端。

    env 省略时从 cm.get_current_env() 读取（适用于 pytest --env）。

    Args:
        logical_name: 逻辑 ES 连接名，如 demo_es
        env: 运行环境；省略则使用当前 pytest/脚本初始化环境

    Returns:
        Elasticsearch: 官方 ES 客户端实例
    """
    if env is None:
        from lib.config.config_settings import cm

        env = cm.get_current_env()

    connection_name = resolve_es_connection_name(logical_name, env)
    try:
        return get_es(connection_name)
    except ValueError as exc:
        raise ValueError(
            f"逻辑 ES 连接 '{logical_name}' 在环境 '{env}' 解析为连接 '{connection_name}'，"
            f"但物理连接不可用: {exc}"
        ) from exc


class EsConnectionShell:
    """
    逻辑 ES 连接壳：按逻辑名与环境延迟解析客户端，统一 search/count/aggregate 调用。

    业务层只持有逻辑连接名，不直接接触 ES 6/8 客户端或 invocation 差异。
    """

    def __init__(self, logical_name: str, env: str | None = None) -> None:
        """
        初始化连接壳。

        Args:
            logical_name: 逻辑 ES 连接名，如 demo_es
            env: 运行环境；省略则在使用时从 cm.get_current_env() 解析
        """
        self._logical_name = logical_name
        self._env = env
        self._client: Any | None = None

    @property
    def logical_name(self) -> str:
        """逻辑 ES 连接名。"""
        return self._logical_name

    def _get_client(self) -> Any:
        """延迟获取 ES 客户端，避免 import 阶段依赖尚未初始化的 cm。"""
        if self._client is None:
            self._client = get_es_for_env(self._logical_name, self._env)
        return self._client

    def search(
        self,
        index: str,
        *,
        body: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        执行 ES search 查询，返回完整响应 dict。

        Args:
            index: ES 索引名
            body: 查询体整包（ES 6 风格）
            **kwargs: 额外 search 参数；与 body 同时存在时 kwargs 优先

        Returns:
            完整 ES 响应 dict
        """
        return es_search(self._get_client(), index, body=body, **kwargs)

    def count(
        self,
        index: str,
        *,
        body: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        执行 ES count 查询，返回完整响应 dict。

        Args:
            index: ES 索引名
            body: 查询体整包（ES 6 风格）
            **kwargs: 额外 count 参数；与 body 同时存在时 kwargs 优先

        Returns:
            完整 ES 响应 dict
        """
        return es_count(self._get_client(), index, body=body, **kwargs)

    def aggregate(
        self,
        index: str,
        aggs: dict[str, Any],
        *,
        query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        执行聚合查询（size=0），返回 aggregations 段。

        Args:
            index: ES 索引名
            aggs: 聚合 DSL
            query: 可选过滤 query

        Returns:
            aggregations 字典
        """
        return es_aggregate(self._get_client(), index, aggs, query=query)


__all__ = [
    "EsConnectionShell",
    "LogicalEsResolver",
    "get_es_for_env",
    "resolve_es_connection_name",
]
