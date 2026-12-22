"""通用响应断言：统一校验 HTTP 状态码与业务信封（code / message / data）。"""

from __future__ import annotations

from typing import Any

from lib.http_transport import ApiHttpResponse


def assert_success(resp: ApiHttpResponse, *, expected_status: int = 200) -> dict[str, Any]:
    """断言请求成功并返回业务 data。

    Args:
        resp: ApiHttpResponse
        expected_status: 期望的 HTTP 状态码

    Returns:
        响应体 data 字段
    """
    assert resp.status_code == expected_status, (
        f"期望 HTTP {expected_status}，实际 {resp.status_code}，body={resp.body}"
    )
    body = resp.body or {}
    assert body.get("code") == 0, f"期望业务 code=0，实际 body={body}"
    assert body.get("message") == "ok", f"期望 message=ok，实际 body={body}"
    return body.get("data")


def assert_error(
    resp: ApiHttpResponse,
    *,
    expected_status: int,
    expected_code: int | None = None,
    message_contains: str | None = None,
) -> dict[str, Any]:
    """断言请求失败并返回业务信封。

    Args:
        resp: ApiHttpResponse
        expected_status: 期望的 HTTP 状态码
        expected_code: 期望的业务 code（默认等于 HTTP 状态码）
        message_contains: 期望 message 包含的片段

    Returns:
        响应体 dict
    """
    assert resp.status_code == expected_status, (
        f"期望 HTTP {expected_status}，实际 {resp.status_code}，body={resp.body}"
    )
    body = resp.body or {}
    expected_code = expected_status if expected_code is None else expected_code
    assert body.get("code") == expected_code, f"期望业务 code={expected_code}，实际 body={body}"
    if message_contains is not None:
        assert message_contains in str(body.get("message", "")), (
            f"期望 message 包含 {message_contains!r}，实际 body={body}"
        )
    assert body.get("data") is None, f"失败响应 data 应为 null，实际 body={body}"
    return body
