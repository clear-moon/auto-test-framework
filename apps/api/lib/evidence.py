"""测试证据统一输出：日志双写 + Allure 附件。"""

from __future__ import annotations

import functools
import inspect
import json
from collections.abc import Mapping, Sequence, Set
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Callable, Literal, TypeVar

import allure

from lib.log import logger as log

Category = Literal["PYTEST", "HTTP", "ES", "MYSQL", "ASSERT", "CHECK"]
LogLevel = Literal["trace", "debug", "info", "success", "warning", "error", "critical"]

F = TypeVar("F", bound=Callable[..., Any])


@dataclass
class _EvidenceState:
    """单条用例内的证据上下文。"""

    nodeid: str = ""
    seq: int = 0
    roundtrip_seq: int | None = None


_state_var: ContextVar[_EvidenceState | None] = ContextVar("evidence_state", default=None)


def bind_test(nodeid: str) -> None:
    """
    绑定当前 pytest 用例 nodeid，重置序号计数器。

    Args:
        nodeid: pytest item.nodeid
    """
    _state_var.set(_EvidenceState(nodeid=nodeid))


def unbind_test() -> None:
    """解除当前用例证据上下文。"""
    _state_var.set(None)


def _get_state() -> _EvidenceState:
    """获取或惰性创建证据上下文。"""
    state = _state_var.get()
    if state is None:
        state = _EvidenceState()
        _state_var.set(state)
    return state


def begin_roundtrip() -> int:
    """
    开始一次 HTTP/ES 往返，返回本次往返序号（请求与响应共用）。

    Returns:
        往返序号
    """
    state = _get_state()
    state.seq += 1
    state.roundtrip_seq = state.seq
    return state.seq


def _next_seq() -> int:
    """为 MYSQL/ASSERT 等分配递增序号。"""
    state = _get_state()
    state.seq += 1
    state.roundtrip_seq = None
    return state.seq


def _resolve_seq(seq: int | None) -> int:
    """解析 emit 使用的序号。"""
    state = _get_state()
    if seq is not None:
        return seq
    if state.roundtrip_seq is not None:
        return state.roundtrip_seq
    return _next_seq()


def _format_payload(payload: Any, *, attachment_type: str) -> str:
    """将 payload 格式化为日志/附件文本。"""
    if attachment_type == "TEXT" and isinstance(payload, str):
        return payload
    try:
        return json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    except (TypeError, ValueError):
        return str(payload)


def _attach_safe(name: str, body: str, attachment_type: str) -> None:
    """挂 Allure 附件；无 Allure 上下文时静默跳过。"""
    try:
        if attachment_type == "TEXT":
            atype = allure.attachment_type.TEXT
        else:
            atype = allure.attachment_type.JSON
        allure.attach(body, name=name, attachment_type=atype)
    except Exception:
        pass


def emit(
    category: Category,
    title: str,
    payload: Any,
    *,
    seq: int | None = None,
    attachment_type: str = "JSON",
    attach: bool = True,
    level: LogLevel = "info",
) -> int:
    """
    统一输出测试证据到日志与 Allure。

    Args:
        category: 证据类别前缀
        title: 短标题（不含类别与序号）
        payload: 完整内容（dict/list 或 ASSERT 对照表字符串）
        seq: 显式序号；HTTP/ES 响应应传 begin_roundtrip 返回值
        attachment_type: JSON 或 TEXT
        attach: 是否挂 Allure 附件
        level: loguru 日志级别

    Returns:
        本条证据使用的序号
    """
    state = _get_state()
    resolved_seq = _resolve_seq(seq)
    body = _format_payload(payload, attachment_type=attachment_type)
    nodeid = state.nodeid

    log_fn = getattr(log, level, log.info)
    prefix = f"[{category}] #{resolved_seq}"
    if nodeid:
        prefix = f"{prefix} {nodeid}"
    log_fn(f"{prefix} | {title}\n{body}")

    if attach:
        attach_name = f"[{category}] #{resolved_seq} {title}"
        _attach_safe(attach_name, body, attachment_type)

    if state.roundtrip_seq == resolved_seq and seq is not None:
        state.roundtrip_seq = None

    return resolved_seq


# CHECK 载荷瘦身限制：防 CSV 选项列表等大参数灌满日志
_CHECK_STR_MAX_LEN = 200
_CHECK_SEQ_MAX_LEN = 20
_CHECK_DICT_MAX_KEYS = 20
_CHECK_MAX_DEPTH = 2

