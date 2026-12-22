"""文件级并行运行器 CLI：python -m runner --path <dir> -n 4 [pytest args...]"""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import sys
import time
from pathlib import Path

from lib.path import ALLURE_PARALLEL_RESULTS_DIR, BASE_DIR
from lib.run_warehouse.infer import infer_biz_from_paths
from lib.run_warehouse.sidecar import merge_into_run, recording_disabled
from lib.run_warehouse.store import create_run
from runner.auth import (
    USE_YAML_TOKEN_FLAG,
    detect_biz_keys,
    detect_use_yaml_token,
    prepare_shared_logins,
    resolve_env_name,
    strip_env_args,
    strip_use_yaml_token_args,
)
from runner.plans import Plan, PlanError, list_plans, load_plan
from runner.cache import default_cache_dir, merge_shard_lastfailed
from runner.executor import (
    format_shard_status,
    is_no_tests_collected,
    run_shards,
)
from runner.phase_plugin import PHASE_ENV, PHASE_PARALLEL, PHASE_SERIAL
from runner.report import generate_parallel_report
from runner.sharding import (
    collect_test_counts,
    discover_test_files_from_paths,
    shard_files,
    shard_loads,
    tail_files,
)
from tests.biz.login_registry import YAML_TOKEN_ENV, enable_yaml_token_env

logger = logging.getLogger(__name__)


def _build_parser() -> argparse.ArgumentParser:
    """构造 CLI 参数解析器（只声明 runner 自己的参数）。"""
    parser = argparse.ArgumentParser(
        prog="python -m runner",
        description="文件级按用例数装箱分片并行运行 pytest（不依赖 pytest-xdist）",
        epilog=(
            "未声明的参数一律透传给 pytest（不必写 --）。"
            "保留给 runner 的：--plan、--path、-n、--env、--use-yaml-token、--no-report、--open、--no-tail。"
            "--alluredir 由分片目录接管，透传会被剥离。"
            "--lf/--ff 会剥离：失败重跑请在并行结束后用串行 pytest --lf --lfnf=none。"
        ),
        allow_abbrev=False,
    )
    parser.add_argument(
        "--plan",
        nargs="?",
        const="",
        default=None,
        metavar="NAME",
        help="按 plans/<NAME>.yaml 命名计划跑（不带 NAME 则列出可用计划）；显式 CLI 参数优先于计划字段",
    )
    parser.add_argument(
        "--path",
        action="append",
        nargs="+",
        default=None,
        metavar="DIR",
        help="测试根目录（可重复；每个 --path 后可跟多个目录；递归发现 test_*.py），默认 tests/biz",
    )
    parser.add_argument(
        "-n",
        type=int,
        default=None,
        help="并行进程数，缺省 4（可由计划字段 n 提供默认）；实际进程数 = min(n, 参与分片的文件数)",
    )
    parser.add_argument(
        "--env",
        default=None,
        help="运行环境（local/test/prod）；主进程预登录与各分片强制使用同一环境，未指定时依次取透传 --env、pytest.ini addopts、兜底 local",
    )
    parser.add_argument(
        "--use-yaml-token",
        action="store_true",
        help="免登：主进程预登录与各分片都直接用当前环境节的 access_token 组 UserInfo，跳过账号密码登录",
    )
    parser.add_argument(
        "--no-report",
        action="store_true",
        help="跑完后不生成 Allure HTML 报告",
    )
    parser.add_argument(
        "--no-tail",
        action="store_true",
        help="关闭串行尾段：serial 标记用例随分片一起并行（旧行为，仅排查用）",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="报告生成成功后用系统默认浏览器打开",
    )
    return parser


def strip_alluredir_args(extra_args: list[str]) -> tuple[list[str], bool]:
    """
    剔除透传参数中的 --alluredir，避免覆盖分片结果目录。

    Args:
        extra_args: parse_known_args 得到的未知参数

    Returns:
        (剔除后的参数列表, 是否剔除过 --alluredir)
    """
    stripped: list[str] = []
    dropped = False
    skip_next = False
    for arg in extra_args:
        if skip_next:
            skip_next = False
            dropped = True
            continue
        if arg == "--alluredir":
            skip_next = True
            dropped = True
            continue
        if arg.startswith("--alluredir="):
            dropped = True
            continue
        stripped.append(arg)
    return stripped, dropped


