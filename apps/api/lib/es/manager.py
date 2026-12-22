"""

项目级 Elasticsearch 管理器



按连接名显式获取 ES 客户端实例，配置来自 config/databases/es.yaml 的 connections 段。

与业务项目、pytest --env 无关，调用方自行决定使用哪个连接。

支持 ES 6.x（elasticsearch6）与 8.x（elasticsearch）按 es_version 自动选择客户端。

"""

from __future__ import annotations

import os
from typing import Any, Dict, Optional

from elasticsearch import Elasticsearch as Elasticsearch8

from lib.config.config_utils import load_yaml
from lib.log import logger as log
from lib.path import BASE_DIR

_REQUIRED_FIELDS = ("hosts", "username", "password")

_SUPPORTED_ES_VERSIONS = (6, 8)

# 统一 ES 读写超时（秒）。prod 重聚合单次查询可能超过客户端默认 10s，按最大超时统一放宽。
_ES_TIMEOUT_SECONDS = 120


def _to_dict(response: Any) -> Dict[str, Any]:
    """将 ES 客户端响应统一转换为 dict。"""

    if isinstance(response, dict):
        return response

    if hasattr(response, "body"):
        body = response.body

        if isinstance(body, dict):
            return body

        return dict(body)

    return dict(response)


def _normalize_es_version(config: Dict[str, Any]) -> int:
    """解析并校验连接配置中的 es_version，缺省为 8。"""

    raw_version = config.get("es_version", 8)

    if isinstance(raw_version, str) and raw_version.isdigit():
        raw_version = int(raw_version)

    if raw_version not in _SUPPORTED_ES_VERSIONS:
        raise ValueError(f"不支持的 es_version: {raw_version}，允许值: {list(_SUPPORTED_ES_VERSIONS)}")

    return raw_version


def _is_es6_client(es: Any) -> bool:
    """判断是否为 elasticsearch6 客户端实例。"""
    return type(es).__module__.startswith("elasticsearch6")


def _close_es_client(client: Any) -> None:
    """
    关闭 ES 客户端连接（兼容 6.x 与 8.x）。

    ES 6.x 无 client.close()，须通过 transport.close() 释放连接。
    """
    if _is_es6_client(client):
        client.transport.close()
        return

    close = getattr(client, "close", None)
    if callable(close):
        close()


class EsHelper:
    """Elasticsearch 辅助类，负责配置加载和客户端实例管理"""

    _configs: Optional[Dict[str, Any]] = None

    _clients: Dict[str, Any] = {}

    _config_dir: Optional[str] = None

    @classmethod
    def _get_config_dir(cls) -> str:
        """获取 ES 配置目录路径。"""

        if cls._config_dir is None:
            cls._config_dir = os.path.join(BASE_DIR, "config", "databases")

        return cls._config_dir

    @classmethod
    def _validate_connection_config(cls, connection_name: str, config: Dict[str, Any]) -> None:
        """校验连接配置是否包含必填字段。"""

        missing = [field for field in _REQUIRED_FIELDS if config.get(field) is None]

        if missing:
            raise ValueError(f"ES 连接 '{connection_name}' 配置不完整，缺少字段: {missing}")

        hosts = config.get("hosts")

        if not isinstance(hosts, list) or not hosts:
            raise ValueError(f"ES 连接 '{connection_name}' 的 hosts 必须为非空列表")

        _normalize_es_version(config)

    @classmethod
    def _load_configs(cls) -> Dict[str, Any]:
        """加载 ES 连接配置文件（es.yaml 的 connections 段）。"""

        if cls._configs is None:
            cls._configs = {}

            config_dir = cls._get_config_dir()

            config_path = os.path.join(config_dir, "es.yaml")

            if not os.path.exists(config_path):
                raise FileNotFoundError(f"ES 配置文件不存在: {config_path}")

            es_config = load_yaml(config_path)

            if not es_config:
                raise ValueError(f"ES 配置文件为空: {config_path}")

            connections_raw = es_config.get("connections", {}) or {}

            if not connections_raw:
                raise ValueError(f"ES 配置文件中 connections 段为空: {config_path}")

            for connection_name, partial_config in connections_raw.items():
                if not isinstance(partial_config, dict):
                    log.warning(f"ES 连接 '{connection_name}' 配置格式错误，应为字典，已跳过")

                    continue

                cls._validate_connection_config(connection_name, partial_config)

                cls._configs[connection_name] = partial_config

            log.info(f"成功加载 ES 配置，共 {len(cls._configs)} 个连接定义")

        return cls._configs

    @classmethod
    def _get_connection_config(cls, connection_name: str) -> Dict[str, Any]:
        """获取指定连接的配置。"""

        configs = cls._load_configs()

        if connection_name not in configs:
            available_connections = list(configs.keys())

            raise ValueError(f"ES 连接 '{connection_name}' 未配置。可用连接: {available_connections}")

        return configs[connection_name]

    @classmethod
    def _create_client(cls, connection_name: str, config: Dict[str, Any]) -> Any:
        """根据配置创建 Elasticsearch 客户端（6.x 或 8.x）。"""

        es_version = _normalize_es_version(config)

        verify_certs = config.get("verify_certs", True)

        auth = (config["username"], config["password"])

        if es_version == 6:
            from elasticsearch6 import Elasticsearch as Elasticsearch6

            client = Elasticsearch6(
                hosts=config["hosts"],
                http_auth=auth,
                verify_certs=verify_certs,
                timeout=_ES_TIMEOUT_SECONDS,
            )

        else:
            client = Elasticsearch8(
                hosts=config["hosts"],
                basic_auth=auth,
                verify_certs=verify_certs,
                timeout=_ES_TIMEOUT_SECONDS,
            )

        log.info(f"创建 ES 连接: {connection_name} (es_version={es_version}) -> {config['hosts']}")

        return client

    @classmethod
    def get_es(cls, connection_name: str) -> Any:
        """

        按连接名获取 ES 客户端，不存在则创建并缓存。



        Args:

            connection_name: 连接名称，如 'demo_es_test'



        Returns:

            官方 ES 客户端实例（6.x 或 8.x，由配置 es_version 决定）

        """

        if connection_name not in cls._clients:
            config = cls._get_connection_config(connection_name)

            cls._clients[connection_name] = cls._create_client(connection_name, config)

        return cls._clients[connection_name]

    @classmethod
    def list_available_connections(cls) -> list[str]:
        """列出所有可用的 ES 连接名称。"""

        configs = cls._load_configs()

        return list(configs.keys())

    @classmethod
    def refresh_config(cls) -> None:
        """刷新配置缓存，重新加载配置文件。"""

        cls._configs = None


