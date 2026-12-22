"""跑次仓 CLI：查询 SQLite；rerun 会触发 pytest。"""

from __future__ import annotations

import json
from typing import Any

import typer

from lib.run_warehouse.rerun import run_pytest_lastfailed, split_run_ids_and_extra
from lib.run_warehouse.store import (
    NoRunsError,
    UnknownRunIdsError,
    case_history,
    distinct_nodeids_matching,
    failed_nodeids,
    flaky_report,
    get_run,
    infer_rerun_env,
    list_runs,
    nonpass_report,
    parse_since,
    prune,
    stats,
)

_OUTCOME_LABEL = {
    "failed": "失败",
    "error": "错误",
    "xfailed": "预期失败（xfailed）",
    "skipped": "跳过",
}

app = typer.Typer(
    name="warehouse",
    help="跑次仓：查询历史；rerun 按跑次复跑失败用例",
    no_args_is_help=True,
)

_json_output = False


def _print(data: Any) -> None:
    """按模式输出文本或 JSON。"""
    if _json_output:
        typer.echo(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        typer.echo(data)


def _message_first_line(message: str | None) -> str:
    """取原因首行，供人读文本模式。"""
    if not message:
        return ""
    return message.strip().splitlines()[0].strip()[:500]


@app.callback()
def main(
    json_output: bool = typer.Option(False, "--json", help="输出 JSON"),
) -> None:
    """全局选项。"""
    global _json_output
    _json_output = json_output


@app.command("runs")
def cmd_runs(
    biz: str | None = typer.Option(None, "--biz"),
    env: str | None = typer.Option(None, "--env"),
    status: str | None = typer.Option(None, "--status"),
    since: str | None = typer.Option(None, "--since"),
    limit: int = typer.Option(20, "--limit", min=1, max=200),
) -> None:
    """列出最近跑次。"""
    if since:
        try:
            parse_since(since)
        except ValueError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(2)
    try:
        rows = list_runs(limit=limit, biz=biz, env=env, status=status, since=since)
    except Exception as exc:
        typer.echo(f"查询失败: {exc}", err=True)
        raise typer.Exit(1)
    if _json_output:
        _print(rows)
        return
    if not rows:
        typer.echo("无跑次记录")
        return
    for row in rows:
        summary = row.get("summary") or {}
        typer.echo(
            f"{row['id']} | {row['status']} | {row['biz']}/{row['env']} | "
            f"{row.get('trigger')} | "
            f"passed={summary.get('passed', '?')} failed={summary.get('failed', '?')} "
            f"error={summary.get('error', 0)} xfailed={summary.get('xfailed', 0)} "
            f"skipped={summary.get('skipped', '?')} | "
            f"{row.get('created_at')}"
        )


@app.command("show")
def cmd_show(run_id: str) -> None:
    """查看单条跑次详情。"""
    try:
        row = get_run(run_id)
    except Exception as exc:
        typer.echo(f"查询失败: {exc}", err=True)
        raise typer.Exit(1)
    if row is None:
        typer.echo(f"跑次不存在: {run_id}", err=True)
        raise typer.Exit(2)
    if _json_output:
        _print(row)
    else:
        typer.echo(json.dumps(row, ensure_ascii=False, indent=2))


@app.command("stats")
def cmd_stats(
    biz: str | None = typer.Option(None, "--biz"),
    env: str | None = typer.Option(None, "--env"),
    since: str = typer.Option("7d", "--since"),
) -> None:
    """时间窗内通过率与失败 Top。"""
    try:
        parse_since(since)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2)
    try:
        data = stats(biz=biz, env=env, since=since)
    except Exception as exc:
        typer.echo(f"查询失败: {exc}", err=True)
        raise typer.Exit(1)
    if _json_output:
        _print(data)
        return
    rate = data["pass_rate"]
    rate_str = f"{rate:.2%}" if rate is not None else "null"
    typer.echo(f"since={since} | passed={data['passed']} failed={data['failed']} pass_rate={rate_str}")
    for item in data["top_failed"]:
        typer.echo(f"  {item['count']}x {item['nodeid']}")


@app.command("failures")
def cmd_failures(
    run_id: str | None = typer.Argument(None, help="跑次 id；省略则最近一次"),
    latest: bool = typer.Option(
        False,
        "--latest",
        help="最近一次跑次（省略 run_id 时默认如此）",
    ),
) -> None:
    """列出一次跑次的全部非通过用例及原因。"""
    if latest:
        run_id = run_id or None
    try:
        report = nonpass_report(run_id)
    except NoRunsError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2)
    except UnknownRunIdsError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2)
    except Exception as exc:
        typer.echo(f"查询失败: {exc}", err=True)
        raise typer.Exit(1)
    if _json_output:
        _print(report)
        return
    summary = report["summary"]
    typer.echo(
        f"{report['run_id']} | {report['status']} | {report['biz']}/{report['env']} | "
        f"passed={summary['passed']} failed={summary['failed']} error={summary['error']} "
        f"xfailed={summary['xfailed']} skipped={summary['skipped']} | "
        f"{summary['tests']} tests"
    )
    if not report["items"]:
        typer.echo("无非通过项")
        return
    current: str | None = None
    for item in report["items"]:
        if item["outcome"] != current:
            current = item["outcome"]
            typer.echo(f"{_OUTCOME_LABEL.get(current, current)}:")
        reason = _message_first_line(item["message"])
        suffix = f" — {reason}" if reason else ""
        typer.echo(f"- {item['nodeid']}{suffix}")


