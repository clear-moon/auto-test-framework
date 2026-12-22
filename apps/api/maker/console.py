from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from rich.console import Console

_shared_console: "Console | None" = None


def get_console() -> "Console":
    """获取共享 Rich Console 实例。"""
    global _shared_console
    if _shared_console is None:
        from rich.console import Console

        _shared_console = Console()
    return _shared_console


def emit(console: "Console | None", message: str, *, style: str | None = None) -> None:
    """统一输出：优先 Rich，否则 fallback 到 print。"""
    if console is not None:
        if style:
            console.print(message, style=style)
        else:
            console.print(message)
        return
    print(message)


def emit_error(console: "Console | None", message: str) -> None:
    """输出错误信息。"""
    emit(console, message, style="red")


def emit_warning(console: "Console | None", message: str) -> None:
    """输出警告信息。"""
    emit(console, message, style="yellow")


def emit_success(console: "Console | None", message: str) -> None:
    """输出成功信息。"""
    emit(console, message, style="green")