def get_es(connection_name: str) -> Any:
    """

    按连接名获取 ES 客户端。



    Args:

        connection_name: 连接名称，如 'demo_es_test'



    Returns:

        官方 ES 客户端实例（6.x 或 8.x，由配置 es_version 决定）

    """

    return EsHelper.get_es(connection_name)


def es_search(
    es: Any,
    index: str,
    *,
    body: Optional[Dict[str, Any]] = None,
    **kwargs: Any,
) -> Dict[str, Any]:
    """

    执行 ES search 查询，返回完整响应 dict。



    支持 body 整包或官方 kwargs 传参；body 与 kwargs 同时存在时 kwargs 优先。

    """

    search_kwargs: Dict[str, Any] = {}

    if body is not None:
        search_kwargs.update(body)

    search_kwargs.update(kwargs)

    if _is_es6_client(es):
        response = es.search(index=index, body=search_kwargs)
    else:
        response = es.search(index=index, **search_kwargs)

    return _to_dict(response)


def es_count(
    es: Any,
    index: str,
    *,
    body: Optional[Dict[str, Any]] = None,
    **kwargs: Any,
) -> Dict[str, Any]:
    """
    执行 ES count 查询，返回完整响应 dict。

    支持 body 整包或官方 kwargs 传参；body 与 kwargs 同时存在时 kwargs 优先。
    """
    count_kwargs: Dict[str, Any] = {}

    if body is not None:
        count_kwargs.update(body)

    count_kwargs.update(kwargs)

    if _is_es6_client(es):
        response = es.count(index=index, body=count_kwargs)
    else:
        response = es.count(index=index, **count_kwargs)

    return _to_dict(response)


def es_aggregate(
    es: Any,
    index: str,
    aggs: Dict[str, Any],
    *,
    query: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """

    执行聚合查询（size=0），返回 aggregations 段。

    """

    search_kwargs: Dict[str, Any] = {"size": 0, "aggs": aggs}

    if query is not None:
        search_kwargs["query"] = query

    response = es_search(es, index=index, **search_kwargs)

    aggregations = response.get("aggregations")

    if aggregations is None:
        raise ValueError(f"ES search 响应中无 aggregations 字段: index={index}")

    return aggregations


def cleanup_all_es_connections() -> None:
    """

    关闭所有 ES 客户端并刷新配置缓存。



    Note:

        通常在程序退出或测试清理时调用。

    """

    for connection_name, client in EsHelper._clients.items():
        try:
            _close_es_client(client)

        except Exception as exc:
            log.warning(f"关闭 ES 连接 '{connection_name}' 失败: {exc}")

    EsHelper._clients.clear()

    EsHelper.refresh_config()


__all__ = [
    "EsHelper",
    "get_es",
    "es_search",
    "es_count",
    "es_aggregate",
    "cleanup_all_es_connections",
]