_LASTFAILED_VALUE_FLAGS = frozenset(
    {"--lfnf", "--last-failed-no-failures"}
)
_LASTFAILED_BOOL_FLAGS = frozenset(
    {"--lf", "--last-failed", "--ff", "--failed-first"}
)


def strip_lastfailed_args(extra_args: list[str]) -> tuple[list[str], bool]:
    """
    剔除透传中的 --lf / --ff，避免 collect-only 与分片误用 lastfailed。

    失败重跑应在并行结束后用串行 `pytest --lf --lfnf=none`。

    Args:
        extra_args: parse_known_args 得到的未知参数

    Returns:
        (剔除后的参数列表, 是否剔除过相关开关)
    """
    stripped: list[str] = []
    dropped = False
    skip_next = False
    for arg in extra_args:
        if skip_next:
            skip_next = False
            dropped = True
            continue
        if arg in _LASTFAILED_BOOL_FLAGS:
            dropped = True
            continue
        if arg in _LASTFAILED_VALUE_FLAGS:
            skip_next = True
            dropped = True
            continue
        if any(
            arg.startswith(prefix)
            for prefix in (
                "--lfnf=",
                "--last-failed-no-failures=",
            )
        ):
            dropped = True
            continue
        stripped.append(arg)
    return stripped, dropped


def parse_runner_argv(
    argv: list[str] | None = None,
) -> tuple[argparse.Namespace, list[str], bool]:
    """
    解析 runner 固定参数，其余原样作为 pytest 透传（parse_known_args）。

    开头的 `--` 仍可作可选分隔符；`--alluredir` 从透传中剥离。

    Args:
        argv: 命令行参数；None 时读 sys.argv[1:]

    Returns:
        (runner 参数命名空间, pytest 透传参数, 是否剥离过 --alluredir)
    """
    parser = _build_parser()
    args, unknown = parser.parse_known_args(argv)
    extra = list(unknown)
    if extra and extra[0] == "--":
        extra = extra[1:]
    extra, dropped_alluredir = strip_alluredir_args(extra)
    return args, extra, dropped_alluredir


def _flatten_path_groups(raw_groups: list[list[str]] | None) -> list[str]:
    """将 argparse append+nargs 得到的路径组展平；未传 --path 时默认 tests/biz。"""
    if not raw_groups:
        return ["tests/biz"]
    return [item for group in raw_groups for item in group]


def _resolve_roots(raw_paths: list[str]) -> list[Path]:
    """将相对路径解析为基于项目根的绝对路径。"""
    roots: list[Path] = []
    for raw in raw_paths:
        root = Path(raw)
        if not root.is_absolute():
            root = Path(BASE_DIR) / root
        roots.append(root)
    return roots


def merge_plan_defaults(
    args: argparse.Namespace, plan: Plan | None
) -> tuple[list[str], int, str | None]:
    """把计划字段并入运行配置；优先级：显式 CLI 参数 > 计划字段 > 内置默认。

    Args:
        args: 已解析的 runner 参数（--path 组、-n、--env）
        plan: 命名计划；None 表示未使用 --plan（--plan 与 --path 互斥由调用方先校验）

    Returns:
        (测试根路径列表, 并行进程数, 环境名或 None)
    """
    paths = list(plan.paths) if plan is not None else _flatten_path_groups(args.path)
    plan_n = plan.n if plan is not None else None
    n = args.n if args.n is not None else (plan_n if plan_n is not None else 4)
    plan_env = plan.env if plan is not None else None
    env = args.env if args.env is not None else plan_env
    return paths, n, env


