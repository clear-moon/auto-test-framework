"""多分片 pytest 子进程执行与退出码汇总。"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from lib.path import ALLURE_PARALLEL_RESULTS_DIR, ARTIFACTS_DIR, BASE_DIR
from runner.cache import shard_cache_dir
from runner.filelist import (
    FILELIST_ENV,
    FILELIST_PLUGIN,
    shard_filelist_path,
    write_filelist,
)
from runner.phase_plugin import PHASE_PLUGIN

# pytest 未收集到任何用例时的退出码（EXIT_NOTESTSCOLLECTED）：
# 分片里用例被 -m 表达式或默认反选全部排除时会出现，属于「没跑到」而非「跑挂了」
EXIT_NOTESTSCOLLECTED = 5


def is_no_tests_collected(exit_code: int) -> bool:
    """
    判断分片退出码是否表示「一条用例都没选中」。

    Args:
        exit_code: 分片 pytest 进程退出码

    Returns:
        True 表示该分片未选中任何用例（不是用例失败）
    """
    return exit_code == EXIT_NOTESTSCOLLECTED


def format_shard_status(exit_code: int) -> str:
    """
    把分片退出码格式化为状态标签。

    Args:
        exit_code: 分片 pytest 进程退出码

    Returns:
        OK / EMPTY(未选中用例) / FAIL(<code>)
    """
    if exit_code == 0:
        return "OK"
    if is_no_tests_collected(exit_code):
        return "EMPTY(未选中用例)"
    return f"FAIL({exit_code})"


@dataclass
class ShardResult:
    """单分片执行结果。"""

    worker_id: str
    exit_code: int
    elapsed_seconds: float
    file_count: int
    console_log: Path
    allure_dir: Path
    cache_dir: Path


def _worker_id(index: int) -> str:
    """生成分片 worker 标识，如 gw0。"""
    return f"gw{index}"


def _build_pytest_cmd(
    *,
    allure_dir: Path,
    cache_dir: Path,
    extra_args: list[str],
) -> list[str]:
    """
    构造单分片 pytest 命令行（不含测试文件路径，路径由 AUTO_TEST_FILELIST 注入）。

    `-o cache_dir=...` 放在透传参数之后，避免被用户传入的同名覆盖。

    Args:
        allure_dir: 本分片 Allure 结果目录
        cache_dir: 本分片独立 pytest cache 目录
        extra_args: 透传的额外 pytest 参数

    Returns:
        命令行参数列表
    """
    return [
        sys.executable,
        "-m",
        "pytest",
        "-p",
        FILELIST_PLUGIN,
        "-p",
        PHASE_PLUGIN,
        f"--alluredir={allure_dir}",
        *extra_args,
        "-o",
        f"cache_dir={cache_dir}",
    ]


def run_shards(
    shards: list[list[Path]],
    *,
    extra_args: list[str] | None = None,
    parallel_results_dir: Path | None = None,
    console_log_dir: Path | None = None,
    extra_env: dict[str, str] | None = None,
    worker_ids: list[str] | None = None,
) -> list[ShardResult]:
    """
    并发启动各分片子进程，捕获控制台到文件，返回每片结果。

    Args:
        shards: 非空分片列表（每片为文件路径列表）
        extra_args: 透传给每个分片的额外 pytest 参数
        parallel_results_dir: Allure 多分片根目录；默认 ALLURE_PARALLEL_RESULTS_DIR
        console_log_dir: 控制台日志目录；默认 .artifacts/api/logs/parallel
        extra_env: 注入到每个子进程的额外环境变量
        worker_ids: 自定义分片标识（与 shards 等长，如串行尾段 ["serial"]）；
            缺省按 gw0/gw1... 编号

    Returns:
        各分片 ShardResult（按分片顺序）

    Raises:
        ValueError: worker_ids 长度与 shards 不一致
    """
    if not shards:
        return []
    if worker_ids is not None and len(worker_ids) != len(shards):
        raise ValueError(
            f"worker_ids 长度 {len(worker_ids)} 与分片数 {len(shards)} 不一致"
        )

    def _name(index: int) -> str:
        return worker_ids[index] if worker_ids is not None else _worker_id(index)

    extra = list(extra_args or [])
    results_root = Path(parallel_results_dir or ALLURE_PARALLEL_RESULTS_DIR)
    console_root = Path(
        console_log_dir or (Path(ARTIFACTS_DIR) / "logs" / "parallel")
    )
    results_root.mkdir(parents=True, exist_ok=True)
    console_root.mkdir(parents=True, exist_ok=True)

    processes: list[
        tuple[str, list[Path], Path, Path, Path, float, subprocess.Popen, object]
    ] = []
    for index, files in enumerate(shards):
        worker = _name(index)
        allure_dir = results_root / worker
        allure_dir.mkdir(parents=True, exist_ok=True)
        cache_dir = shard_cache_dir(worker, results_root)
        cache_dir.mkdir(parents=True, exist_ok=True)
        console_log = console_root / f"{worker}.console.log"
        filelist = write_filelist(files, shard_filelist_path(worker, results_root))
        cmd = _build_pytest_cmd(
            allure_dir=allure_dir,
            cache_dir=cache_dir,
            extra_args=extra,
        )

        env = os.environ.copy()
        env["AUTO_TEST_WORKER_ID"] = worker
        if extra_env:
            env.update(extra_env)
        env[FILELIST_ENV] = str(filelist)

        console_fp = open(console_log, "w", encoding="utf-8")
        started = time.perf_counter()
        proc = subprocess.Popen(
            cmd,
            cwd=BASE_DIR,
            env=env,
            stdout=console_fp,
            stderr=subprocess.STDOUT,
            text=True,
        )
        processes.append(
            (worker, files, allure_dir, cache_dir, console_log, started, proc, console_fp)
        )
        print(
            f"[runner] 启动 {worker}: {len(files)} 个文件 -> "
            f"alluredir={allure_dir}",
            flush=True,
        )

    results_by_worker: dict[str, ShardResult] = {}
    pending = {
        proc: (worker, files, allure_dir, cache_dir, console_log, started, console_fp)
        for worker, files, allure_dir, cache_dir, console_log, started, proc, console_fp
        in processes
    }

    while pending:
        for proc in list(pending):
            exit_code = proc.poll()
            if exit_code is None:
                continue
            worker, files, allure_dir, cache_dir, console_log, started, console_fp = (
                pending.pop(proc)
            )
            console_fp.close()
            elapsed = time.perf_counter() - started
            result = ShardResult(
                worker_id=worker,
                exit_code=exit_code,
                elapsed_seconds=elapsed,
                file_count=len(files),
                console_log=console_log,
                allure_dir=allure_dir,
                cache_dir=cache_dir,
            )
            results_by_worker[worker] = result
            status = format_shard_status(exit_code)
            print(
                f"[runner] 完成 {worker}: {status} | "
                f"文件={result.file_count} | 耗时={elapsed:.1f}s | "
                f"控制台={console_log}",
                flush=True,
            )
        if pending:
            time.sleep(0.2)

    return [results_by_worker[_name(i)] for i in range(len(shards))]