_DROP: Any = object()


def _slim_value(value: Any, *, depth: int = 0) -> Any:
    """
    CHECK 载荷瘦身：只保留 JSON 可直写的标量与简单容器。

    业务对象（Query / EsOracle / UserInfo 等非标量）返回 _DROP，由调用方丢弃键；
    字符串与容器超长时截断加省略标记，嵌套超深替换为 "<nested>"。
    """
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        if len(value) > _CHECK_STR_MAX_LEN:
            return value[:_CHECK_STR_MAX_LEN] + f"…(+{len(value) - _CHECK_STR_MAX_LEN})"
        return value
    if isinstance(value, dict):
        if depth >= _CHECK_MAX_DEPTH:
            return "<nested>"
        slimmed: dict[str, Any] = {}
        for idx, (key, item) in enumerate(value.items()):
            if idx >= _CHECK_DICT_MAX_KEYS:
                slimmed["…"] = f"+{len(value) - _CHECK_DICT_MAX_KEYS} keys"
                break
            item_slim = _slim_value(item, depth=depth + 1)
            if item_slim is not _DROP:
                slimmed[str(key)] = item_slim
        return slimmed
    if isinstance(value, (list, tuple, set, frozenset)) or isinstance(value, Set):
        items = list(value)
        kept = [_slim_value(item, depth=depth + 1) for item in items]
        kept = [item for item in kept if item is not _DROP]
        if len(kept) > _CHECK_SEQ_MAX_LEN:
            kept = kept[:_CHECK_SEQ_MAX_LEN] + [f"…(+{len(items) - _CHECK_SEQ_MAX_LEN})"]
        return kept
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        items = list(value)
        kept = [_slim_value(item, depth=depth + 1) for item in items]
        kept = [item for item in kept if item is not _DROP]
        if len(kept) > _CHECK_SEQ_MAX_LEN:
            kept = kept[:_CHECK_SEQ_MAX_LEN] + [f"…(+{len(items) - _CHECK_SEQ_MAX_LEN})"]
        return kept
    return _DROP


def emit_check(title: str, payload: Mapping[str, Any], *, level: LogLevel = "info") -> int:
    """
    输出 CHECK 证据（check_* 入参 / 派生样本），只写日志不挂 Allure 附件。

    payload 中非标量值（query / oracle / user_info 等业务对象）会被丢弃，
    超长字符串 / 容器截断，保证 debug.log 与 log.log 不被大参数灌满。

    Args:
        title: 短标题（如 "start check_xxx" / "seed"）
        payload: 参数字典（键值先经瘦身过滤）
        level: loguru 日志级别

    Returns:
        本条证据序号
    """
    slim: dict[str, Any] = {}
    for key, value in payload.items():
        slimmed = _slim_value(value)
        if slimmed is not _DROP:
            slim[str(key)] = slimmed
    return emit("CHECK", title, slim, attach=False, level=level)


def check_span(func: F) -> F:
    """
    公开 check_* 装饰器：入口打一行 [CHECK] start + 瘦身后的全部入参。

    只挂在 checks 模块的公开 check_* 上；不挂 Facade 与 _check_*，避免双打。
    位置参数与关键字参数统一按签名绑定，业务对象由 _slim_value 自动过滤。
    """

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            bound = inspect.signature(func).bind(*args, **kwargs)
            bound.apply_defaults()
            params: Mapping[str, Any] = dict(bound.arguments)
        except TypeError:
            params = kwargs
        emit_check(f"start {func.__name__}", params)
        return func(*args, **kwargs)

    return wrapper  # type: ignore[return-value]


def emit_assert(title: str, table: str) -> int:
    """
    输出 ASSERT 对照表到日志与 Allure；含 DIFF 行时按 error 级别落日志。

    Args:
        title: 附件短标题（不含类别与序号）
        table: 对照表全文

    Returns:
        本条证据序号
    """
    has_diff = any(line.rstrip().endswith("DIFF") for line in table.splitlines())
    level: LogLevel = "error" if has_diff else "success"
    return emit("ASSERT", title, table, attachment_type="TEXT", level=level)


__all__ = [
    "begin_roundtrip",
    "bind_test",
    "check_span",
    "emit",
    "emit_assert",
    "emit_check",
    "unbind_test",
]
