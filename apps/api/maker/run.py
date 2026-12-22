#!/usr/bin/env python3
from typing import List, Optional

try:
    import typer
    from InquirerPy import inquirer
    from rich.console import Console
    from rich.panel import Panel
except ImportError:
    print("缺少必要依赖，请运行: pip install typer inquirerpy rich")
    raise SystemExit(1) from None

from maker.codegen.client_generator import generate_clients_for_bizs
from maker.config_loader import load_codegen_config
from maker.config_utils import ConfigIssueLevel, has_config_errors, validate_codegen_config
from maker.console import emit_error, emit_warning
from maker.sanitize.runner import sanitize_bizs_openapi

app = typer.Typer(help="AutoTest API 管理工具 - OpenAPI 清洗与 API Client 生成")
console = Console()


def _ensure_config_valid(show_warnings: bool = True) -> None:
    """校验 codegen 配置，ERROR 时退出。"""
    issues = validate_codegen_config()
    for issue in issues:
        if issue.level == ConfigIssueLevel.ERROR:
            emit_error(console, issue.message)
        elif show_warnings:
            emit_warning(console, issue.message)
    if has_config_errors(issues):
        raise typer.Exit(code=1)


def get_all_bizs() -> List[dict]:
    """获取所有可用业务线配置"""
    try:
        config = load_codegen_config()
        bizs = config.get("bizs", {})
        result = []
        for name, data in bizs.items():
            result.append(
                {
                    "name": name,
                    "description": data.get("description", "无描述"),
                    "value": name,
                }
            )
        return result
    except Exception as e:
        console.print(f"[red]读取配置文件失败: {e}[/red]")
        raise typer.Exit(code=1) from e


def select_bizs_interactive() -> List[str]:
    """交互式选择业务线"""
    bizs = get_all_bizs()

    if not bizs:
        console.print("[yellow]没有找到可用的业务线配置[/yellow]")
        return []

    choices = [
        {"name": f"{b['name'].upper().ljust(15)} | {b['description']}", "value": b["value"]}
        for b in bizs
    ]

    selected = inquirer.checkbox(
        message="请选择要处理的业务线 (按空格选择，回车确认):",
        choices=choices,
        cycle=True,
        transformer=lambda result: f"{len(result)} 个业务线已选择",
    ).execute()

    return selected


def _run_generate_client_flow(
    bizs: Optional[List[str]],
    *,
    run_all: bool,
    auto_sanitize: bool,
) -> None:
    """执行可选清洗与 openapi-python-client 生成。"""
    if run_all:
        target_bizs = None
        console.print(Panel("开始为所有业务线生成 API Client", style="green"))
    else:
        if not bizs:
            bizs = select_bizs_interactive()
            if not bizs:
                console.print("[yellow]未选择任何业务线，操作取消[/yellow]")
                raise typer.Exit(code=0)
        target_bizs = bizs
        console.print(
            Panel(f"开始为以下业务线生成 API Client: {', '.join(bizs)}", style="green")
        )

    auto_sanitize_done = False
    if auto_sanitize:
        sanitize_result = sanitize_bizs_openapi(
            biz_names=target_bizs,
            sanitize_all=run_all,
            console=console,
        )
        if not sanitize_result.ok:
            emit_error(console, "清洗失败，已中止后续 generate-client。")
            raise typer.Exit(code=1)
        auto_sanitize_done = True
        if run_all:
            target_bizs = sanitize_result.success
        else:
            target_bizs = [
                name for name in (target_bizs or []) if name in sanitize_result.success
            ]
            if not target_bizs:
                emit_error(console, "所选业务线均未清洗成功，已中止。")
                raise typer.Exit(code=1)

    gen_result = generate_clients_for_bizs(
        biz_names=target_bizs,
        console=console,
        auto_sanitize_done=auto_sanitize_done,
    )
    raise typer.Exit(code=0 if gen_result.ok else 1)


@app.command()
def validate():
    """
    校验 codegen_config.yaml 配置完整性。
    """
    issues = validate_codegen_config()
    if not issues:
        console.print("[green]codegen 配置校验通过。[/green]")
        raise typer.Exit(code=0)

    has_error = False
    for issue in issues:
        if issue.level == ConfigIssueLevel.ERROR:
            emit_error(console, issue.message)
            has_error = True
        else:
            emit_warning(console, issue.message)

    raise typer.Exit(code=1 if has_error else 0)


@app.command()
def sanitize(
    bizs: Optional[List[str]] = typer.Option(None, "--biz", "-b", help="指定业务线名称 (可多次使用)"),
    all: bool = typer.Option(False, "--all", "-a", help="清洗所有业务线"),
):
    """
    清洗本地 OpenAPI JSON（Go enum 等）
    """
    _ensure_config_valid()

    if all:
        console.print(Panel("开始清洗所有业务线 OpenAPI JSON", style="cyan"))
        result = sanitize_bizs_openapi(sanitize_all=True, console=console)
        raise typer.Exit(code=0 if result.ok else 1)

    if not bizs:
        bizs = select_bizs_interactive()
        if not bizs:
            console.print("[yellow]未选择任何业务线，操作取消[/yellow]")
            raise typer.Exit(code=0)

    console.print(Panel(f"开始清洗以下业务线 OpenAPI JSON: {', '.join(bizs)}", style="cyan"))
    result = sanitize_bizs_openapi(biz_names=bizs, console=console)
    raise typer.Exit(code=0 if result.ok else 1)


@app.command("generate-client")
def generate_client(
    bizs: Optional[List[str]] = typer.Option(None, "--biz", "-b", help="指定业务线名称 (可多次使用)"),
    all: bool = typer.Option(False, "--all", "-a", help="为所有业务线生成 Client"),
    auto_sanitize: bool = typer.Option(
        True,
        "--auto-sanitize/--no-auto-sanitize",
        help="生成前自动清洗 spec_path 对应 OpenAPI JSON（默认开启）",
    ),
):
    """
    根据本地 OpenAPI JSON 生成 API Client（openapi-python-client，默认自动清洗）。
    """
    _ensure_config_valid()
    _run_generate_client_flow(
        bizs,
        run_all=all,
        auto_sanitize=auto_sanitize,
    )


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    auto_sanitize: bool = typer.Option(
        True,
        "--auto-sanitize/--no-auto-sanitize",
        help="生成前自动清洗 spec_path 对应 OpenAPI JSON（默认开启）",
    ),
):
    """
    AutoTest API 自动化工具
    如果不带任何参数，将进入交互模式执行 generate-client 命令。
    """
    if ctx.invoked_subcommand is None:
        _ensure_config_valid()
        _run_generate_client_flow(
            None,
            run_all=False,
            auto_sanitize=auto_sanitize,
        )


if __name__ == "__main__":
    app()
