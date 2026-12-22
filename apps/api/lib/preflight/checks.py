"""预检检查项实现：配置可解析、HTTP / ES / MySQL 可连通。

设计约束（一期口径）：
- 不涉及登录：不读账号密码、不调用 login_biz、不校验 token。
- 不做业务断言：只判定「通不通、配没配」，不比对数据、不校验权限。
- 探活独立于业务连接池：用短超时临时连接，探完即关，避免污染
  `lib.database.manager` 的连接池与 `lib.es.manager` 的客户端缓存
  （业务侧 ES 超时是 120s、MySQL 连接超时是 30s，预检不能等这么久）。
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterable

import pymysql
import requests

from lib.config.config_utils import load_yaml
from lib.database.manager import deep_merge
from lib.database.resolver import resolve_connection_name
from lib.es.resolver import resolve_es_connection_name
from lib.log import logger as log
from lib.path import BASE_DIR
from lib.preflight.models import (
    CODE_CONFIG_MISSING,
    CODE_ES_UNREACHABLE,
    CODE_HTTP_UNREACHABLE,
    CODE_MYSQL_UNREACHABLE,
    LAYER_CONFIG,
    LAYER_ES,
    LAYER_HTTP,
    LAYER_MYSQL,
    STATUS_FAIL,
    STATUS_PASS,
    BizSpec,
    CheckResult,
)

# 探活超时（秒），可用环境变量覆盖，避免弱网环境误判
_DEFAULT_TIMEOUT = 5.0

# 2xx/3xx/4xx 都算网关可达；5xx 视为服务不可用
_HTTP_BAD_STATUS_FROM = 500

# ES 探活统一使用的版本探测超时
_ES_PROBE_PATHS = ("/", "/_cluster/health")

_DB_CONFIG_DIR = os.path.join(BASE_DIR, "config", "databases")


def _timeout_seconds() -> float:
    """读取预检超时，非法值回落默认。"""
    raw = (os.environ.get("AUTO_TEST_PREFLIGHT_TIMEOUT") or "").strip()
    if not raw:
        return _DEFAULT_TIMEOUT
    try:
        value = float(raw)
    except ValueError:
        return _DEFAULT_TIMEOUT
    return value if value > 0 else _DEFAULT_TIMEOUT


def _elapsed_ms(started: float) -> int:
    """将 perf_counter 起点换算为毫秒耗时。"""
    return int((time.perf_counter() - started) * 1000)


def _first_line(exc: BaseException) -> str:
    """取异常首行，作为报告里的一行结论。"""
    text = str(exc).strip() or exc.__class__.__name__
    return text.splitlines()[0][:300]


def _config_fail(biz_key: str, layer: str, target: str, detail: str) -> CheckResult:
    """构造一条配置失败的检查结果。"""
    return CheckResult(
        biz_key=biz_key,
        layer=layer,
        target=target,
        status=STATUS_FAIL,
        code=CODE_CONFIG_MISSING,
        detail=detail,
    )


def _load_physical(config_file: str, section: str, connection_name: str) -> dict:
    """读取 config/databases 下某个物理连接配置。

    Args:
        config_file: 配置文件名，如 mysql.yaml / es.yaml
        section: 段名，connections / defaults
        connection_name: 物理连接名

    Returns:
        该连接的配置字典；文件或连接不存在时返回空字典
    """
    data = load_yaml(os.path.join(_DB_CONFIG_DIR, config_file))
    if not data:
        return {}
    if section == "connection":
        return (data.get("connections") or {}).get(connection_name) or {}
    # section 为 defaults 时取公共默认值段，与物理连接再做深合并
    return data.get(section) or {}


def probe_http(biz_key: str, target: str, url: str, timeout: float) -> CheckResult:
    """探测一个 HTTP 前置是否可达。

    只看传输层与网关状态：连接异常 / 超时 / 5xx 判失败，
    4xx 说明网关已经应答，按通过处理。

    Args:
        biz_key: 归属业务线
        target: 被检查的配置键名
        url: 完整 base URL
        timeout: 超时秒数

    Returns:
        CheckResult
    """
    started = time.perf_counter()
    try:
        response = requests.get(url, timeout=timeout, allow_redirects=False)
    except requests.RequestException as exc:
        return CheckResult(
            biz_key=biz_key,
            layer=LAYER_HTTP,
            target=f"{target} {url}",
            status=STATUS_FAIL,
            code=CODE_HTTP_UNREACHABLE,
            detail=_first_line(exc),
            elapsed_ms=_elapsed_ms(started),
        )

    elapsed = _elapsed_ms(started)
    if response.status_code >= _HTTP_BAD_STATUS_FROM:
        return CheckResult(
            biz_key=biz_key,
            layer=LAYER_HTTP,
            target=f"{target} {url}",
            status=STATUS_FAIL,
            code=CODE_HTTP_UNREACHABLE,
            detail=f"HTTP {response.status_code}",
            elapsed_ms=elapsed,
        )
    return CheckResult(
        biz_key=biz_key,
        layer=LAYER_HTTP,
        target=f"{target} {url}",
        status=STATUS_PASS,
        detail=f"HTTP {response.status_code}",
        elapsed_ms=elapsed,
    )


def _es_error_status(exc: BaseException) -> int | None:
    """从 ES 客户端异常里提取 HTTP 状态码，兼容 6.x 与 8.x 的几种承载位置。

    Args:
        exc: 客户端抛出的异常

    Returns:
        状态码；取不到时返回 None
    """
    for attr in ("status_code", "status"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value

    meta = getattr(exc, "meta", None)
    status = getattr(meta, "status", None)
    if isinstance(status, int):
        return status

    info = getattr(exc, "info", None)
    if isinstance(info, dict):
        nested = info.get("status") or (info.get("error") or {}).get("status")
        if isinstance(nested, int):
            return nested

    # elasticsearch8 ApiError 的 args 形如 (403, 'security_exception', '...')
    if exc.args and isinstance(exc.args[0], int):
        return exc.args[0]

    return None


def probe_es(
    biz_key: str,
    logical_name: str,
    connection_name: str,
    timeout: float,
) -> CheckResult:
    """探测一个 ES 物理集群是否可应答。

    按 es_version 选择 8.x / 6.x 客户端，请求根路径做版本探测。
    401 / 403 说明「端口通、集群活着，但该账号无权看集群监控」——业务查询仍可能
    正常，因此判为可达并注明限制，不阻断跑测。

    Args:
        biz_key: 归属业务线
        logical_name: 逻辑连接名（用于展示）
        connection_name: 物理连接名
        timeout: 超时秒数

    Returns:
        CheckResult
    """
    started = time.perf_counter()
    config = _load_physical("es.yaml", "connection", connection_name)
    hosts = config.get("hosts") or []
    if not hosts:
        return CheckResult(
            biz_key=biz_key,
            layer=LAYER_ES,
            target=logical_name,
            status=STATUS_FAIL,
            code=CODE_CONFIG_MISSING,
            detail=f"ES 物理连接 {connection_name} 缺少 hosts",
            elapsed_ms=_elapsed_ms(started),
        )

    version = config.get("es_version", 8)
    try:
        version = int(version)
    except (TypeError, ValueError):
        version = 8
    auth = (config.get("username") or "", config.get("password") or "")
    verify = bool(config.get("verify_certs", False))

    client = None
    error_status: int | None = None
    try:
        if version == 6:
            from elasticsearch6 import Elasticsearch as Elasticsearch6

            client = Elasticsearch6(
                hosts=hosts, http_auth=auth, verify_certs=verify, timeout=timeout
            )
        else:
            from elasticsearch import Elasticsearch as Elasticsearch8

            client = Elasticsearch8(
                hosts=hosts, basic_auth=auth, verify_certs=verify, timeout=timeout
            )

        info = client.info()
        cluster_ok = True
        detail = f"ES {_es_version_number(info)}"
    except Exception as exc:  # noqa: BLE001 - 客户端版本差异大，统一按不可达处理
        error_status = _es_error_status(exc)
        cluster_ok = False
        detail = _first_line(exc)
    finally:
        _close_es_quietly(client)

    elapsed = _elapsed_ms(started)
    target = f"{logical_name} -> {connection_name}"

    if not cluster_ok and error_status in (401, 403):
        # 有应答即证明网络与认证链路通；仅权限不足以读取集群信息
        return CheckResult(
            biz_key=biz_key,
            layer=LAYER_ES,
            target=target,
            status=STATUS_PASS,
            detail=f"可达，但账号无集群监控权限（HTTP {error_status}）",
            elapsed_ms=elapsed,
        )

    if not cluster_ok:
        return CheckResult(
            biz_key=biz_key,
            layer=LAYER_ES,
            target=target,
            status=STATUS_FAIL,
            code=CODE_ES_UNREACHABLE,
            detail=detail,
            elapsed_ms=elapsed,
        )
    return CheckResult(
        biz_key=biz_key,
        layer=LAYER_ES,
        target=target,
        status=STATUS_PASS,
        detail=detail,
        elapsed_ms=elapsed,
    )


def _es_version_number(info: object) -> str:
    """从 ES info 响应里提取版本号，兼容 ES 6/8 的 attrs 与 dict 两种形态。

    Args:
        info: client.info() 的返回值

    Returns:
        版本号字符串，取不到时返回 "?"
    """
    raw: object = info
    if not isinstance(raw, dict):
        getter = getattr(raw, "get", None)
        if callable(getter):
            try:
                raw = getter("version", {})
            except Exception:  # noqa: BLE001 - 版本字段缺失不影响探活结论
                raw = {}
        else:
            raw = getattr(raw, "body", {}) or {}

    if isinstance(raw, dict):
        version = raw.get("version") or {}
        if isinstance(version, dict):
            return str(version.get("number") or "?")

    version_attr = getattr(raw, "version", None)
    number = getattr(version_attr, "number", None)
    return str(number or "?")


def _close_es_quietly(client: object) -> None:
    """关闭 ES 探活客户端，忽略关闭异常（ES 6 无 close）。"""
    if client is None:
        return
    try:
        if type(client).__module__.startswith("elasticsearch6"):
            client.transport.close()
        else:
            close = getattr(client, "close", None)
            if callable(close):
                close()
    except Exception:  # noqa: BLE001 - 关闭失败不影响预检结论
        pass


def probe_mysql(
    biz_key: str,
    logical_name: str,
    connection_name: str,
    timeout: float,
) -> CheckResult:
    """探测一个 MySQL 物理连接是否可建立并执行 SELECT 1。

    直接建短连接而不复用业务连接池，避免预检污染池状态与超时设置。

    Args:
        biz_key: 归属业务线
        logical_name: 逻辑库名（用于展示）
        connection_name: 物理连接名
        timeout: 超时秒数

    Returns:
        CheckResult
    """
    started = time.perf_counter()
    defaults = _load_physical("mysql.yaml", "defaults", connection_name)
    connection = _load_physical("mysql.yaml", "connection", connection_name)
    if not connection:
        return CheckResult(
            biz_key=biz_key,
            layer=LAYER_MYSQL,
            target=logical_name,
            status=STATUS_FAIL,
            code=CODE_CONFIG_MISSING,
            detail=f"MySQL 物理连接 {connection_name} 未配置",
            elapsed_ms=_elapsed_ms(started),
        )

    config = deep_merge(defaults, connection)
    connect_kwargs = {
        "host": config.get("host"),
        "port": int(config.get("port") or 3306),
        "user": config.get("user"),
        "password": config.get("password"),
        "database": config.get("db"),
        "charset": config.get("charset", "utf8mb4"),
        "connect_timeout": max(1, int(timeout)),
        "read_timeout": max(1, int(timeout)),
        "write_timeout": max(1, int(timeout)),
        "autocommit": True,
    }

    ok = False
    detail = ""
    try:
        conn = pymysql.connect(**connect_kwargs)
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        finally:
            conn.close()
        ok = True
        detail = f"{config.get('host')}:{config.get('port')}/{config.get('db')}"
    except Exception as exc:  # noqa: BLE001 - 连接/鉴权/网络错误统一按不可达处理
        detail = _first_line(exc)

    elapsed = _elapsed_ms(started)
    if not ok:
        log.warning(f"MySQL 预检失败 {connection_name}: {detail}")
        return CheckResult(
            biz_key=biz_key,
            layer=LAYER_MYSQL,
            target=f"{logical_name} -> {connection_name}",
            status=STATUS_FAIL,
            code=CODE_MYSQL_UNREACHABLE,
            detail=detail,
            elapsed_ms=elapsed,
        )
    return CheckResult(
        biz_key=biz_key,
        layer=LAYER_MYSQL,
        target=f"{logical_name} -> {connection_name}",
        status=STATUS_PASS,
        detail=detail,
        elapsed_ms=elapsed,
    )


def _read_env_value(biz_key: str, key: str) -> tuple[str, str]:
    """读取业务线当前环境下的配置值。

    Args:
        biz_key: 业务线标识
        key: env_settings 中的点号路径键

    Returns:
        (值, 错误信息) 二元组；读取失败时值为空串并给出错误首行
    """
    from lib.config.config_settings import cm

    try:
        biz_config = getattr(cm, biz_key)
        return str(biz_config.get_env(key, "") or "").strip(), ""
    except Exception as exc:  # noqa: BLE001 - 配置缺失/未加载统一转成可报告的错误文本
        return "", _first_line(exc)


def _check_http_config(biz_key: str, http_keys: Iterable[str], env: str) -> list[CheckResult]:
    """校验 HTTP 配置键存在且是合法 URL，返回检查结果列表。"""
    results: list[CheckResult] = []
    for key in http_keys:
        value, error = _read_env_value(biz_key, key)
        if error:
            results.append(_config_fail(biz_key, LAYER_CONFIG, key, error))
            continue
        if not value:
            results.append(
                _config_fail(biz_key, LAYER_CONFIG, key, f"环境 {env} 下 {key} 为空")
            )
            continue
        if not value.lower().startswith(("http://", "https://")):
            results.append(
                _config_fail(biz_key, LAYER_CONFIG, key, f"{key} 不是合法 URL: {value}")
            )
            continue
        results.append(
            CheckResult(
                biz_key=biz_key,
                layer=LAYER_CONFIG,
                target=key,
                status=STATUS_PASS,
                detail=value,
            )
        )
    return results


def _check_es_config(biz_key: str, logical_name: str, env: str) -> tuple[CheckResult, str | None]:
    """校验 ES 逻辑名在当前环境下能解析为物理连接。"""
    try:
        connection_name = resolve_es_connection_name(logical_name, env)
    except Exception as exc:  # noqa: BLE001 - 未注册 / 无环境映射统一记配置缺失
        return _config_fail(biz_key, LAYER_CONFIG, f"es:{logical_name}", _first_line(exc)), None
    return (
        CheckResult(
            biz_key=biz_key,
            layer=LAYER_CONFIG,
            target=f"es:{logical_name}",
            status=STATUS_PASS,
            detail=connection_name,
        ),
        connection_name,
    )


def _check_mysql_config(
    biz_key: str, logical_name: str, env: str
) -> tuple[CheckResult, str | None]:
    """校验 MySQL 逻辑库在当前环境下能解析为物理连接。"""
    try:
        connection_name = resolve_connection_name(logical_name, env)
    except Exception as exc:  # noqa: BLE001 - 未注册 / 无环境映射统一记配置缺失
        return (
            _config_fail(biz_key, LAYER_CONFIG, f"mysql:{logical_name}", _first_line(exc)),
            None,
        )
    return (
        CheckResult(
            biz_key=biz_key,
            layer=LAYER_CONFIG,
            target=f"mysql:{logical_name}",
            status=STATUS_PASS,
            detail=connection_name,
        ),
        connection_name,
    )


def _clone_for(probe: CheckResult, biz_key: str, target: str) -> CheckResult:
    """把一次物理探测结果复制给引用它的业务线，保留同一结论与耗时。

    Args:
        probe: 原始探测结果
        biz_key: 目标业务线
        target: 该业务线视角下的展示目标

    Returns:
        新的 CheckResult（不改动 probe 本身）
    """
    return CheckResult(
        biz_key=biz_key,
        layer=probe.layer,
        target=target,
        status=probe.status,
        code=probe.code,
        detail=probe.detail,
        elapsed_ms=probe.elapsed_ms,
    )


def run_checks(specs: Iterable[BizSpec], env: str) -> list[CheckResult]:
    """按声明执行配置校验与连通性探测。

    先做全部配置校验，再做连通性探测；同一物理目标只探一次，
    结果按引用它的业务线各复制一条，保证报告可按项目分组。

    Args:
        specs: 本次涉及的业务线声明
        env: 当前运行环境名

    Returns:
        全部检查结果（顺序：配置在前，连通性在后）
    """
    timeout = _timeout_seconds()
    config_results: list[CheckResult] = []
    http_targets: dict[str, list[tuple[str, str]]] = {}
    es_targets: dict[str, list[tuple[str, str]]] = {}
    mysql_targets: dict[str, list[tuple[str, str]]] = {}

    for spec in specs:
        biz_key = spec.biz_key
        config_results.extend(_check_http_config(biz_key, spec.http_keys, env))

        for logical_name in spec.es_logicals:
            result, connection_name = _check_es_config(biz_key, logical_name, env)
            config_results.append(result)
            if connection_name:
                es_targets.setdefault(connection_name, []).append((biz_key, logical_name))

        for logical_name in spec.mysql_logicals:
            result, connection_name = _check_mysql_config(biz_key, logical_name, env)
            config_results.append(result)
            if connection_name:
                mysql_targets.setdefault(connection_name, []).append((biz_key, logical_name))

        for key in spec.http_keys:
            passed = any(
                item.biz_key == biz_key
                and item.layer == LAYER_CONFIG
                and item.target == key
                and item.status == STATUS_PASS
                for item in config_results
            )
            if not passed:
                continue
            url, _ = _read_env_value(biz_key, key)
            http_targets.setdefault(url, []).append((biz_key, key))

    connectivity: list[CheckResult] = []
    for url, owners in http_targets.items():
        probe = probe_http(owners[0][0], owners[0][1], url, timeout)
        connectivity.extend(
            _clone_for(probe, biz_key, f"{key} {url}") for biz_key, key in owners
        )
    for connection_name, owners in es_targets.items():
        probe = probe_es(
            owners[0][0], owners[0][1], connection_name, timeout
        )
        connectivity.extend(
            _clone_for(probe, biz_key, f"{logical_name} -> {connection_name}")
            for biz_key, logical_name in owners
        )
    for connection_name, owners in mysql_targets.items():
        probe = probe_mysql(
            owners[0][0], owners[0][1], connection_name, timeout
        )
        connectivity.extend(
            _clone_for(probe, biz_key, f"{logical_name} -> {connection_name}")
            for biz_key, logical_name in owners
        )

    return config_results + connectivity