@app.command("flaky")
def cmd_flaky(
    biz: str | None = typer.Option(None, "--biz"),
    env: str | None = typer.Option(None, "--env"),
    since: str = typer.Option("7d", "--since"),
    limit: int = typer.Option(50, "--limit", min=1, max=200),
) -> None:
    """时间窗内既通过又失败的用例（Flaky 榜）。"""
    try:
        parse_since(since)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2)
    try:
        data = flaky_report(biz=biz, env=env, since=since, limit=limit)
    except Exception as exc:
        typer.echo(f"查询失败: {exc}", err=True)
        raise typer.Exit(1)
    if _json_output:
        _print(data)
        return
    typer.echo(f"since={since} | flaky={data['count']}")
    for item in data["items"]:
        rate = f"{item['fail_rate']:.0%}"
        typer.echo(
            f"  {rate} flips={item['flips']} "
            f"passed={item['passed']} failed={item['failed']} | "
            f"{item['nodeid']} | last={item['last_outcome']} {item['last_at']}"
        )


@app.command("case")
def cmd_case(
    query: str = typer.Argument(..., help="nodeid 或子串"),
    limit: int = typer.Option(10, "--limit", min=1, max=100),
) -> None:
    """某用例最近 N 次结果。"""
    try:
        matches = distinct_nodeids_matching(query)
    except Exception as exc:
        typer.echo(f"查询失败: {exc}", err=True)
        raise typer.Exit(1)
    if not matches:
        typer.echo(f"无匹配 nodeid: {query}", err=True)
        raise typer.Exit(2)
    if len(matches) > 1:
        typer.echo("匹配到多个 nodeid，请使用完整 nodeid:", err=True)
        for m in matches[:20]:
            typer.echo(f"  {m}", err=True)
        raise typer.Exit(2)
    nodeid = matches[0]
    try:
        history = case_history(nodeid, limit=limit)
    except Exception as exc:
        typer.echo(f"查询失败: {exc}", err=True)
        raise typer.Exit(1)
    if _json_output:
        _print({"nodeid": nodeid, "history": history})
        return
    if not history:
        typer.echo(f"{nodeid}: 无历史记录")
        return
    typer.echo(nodeid)
    for row in history:
        ts = row.get("finished_at") or row.get("created_at")
        typer.echo(
            f"  {ts} | {row['outcome']} | run={row['run_id']} | "
            f"{row['biz']}/{row['env']} | {row.get('run_status')}"
        )


@app.command(
    "rerun",
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
def cmd_rerun(
    ctx: typer.Context,
    run_ids: list[str] = typer.Argument(..., help="一个或多个跑次 id"),
    print_only: bool = typer.Option(
        False,
        "--print",
        help="只打印失败 nodeid，不执行 pytest",
    ),
) -> None:
    """按历史跑次复跑 failed/error（多次为并集）。pytest 参数直接写在后面即可。"""
    run_ids, extra = split_run_ids_and_extra(run_ids, ctx.args)
    try:
        nodeids = failed_nodeids(run_ids)
    except UnknownRunIdsError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2)

    unique_ids = list(dict.fromkeys(run_ids))
    env = infer_rerun_env(unique_ids)
    mixed_env = env is None and len(unique_ids) > 1
    payload = {
        "run_ids": unique_ids,
        "env": env,
        "mixed_env": mixed_env,
        "count": len(nodeids),
        "nodeids": nodeids,
    }
    if not nodeids:
        typer.echo("这些跑次没有 failed/error 用例", err=True)
        raise typer.Exit(2)

    if _json_output and print_only:
        _print(payload)
        return

    typer.echo(
        f"将复跑 {len(nodeids)} 条失败用例（{len(unique_ids)} 个跑次并集）"
        + (f"；env={env}" if env else "")
    )
    if mixed_env:
        typer.echo(
            "跑次环境不一致，未自动注入 --env，请自行加 --env=xxx",
            err=True,
        )
    for nodeid in nodeids:
        typer.echo(nodeid)
    if print_only:
        return

    code = run_pytest_lastfailed(nodeids, extra_args=extra, env=env)
    raise typer.Exit(code)


@app.command("prune")
def cmd_prune(
    before: str = typer.Option("30d", "--before", help="删除早于该时间窗的跑次，如 30d、24h"),
    dry_run: bool = typer.Option(False, "--dry-run", help="只统计，不删除"),
    vacuum: bool = typer.Option(True, "--vacuum/--no-vacuum", help="删除后 VACUUM 收缩库文件"),
) -> None:
    """删除过期跑次与已收尾 sidecar；默认保留 30 天。"""
    try:
        parse_since(before)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2)
    try:
        data = prune(before=before, dry_run=dry_run, vacuum=vacuum and not dry_run)
    except Exception as exc:
        typer.echo(f"清理失败: {exc}", err=True)
        raise typer.Exit(1)
    if _json_output:
        _print(data)
        return
    prefix = "将删除" if data["dry_run"] else "已删除"
    typer.echo(
        f"{prefix} runs={data['deleted_runs']} cases={data['deleted_cases']} "
        f"sidecars={data['deleted_sidecars']} | before={data['before']} | "
        f"kept_running={data['kept_running']} | vacuum={data['vacuum']}"
    )


def run_cli() -> None:
    """CLI 入口。"""
    app()


if __name__ == "__main__":
    run_cli()
