"""预检检查项与编排的单元测试（不依赖真实网络/数据库）。"""

from __future__ import annotations

import pytest

from lib.preflight import checks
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
    STATUS_WARN,
    BizSpec,
    CheckResult,
)
from lib.preflight.runner import build_report


class _FakeResponse:
    """requests.get 的替身响应。"""

    def __init__(self, status_code: int) -> None:
        self.status_code = status_code


def test_probe_http_pass_and_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    """4xx 视为网关可达，连接异常视为不可达。"""
    monkeypatch.setattr(checks.requests, "get", lambda *a, **k: _FakeResponse(404))
    ok = checks.probe_http("demo", "api_base_url", "https://x.example", 1)
    assert ok.status == STATUS_PASS
    assert ok.layer == LAYER_HTTP

    def boom(*_args, **_kwargs):
        raise checks.requests.ConnectTimeout("connect timeout")

    monkeypatch.setattr(checks.requests, "get", boom)
    bad = checks.probe_http("demo", "api_base_url", "https://x.example", 1)
    assert bad.status == STATUS_FAIL
    assert bad.code == CODE_HTTP_UNREACHABLE


def test_probe_http_5xx_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """5xx 说明服务自身不可用，判失败。"""
    monkeypatch.setattr(checks.requests, "get", lambda *a, **k: _FakeResponse(503))
    result = checks.probe_http("demo", "api_base_url", "https://x.example", 1)
    assert result.status == STATUS_FAIL
    assert "503" in result.detail


def test_probe_es_unknown_hosts_is_config_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """物理连接不存在时记为配置缺失，而不是不可达。"""
    monkeypatch.setattr(checks, "_load_physical", lambda *a, **k: {})
    result = checks.probe_es("demo", "demo_es", "missing_conn", 1)
    assert result.status == STATUS_FAIL
    assert result.code == CODE_CONFIG_MISSING


def test_probe_es_client_error_is_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    """客户端无法应答时记为 ES 不可达。"""
    monkeypatch.setattr(
        checks, "_load_physical", lambda *a, **k: {"hosts": ["http://127.0.0.1:1"]}
    )

    class _Boom:
        """模拟 ES 客户端连接失败。"""

        def __init__(self, **_kwargs) -> None:
            pass

        def info(self):
            raise ConnectionError("connection refused")

        def close(self) -> None:
            pass

    monkeypatch.setattr("elasticsearch.Elasticsearch", _Boom)
    result = checks.probe_es("demo", "demo_es", "demo_es_test", 1)
    assert result.status == STATUS_FAIL
    assert result.code == CODE_ES_UNREACHABLE


