"""项目级 HTTP transport：统一响应结构、日志、Allure 附件与 generated 调用。"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Optional, Protocol, TypeVar

import httpx

from lib.config.config_settings import cm
from lib.evidence import begin_roundtrip, emit
from lib.log import logger as log

T = TypeVar("T")


@dataclass
class ApiHttpResponse:
    """
    Client 层统一响应。

    Attributes:
        status_code: HTTP 状态码
        elapsed: 耗时（秒）
        body: 响应 JSON 字典；非 JSON 时为空 dict
        raw_text: 原始响应文本
    """

    status_code: int
    elapsed: float
    body: dict[str, Any]
    raw_text: str = ""


def get_biz_api_base_url(
    biz_key: str,
    *,
    env_key: str = "api_base_url",
    missing_message: Optional[str] = None,
) -> str:
    """
    读取某 biz 的 base URL 配置（纯配置工具，不含 biz 专属知识）。

    Args:
        biz_key: 业务线标识（如 "demo"）
        env_key: 环境配置项键名，默认 "api_base_url"
        missing_message: 未配置时的报错文案；为空则用默认文案

    Returns:
        去掉尾部斜杠的 base URL。

    Raises:
        ValueError: 配置为空或未配置。
    """
    base_url = cm.get_biz(biz_key).get_env(env_key)
    if not base_url:
        raise ValueError(
            missing_message or f"{biz_key} 未配置 {env_key}，请检查 biz/{biz_key}/conf/env_settings.yaml"
        )
    return str(base_url).rstrip("/")


def resolve_access_token(
    biz_key: str,
    access_token: Optional[str],
    *,
    fallback: bool = True,
    fallback_env_key: str = "access_token",
) -> Optional[str]:
    """
    决策最终生效的 access token（纯配置工具，不含 biz 专属知识）。

    显式传入的 access_token 非空则优先返回；fallback=True 时再尝试读取
    biz 配置中的 fallback_env_key 兜底；fallback=False 则不兜底。
    读取异常或为空都返回 None，由调用方决定匿名 Client vs 认证 Client。

    Args:
        biz_key: 业务线标识
        access_token: 显式传入的访问令牌；为空则尝试回落
        fallback: 是否启用配置回落（默认启用）
        fallback_env_key: 回落读取的环境配置项键名，默认 "access_token"

    Returns:
        最终生效 token 字符串；无可用 token 时返回 None。
    """
    if access_token:
        return access_token
    if not fallback:
        return None
    try:
        token = cm.get_biz(biz_key).get_env(fallback_env_key)
    except Exception:
        return None
    return str(token) if token else None


class GeneratedClient(Protocol):
    """openapi-python-client 生成的 Client / AuthenticatedClient 最小协议。"""

    def get_httpx_client(self) -> httpx.Client:
        """返回底层 httpx 客户端。"""


class GeneratedResponseProtocol(Protocol[T]):
    """openapi-python-client sync_detailed 返回值最小协议。"""

    status_code: int
    content: bytes
    parsed: T | None


def _emit_http_request(
    request: httpx.Request,
    json_body: Optional[dict[str, Any]] = None,
) -> int:
    """记录 HTTP 请求证据，返回往返序号。"""
    seq = begin_roundtrip()
    emit(
        "HTTP",
        f"请求 {request.method} {request.url}",
        {
            "method": request.method,
            "url": str(request.url),
            "headers": dict(request.headers),
            "body": json_body,
        },
        seq=seq,
        # 全量 body 只落 debug.log（log.log 为 info 级）
        level="debug",
    )
    return seq


def _emit_http_response(
    response: httpx.Response,
    body: dict[str, Any],
    *,
    seq: int,
) -> None:
    """记录 HTTP 响应证据（与请求同序号）。"""
    response_body: Any = body if body else response.text
    elapsed = response.elapsed.total_seconds()
    emit(
        "HTTP",
        f"响应 {response.status_code} {response.request.method} {response.request.url}",
        {
            "method": response.request.method,
            "url": str(response.request.url),
            "status_code": response.status_code,
            "elapsed_seconds": elapsed,
            "body": response_body,
        },
        seq=seq,
        # 全量 body 只落 debug.log（log.log 为 info 级）
        level="debug",
    )


def _parse_response_json(response: httpx.Response) -> dict[str, Any]:
    """从 httpx 响应解析 JSON 字典。"""
    try:
        parsed = response.json()
        if isinstance(parsed, dict):
            return parsed
    except ValueError:
        pass
    return {}


def _api_http_from_httpx(response: httpx.Response, *, elapsed: float) -> ApiHttpResponse:
    """
    将 httpx 响应转为 ApiHttpResponse（始终使用 HTTP 原文 JSON）。

    Args:
        response: httpx 响应对象
        elapsed: 请求耗时（秒）

    Returns:
        ApiHttpResponse
    """
    body = _parse_response_json(response)
    return ApiHttpResponse(
        status_code=response.status_code,
        elapsed=elapsed,
        body=body,
        raw_text=response.text,
    )


def generated_response_to_api_http(
    gen_resp: GeneratedResponseProtocol[Any],
    *,
    elapsed: float,
) -> ApiHttpResponse:
    """
    将 openapi-python-client 的 Response 转为项目统一的 ApiHttpResponse。

    body 始终取自 HTTP 原文 JSON，不使用 parsed.to_dict()。

    Args:
        gen_resp: generated sync_detailed 返回值
        elapsed: 请求耗时（秒）

    Returns:
        ApiHttpResponse
    """
    body: dict[str, Any] = {}
    if gen_resp.content:
        try:
            parsed = json.loads(gen_resp.content)
            if isinstance(parsed, dict):
                body = parsed
        except (ValueError, UnicodeDecodeError):
            body = {}

    raw_text = ""
    if gen_resp.content:
        raw_text = gen_resp.content.decode(errors="replace")

    return ApiHttpResponse(
        status_code=int(gen_resp.status_code),
        elapsed=elapsed,
        body=body,
        raw_text=raw_text,
    )


def _install_request_tracing(
    httpx_client: httpx.Client,
) -> tuple[list[float], list[httpx.Response | None]]:
    """
    包装 httpx.Client.request，记录请求/响应日志并捕获耗时与最后一次响应。

    Args:
        httpx_client: 底层 httpx 客户端

    Returns:
        (elapsed_holder, last_response_holder) 两个单元素列表（闭包可变引用）
    """
    elapsed_holder = [0.0]
    last_response_holder: list[httpx.Response | None] = [None]
    original_request = httpx_client.request

    def traced_request(*args: Any, **kwargs: Any) -> httpx.Response:
        method = kwargs.get("method", args[0] if args else "")
        url = kwargs.get("url", args[1] if len(args) > 1 else "")
        json_body = kwargs.get("json")
        roundtrip_seq = 0
        try:
            if isinstance(json_body, dict):
                request = httpx_client.build_request(
                    str(method),
                    str(url),
                    json=json_body,
                    headers=kwargs.get("headers"),
                )
                roundtrip_seq = _emit_http_request(request, json_body)
            else:
                request = httpx_client.build_request(
                    str(method), str(url), headers=kwargs.get("headers")
                )
                roundtrip_seq = _emit_http_request(request)
        except Exception:
            pass

        try:
            response = original_request(*args, **kwargs)
        except Exception as exc:
            # 传输异常（超时/连接失败等）先落 error 证据再原样抛出，
            # 保证 log.log / 终端也能看到失败请求（成功请求全量 body 只在 debug.log）
            emit(
                "HTTP",
                f"异常 {method} {url}",
                {
                    "method": str(method),
                    "url": str(url),
                    "error": f"{type(exc).__name__}: {exc}",
                },
                seq=roundtrip_seq or None,
                level="error",
            )
            raise
        last_response_holder[0] = response
        elapsed_holder[0] = response.elapsed.total_seconds()
        if roundtrip_seq:
            _emit_http_response(response, _parse_response_json(response), seq=roundtrip_seq)
        return response

    httpx_client.request = traced_request  # type: ignore[method-assign]
    return elapsed_holder, last_response_holder


class HttpTransport:
    """
    共享 HTTP transport implementation。

    通过注入 per-biz Client factory，统一 generated 调用、日志与 Allure 附件。
    """

    def __init__(self, *, build_client: Callable[..., GeneratedClient]) -> None:
        """
        初始化 transport。

        Args:
            build_client: 构造 generated Client / AuthenticatedClient 的工厂函数
        """
        self._build_client = build_client

    def invoke_sync_detailed(
        self,
        sync_fn: Callable[..., GeneratedResponseProtocol[Any]],
        *,
        access_token: Optional[str] = None,
        timeout: float = 30.0,
        client_kwargs: Optional[dict[str, Any]] = None,
        **sync_kwargs: Any,
    ) -> ApiHttpResponse:
        """
        通过 generated sync_detailed 发请求，并统一返回 ApiHttpResponse。

        Args:
            sync_fn: generated 模块的 sync_detailed 函数
            access_token: 可选 Bearer token
            timeout: 超时秒数
            client_kwargs: 传给 build_client 的额外参数（如 with_finger）
            **sync_kwargs: 传给 sync_detailed 的参数（如 body）

        Returns:
            ApiHttpResponse
        """
        factory_kwargs = dict(client_kwargs or {})
        factory_kwargs.setdefault("timeout", timeout)
        if access_token is not None:
            factory_kwargs["access_token"] = access_token

        client = self._build_client(**factory_kwargs)
        httpx_client = client.get_httpx_client()
        elapsed_holder, last_response_holder = _install_request_tracing(httpx_client)

        try:
            gen_resp = sync_fn(client=client, **sync_kwargs)
        except Exception:
            last_response = last_response_holder[0]
            if last_response is None:
                raise
            log.warning("generated 响应解析失败，回落 HTTP 原文", exc_info=True)
            return _api_http_from_httpx(last_response, elapsed=elapsed_holder[0])

        return generated_response_to_api_http(gen_resp, elapsed=elapsed_holder[0])

    def post_json(
        self,
        path: str,
        *,
        json_body: dict[str, Any],
        access_token: Optional[str] = None,
        timeout: float = 30.0,
        client_kwargs: Optional[dict[str, Any]] = None,
    ) -> ApiHttpResponse:
        """
        使用生成 Client 的 httpx 会话发送 JSON POST。

        Args:
            path: 相对 api_base_url 的路径（以 / 开头）
            json_body: 请求体字典
            access_token: 可选 Bearer token
            timeout: 超时秒数
            client_kwargs: 传给 build_client 的额外参数

        Returns:
            ApiHttpResponse
        """
        factory_kwargs = dict(client_kwargs or {})
        factory_kwargs.setdefault("timeout", timeout)
        if access_token is not None:
            factory_kwargs["access_token"] = access_token

        client = self._build_client(**factory_kwargs)
        httpx_client = client.get_httpx_client()
        request = httpx_client.build_request("POST", path, json=json_body)
        roundtrip_seq = _emit_http_request(request, json_body)
        response = httpx_client.send(request)
        body = _parse_response_json(response)
        _emit_http_response(response, body, seq=roundtrip_seq)
        return ApiHttpResponse(
            status_code=response.status_code,
            elapsed=response.elapsed.total_seconds(),
            body=body,
            raw_text=response.text,
        )

    def get_json(
        self,
        path: str,
        *,
        access_token: Optional[str] = None,
        timeout: float = 30.0,
        client_kwargs: Optional[dict[str, Any]] = None,
    ) -> ApiHttpResponse:
        """
        使用生成 Client 的 httpx 会话发送 JSON GET。

        Args:
            path: 相对 api_base_url 的路径（以 / 开头）
            access_token: 可选 Bearer token
            timeout: 超时秒数
            client_kwargs: 传给 build_client 的额外参数

        Returns:
            ApiHttpResponse
        """
        factory_kwargs = dict(client_kwargs or {})
        factory_kwargs.setdefault("timeout", timeout)
        if access_token is not None:
            factory_kwargs["access_token"] = access_token

        client = self._build_client(**factory_kwargs)
        httpx_client = client.get_httpx_client()
        request = httpx_client.build_request("GET", path)
        roundtrip_seq = _emit_http_request(request)
        response = httpx_client.send(request)
        body = _parse_response_json(response)
        _emit_http_response(response, body, seq=roundtrip_seq)
        return ApiHttpResponse(
            status_code=response.status_code,
            elapsed=response.elapsed.total_seconds(),
            body=body,
            raw_text=response.text,
        )

    def post_multipart(
        self,
        path: str,
        *,
        files: Any,
        access_token: Optional[str] = None,
        timeout: float = 30.0,
        client_kwargs: Optional[dict[str, Any]] = None,
    ) -> ApiHttpResponse:
        """
        使用生成 Client 的 httpx 会话发送 multipart POST。

        不手动设置 Content-Type，由 httpx 根据 files 自动生成正确 boundary。

        Args:
            path: 相对 api_base_url 的路径（以 / 开头）
            files: httpx multipart files（如 generated Body.to_multipart()）
            access_token: 可选 Bearer token
            timeout: 超时秒数
            client_kwargs: 传给 build_client 的额外参数

        Returns:
            ApiHttpResponse
        """
        factory_kwargs = dict(client_kwargs or {})
        factory_kwargs.setdefault("timeout", timeout)
        if access_token is not None:
            factory_kwargs["access_token"] = access_token

        client = self._build_client(**factory_kwargs)
        httpx_client = client.get_httpx_client()
        request = httpx_client.build_request("POST", path, files=files)
        roundtrip_seq = _emit_http_request(request)
        response = httpx_client.send(request)
        body = _parse_response_json(response)
        _emit_http_response(response, body, seq=roundtrip_seq)
        return ApiHttpResponse(
            status_code=response.status_code,
            elapsed=response.elapsed.total_seconds(),
            body=body,
            raw_text=response.text,
        )


__all__ = [
    "ApiHttpResponse",
    "HttpTransport",
    "generated_response_to_api_http",
    "get_biz_api_base_url",
    "resolve_access_token",
]