def main(argv: list[str] | None = None) -> int:
    """
    编排：发现文件 -> 收集双计数 -> LPT 装箱分片 -> 并行段多进程执行
    -> 串行尾段（serial 标记用例，worker=serial）-> 汇总退出码 -> 可选生成报告。

    Args:
        argv: 命令行参数；None 时读 sys.argv[1:]

    Returns:
        进程退出码：有真失败分片（含尾段）、或全部分片都没选中用例时返回 1，否则 0
        （退出码 5 = 该分片未选中用例，单独提示，不计入失败）
    """
    args, extra_args, dropped_alluredir = parse_runner_argv(argv)
    if dropped_alluredir:
        print(
            "[runner] 已忽略透传的 --alluredir（分片结果目录由 runner 指定）",
            flush=True,
        )
    extra_args, dropped_lf = strip_lastfailed_args(extra_args)
    if dropped_lf:
        print(
            "[runner] 已忽略透传的 --lf/--ff（失败重跑请并行结束后用串行 "
            "pytest --lf --lfnf=none）",
            flush=True,
        )

    # 命名计划：--plan 不带值列出后退出；带值则加载并并入（显式 CLI 参数优先）
    plan: Plan | None = None
    if args.plan is not None:
        if args.plan == "":
            plans = list_plans()
            if not plans:
                print("[runner] plans/ 下暂无可用计划", flush=True)
            for item in plans:
                line = f"  {item.name}"
                if item.description:
                    line += f"  # {item.description}"
                print(line, flush=True)
            return 0
        try:
            plan = load_plan(args.plan)
        except PlanError as exc:
            print(f"[runner] {exc}", flush=True)
            return 2
        if args.path is not None:
            print(
                "[runner] --plan 与 --path 互斥：计划已含 paths，请二选一",
                flush=True,
            )
            return 2
        plan_line = f"[runner] 计划={plan.name}"
        if plan.description:
            plan_line += f"（{plan.description}）"
        print(plan_line, flush=True)
        extra_args = extra_args + list(plan.extra)
        extra_args, _ = strip_alluredir_args(extra_args)

    paths_conf, parallel_n, plan_env = merge_plan_defaults(args, plan)
    if plan_env is not None:
        args.env = plan_env

    if parallel_n < 1:
        print(f"[runner] -n 须 >= 1，实际 {parallel_n}", flush=True)
        return 2

    roots = _resolve_roots(paths_conf)

    try:
        files = discover_test_files_from_paths(roots)
    except (FileNotFoundError, NotADirectoryError) as exc:
        print(f"[runner] {exc}", flush=True)
        return 2

    if not files:
        joined = " ; ".join(str(item) for item in roots)
        print(f"[runner] 未发现 test_*.py: {joined}", flush=True)
        return 2

    # 环境统一真相源：主进程解析一次（runner --env > 透传 --env > pytest.ini > beta），
    # 剔除所有 --env 后强制注入分片命令，保证预登录环境与子进程执行环境由构造一致
    env_name = resolve_env_name(extra_args, cli_env=args.env)
    extra_args = strip_env_args(extra_args) + [f"--env={env_name}"]

    # 环境预检：分片执行前在主进程按路径推导的业务线做一次，不通过则整场不跑。
    # 放在收集用例数之前，环境不通时不必先花时间 collect 一遍。
    preflight_only = "--preflight-only" in extra_args
    skip_preflight = "--skip-preflight" in extra_args and not preflight_only
    if skip_preflight:
        print("[runner] 已按 --skip-preflight 跳过环境预检", flush=True)
    else:
        from lib.preflight.runner import report_text, run_preflight
        from lib.preflight.scope import biz_keys_from_paths

        preflight_biz_keys = biz_keys_from_paths(files)
        if preflight_biz_keys:
            from dotenv import load_dotenv

            from lib.config.config_exceptions import ConfigError
            from lib.config.config_settings import cm

            load_dotenv(os.path.join(BASE_DIR, "tests", "biz", ".env"))
            try:
                # 主进程可能已被预登录初始化过，重复 initialize 会打一条无意义警告
                cm.get_current_env()
            except ConfigError:
                cm.initialize(env=env_name)
            preflight_report = run_preflight(
                preflight_biz_keys, env_name, emit_report=False
            )
            if not preflight_report.ok:
                # 失败才打整块表格，成功只留一行
                print(report_text(preflight_report), flush=True)
                print(
                    "[runner] 环境预检未通过"
                    f"（{' / '.join(preflight_report.failure_codes())}），"
                    "已中止，未执行任何分片",
                    flush=True,
                )
                return 2
            print(
                f"[runner] 环境预检通过 env={env_name} "
                f"项目={', '.join(preflight_report.biz_keys)} "
                f"检查项={len(preflight_report.results)}",
                flush=True,
            )
        else:
            print("[runner] 本次路径不含 tests/biz 用例，跳过环境预检", flush=True)

        if preflight_only:
            # 与 pytest --preflight-only 同义：只探活，不进分片
            print("[runner] --preflight-only：预检完成，按预期不执行分片", flush=True)
            return 0

        # 主进程已探过一遍，子进程（collect-only 与各分片）不再重复探活
        extra_args.append("--skip-preflight")

    # 免登开关：runner 自身 --use-yaml-token 或透传参数里出现该 flag 都算打开；
    # 主进程先置位环境变量，预登录与各分片才会走 yaml access_token（分片命令统一注入无值 flag）
    use_yaml_token = detect_use_yaml_token(extra_args, cli_flag=args.use_yaml_token)
    extra_args = strip_use_yaml_token_args(extra_args)
    extra_env: dict[str, str] = {}
    if use_yaml_token:
        enable_yaml_token_env()
        extra_env[YAML_TOKEN_ENV] = "1"
        extra_args.append(USE_YAML_TOKEN_FLAG)

    print("[runner] 收集各文件用例数（--collect-only，不执行）...", flush=True)
    collect_started = time.perf_counter()
    collected = collect_test_counts(files, extra_args=extra_args)
    collect_elapsed = time.perf_counter() - collect_started
    weights = collected.weights
    serial_counts = collected.serial

    # 两阶段：并行段只分片未标记用例，serial 标记用例留给并行后的串行尾段。
    # 收集失败（fallback）时无法识别 serial，退回旧行为（全部进分片）；--no-tail 同理。
    two_phase = not args.no_tail and not collected.fallback
    if args.no_tail:
        print("[runner] --no-tail：串行尾段已关闭，serial 用例随分片并行（旧行为）", flush=True)
    elif collected.fallback:
        print("[runner] 收集失败：无法识别 serial 用例，串行尾段跳过，全部按分片并行", flush=True)

    if two_phase:
        shard_weights = weights
    else:
        shard_weights = {
            path: weights.get(path, 0) + serial_counts.get(path, 0) for path in files
        }
    shards = shard_files(files, parallel_n, weights=shard_weights)
    tail = tail_files(files, serial_counts) if two_phase else []

    sharded_set = {path for shard in shards for path in shard}
    dropped = [path for path in files if path not in sharded_set]
    serial_only = [path for path in dropped if serial_counts.get(path, 0) > 0]
    unselected = [path for path in dropped if path not in set(serial_only)]
    if unselected:
        print(
            f"[runner] 已剔除 {len(unselected)} 个未被 -m / -k 选中的文件"
            "（零用例文件不参与分片）",
            flush=True,
        )
    if serial_only:
        print(
            f"[runner] {len(serial_only)} 个文件仅含 serial 用例，不参与并行分片，进串行尾段",
            flush=True,
        )
    loads = shard_loads(shards, shard_weights)

    parallel_root = Path(ALLURE_PARALLEL_RESULTS_DIR)
    if parallel_root.exists():
        shutil.rmtree(parallel_root, ignore_errors=True)
    parallel_root.mkdir(parents=True, exist_ok=True)

    paths_display = " ; ".join(str(item) for item in roots)
    login_mode = "access_token 免登" if use_yaml_token else "账号密码登录"
    if collected.fallback:
        load_note = "收集失败已按文件数均分"
        selected_note = "未知"
    else:
        load_note = f"用例载荷={loads}"
        serial_total = sum(serial_counts.values())
        selected_note = f"并行{sum(weights.values())} + 串行{serial_total}"
    tail_note = f" | 串行尾段={len(tail)}文件" if two_phase else ""
    print(
        f"[runner] 路径={paths_display} | 文件={len(files)} | "
        f"选中用例={selected_note} | 收集耗时={collect_elapsed:.1f}s | "
        f"登录方式={login_mode} | 分片={len(shards)}{tail_note} | {load_note} | "
        f"透传参数={extra_args or '无'}",
        flush=True,
    )

    biz_keys = detect_biz_keys(roots)
    if biz_keys:
        try:
            extra_env.update(prepare_shared_logins(biz_keys, env_name=env_name))
        except Exception as exc:
            print(f"[runner] 预登录失败（biz={biz_keys}）: {exc}", flush=True)
            return 2
        print(
            f"[runner] 预登录成功（env={env_name}）: biz={biz_keys}",
            flush=True,
        )

    warehouse_run_id: str | None = None
    if not recording_disabled():
        root_strs = [str(item).replace("\\", "/") for item in roots]
        if any("/tests/biz/" in item or item.endswith("/tests/biz") for item in root_strs):
            try:
                biz = infer_biz_from_paths(root_strs)
                run = create_run(
                    biz=biz,
                    env=env_name,
                    paths=root_strs,
                    trigger="runner",
                    shard_count=len(shards),
                    command=" ".join(sys.argv),
                )
                warehouse_run_id = run["id"]
                extra_env["AUTO_TEST_RUN_ID"] = warehouse_run_id
                print(f"[runner] 跑次仓 run_id={warehouse_run_id}", flush=True)
            except Exception as exc:
                logger.warning("跑次仓建跑次失败: %s", exc)

    started = time.perf_counter()
    if two_phase:
        shard_env = {**(extra_env or {}), PHASE_ENV: PHASE_PARALLEL}
    else:
        shard_env = extra_env or None
    results = run_shards(shards, extra_args=extra_args, extra_env=shard_env)

    # 串行尾段：并行段之后单进程跑全部 serial 用例（worker=serial）。
    # 放在并行之后，登录/注销/风控等破坏性身份操作不会反向污染并行段。
    # 尾段异常不吞掉并行段结果：记录告警后继续合并与报告。
    if tail:
        serial_total = sum(serial_counts.get(path, 0) for path in tail)
        print(
            f"[runner] 串行尾段启动: {len(tail)} 个文件 / {serial_total} 条 serial 用例"
            "（worker=serial，并行段之后执行）",
            flush=True,
        )
        tail_env = {**(extra_env or {}), PHASE_ENV: PHASE_SERIAL}
        try:
            results.extend(
                run_shards(
                    [tail],
                    extra_args=extra_args,
                    extra_env=tail_env,
                    worker_ids=["serial"],
                )
            )
        except Exception as exc:
            print(f"[runner] 串行尾段执行异常（保留并行段结果）: {exc}", flush=True)
    total_elapsed = time.perf_counter() - started
    try:
        dest_cache = default_cache_dir()
        merged_lastfailed = merge_shard_lastfailed(
            [item.cache_dir for item in results],
            dest_cache,
        )
        print(
            f"[runner] 已合并 lastfailed: {len(merged_lastfailed)} 条 -> {dest_cache}"
            "（串行重跑: pytest --lf --lfnf=none）",
            flush=True,
        )
    except OSError as exc:
        print(f"[runner] 合并 lastfailed 失败: {exc}", flush=True)

    failed = [
        item
        for item in results
        if item.exit_code != 0 and not is_no_tests_collected(item.exit_code)
    ]
    empty = [item for item in results if is_no_tests_collected(item.exit_code)]
    print(
        f"[runner] 全部完成: 并行分片={len(shards)} | 串行尾段={'1' if tail else '0'} | "
        f"失败分片={len(failed)} | 空分片(未选中用例)={len(empty)} | "
        f"总耗时={total_elapsed:.1f}s",
        flush=True,
    )
    for item in results:
        print(
            f"  - {item.worker_id}: {format_shard_status(item.exit_code)} | "
            f"文件={item.file_count} | 耗时={item.elapsed_seconds:.1f}s",
            flush=True,
        )

    if empty:
        workers = ", ".join(item.worker_id for item in empty)
        print(
            f"[runner] 空分片 {workers}: pytest 退出码 5，一条用例都没选中（非用例失败）。"
            "检查 pytest.ini 默认反选表达式与透传的 -m；导出用例需显式指定，"
            "例：-m smoke",
            flush=True,
        )

    # 全部分片都没选中用例 = 本轮实际什么都没跑，不能算成功
    exit_code = 1 if failed or len(empty) == len(results) else 0

    if warehouse_run_id:
        try:
            merge_into_run(warehouse_run_id, results, runner_exit_code=exit_code)
        except Exception as exc:
            logger.warning("跑次仓合并失败: %s", exc)

    if not args.no_report:
        generate_parallel_report(
            [item.allure_dir for item in results],
            open_report=args.open,
        )

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