def test_probe_es_403_is_reachable_without_monitor_rights(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """401/403 说明集群有应答，判为可达，不阻断跑测。"""
    monkeypatch.setattr(
        checks, "_load_physical", lambda *a, **k: {"hosts": ["http://127.0.0.1:1"]}
    )

    class _Forbidden(Exception):
        """模拟 ES 权限异常，args 携带状态码。"""

        def __init__(self) -> None:
            super().__init__(403, "security_exception", "unauthorized")

    class _Boom:
        """模拟 ES 客户端返回 403。"""

        def __init__(self, **_kwargs) -> None:
            pass

        def info(self):
            raise _Forbidden()

        def close(self) -> None:
            pass

    monkeypatch.setattr("elasticsearch.Elasticsearch", _Boom)
    result = checks.probe_es("demo", "demo_es", "demo_es_prod", 1)
    assert result.status == STATUS_PASS
    assert "403" in result.detail


def test_probe_mysql_missing_connection_is_config_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """MySQL 物理连接缺失记为配置缺失。"""
    monkeypatch.setattr(checks, "_load_physical", lambda *a, **k: {})
    result = checks.probe_mysql("demo", "demo_db", "nope", 1)
    assert result.status == STATUS_FAIL
    assert result.code == CODE_CONFIG_MISSING


def test_probe_mysql_error_is_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    """连接异常记为 MySQL 不可达。"""
    monkeypatch.setattr(
        checks,
        "_load_physical",
        lambda _file, section, _name: {"host": "127.0.0.1", "port": 1, "user": "u", "password": "p", "db": "d"}
        if section == "connection"
        else {},
    )
    monkeypatch.setattr(
        checks.pymysql, "connect", lambda **_kwargs: (_ for _ in ()).throw(OSError("refused"))
    )
    result = checks.probe_mysql("demo", "demo_db", "x_test", 1)
    assert result.status == STATUS_FAIL
    assert result.code == CODE_MYSQL_UNREACHABLE


def test_run_checks_config_first_and_dedup(monkeypatch: pytest.MonkeyPatch) -> None:
    """同物理目标只探一次；配置项排在连通性之前。"""
    calls: list[str] = []

    monkeypatch.setattr(
        checks,
        "_check_http_config",
        lambda biz, keys, env: [
            CheckResult(biz_key=biz, layer=LAYER_CONFIG, target=k, status=STATUS_PASS, detail="https://x")
            for k in keys
        ],
    )
    monkeypatch.setattr(
        checks,
        "_check_es_config",
        lambda biz, name, env: (
            CheckResult(biz_key=biz, layer=LAYER_CONFIG, target=f"es:{name}", status=STATUS_PASS, detail="conn"),
            "shared_conn",
        ),
    )
    monkeypatch.setattr(
        checks,
        "_check_mysql_config",
        lambda biz, name, env: (
            CheckResult(biz_key=biz, layer=LAYER_CONFIG, target=f"mysql:{name}", status=STATUS_PASS, detail="conn"),
            "shared_db",
        ),
    )
    monkeypatch.setattr(checks, "_read_env_value", lambda biz, key: ("https://x", ""))

    def fake_es(biz, logical, conn, timeout):
        calls.append(f"es:{conn}")
        return CheckResult(biz_key=biz, layer=LAYER_ES, target=logical, status=STATUS_PASS)

    def fake_mysql(biz, logical, conn, timeout):
        calls.append(f"mysql:{conn}")
        return CheckResult(biz_key=biz, layer=LAYER_MYSQL, target=logical, status=STATUS_PASS)

    monkeypatch.setattr(checks, "probe_es", fake_es)
    monkeypatch.setattr(checks, "probe_mysql", fake_mysql)
    monkeypatch.setattr(
        checks,
        "probe_http",
        lambda biz, key, url, timeout: CheckResult(
            biz_key=biz, layer=LAYER_HTTP, target=key, status=STATUS_PASS
        ),
    )

    specs = [
        BizSpec("demo", ("api_base_url",), ("demo_es",), ("demo_db",)),
        BizSpec("demo_b", ("api_base_url",), ("demo_es",), ("demo_db",)),
    ]
    results = checks.run_checks(specs, "test")

    # ES / MySQL / HTTP 都按物理目标去重，各探一次，再按项目各记一行
    assert calls.count("es:shared_conn") == 1
    assert calls.count("mysql:shared_db") == 1
    es_rows = [item for item in results if item.layer == LAYER_ES]
    assert {item.biz_key for item in es_rows} == {"demo", "demo_b"}
    assert all(item.status == STATUS_PASS for item in es_rows)
    mysql_rows = [item for item in results if item.layer == LAYER_MYSQL]
    assert len(mysql_rows) == 2
    assert len([item for item in results if item.layer == LAYER_CONFIG]) == 6


def test_build_report_marks_missing_spec_as_warn(monkeypatch: pytest.MonkeyPatch) -> None:
    """声明为空的业务线给出 warn，不算阻断。"""
    monkeypatch.setattr(
        "lib.preflight.runner.load_specs",
        lambda biz_keys: ([BizSpec("demo_cms")], []),
    )
    monkeypatch.setattr("lib.preflight.runner.run_checks", lambda specs, env: [])

    report = build_report(["demo_cms"], "test")
    assert report.ok is True
    assert report.results[0].status == STATUS_WARN


def test_build_report_invalid_spec_blocks(monkeypatch: pytest.MonkeyPatch) -> None:
    """声明非法要阻断，并给出 SPEC_INVALID。"""
    monkeypatch.setattr(
        "lib.preflight.runner.load_specs",
        lambda biz_keys: ([], [("demo", "结构错误")]),
    )
    monkeypatch.setattr("lib.preflight.runner.run_checks", lambda specs, env: [])

    report = build_report(["demo"], "test")
    assert report.ok is False
    assert "SPEC_INVALID" in report.failure_codes()
