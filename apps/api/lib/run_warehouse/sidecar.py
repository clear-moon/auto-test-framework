"""并行分片旁路 JSONL 写入与合并。"""

from __future__ import annotations

import json
import logging
import os
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from lib import path as lib_path
from lib.run_warehouse.store import finalize_run, get_conn, upsert_case, _compute_summary

logger = logging.getLogger(__name__)


def sidecar_root() -> Path:
    """旁路根目录：环境变量优先，否则读 lib.path（便于测试 monkeypatch）。"""
    override = (os.environ.get("AUTO_TEST_WAREHOUSE_SIDECAR_DIR") or "").strip()
    if override:
        return Path(override)
    return Path(lib_path.WAREHOUSE_SIDECAR_DIR)


def sidecar_dir(run_id: str) -> Path:
    """返回某跑次的旁路目录。"""
    return sidecar_root() / run_id


def remove_sidecar_dir(run_id: str) -> bool:
    """
    删除某跑次旁路目录。

    Returns:
        目录原先存在且删除成功。
    """
    path = sidecar_dir(run_id)
    if not path.exists():
        return False
    try:
        shutil.rmtree(path)
        return True
    except OSError as exc:
        logger.warning("删除 sidecar 失败 %s: %s", path, exc)
        return False


def list_sidecar_run_ids() -> list[str]:
    """列出旁路根目录下的跑次 id（子目录名）。"""
    root = sidecar_root()
    if not root.is_dir():
        return []
    return [child.name for child in root.iterdir() if child.is_dir()]


def cleanup_finished_sidecars(*, keep_run_ids: Sequence[str] | None = None) -> int:
    """
    删除已收尾（或库里已不存在）跑次的 sidecar。

    Args:
        keep_run_ids: 保留的跑次 id；None 时保留 status=running 的跑次。

    Returns:
        实际删除的目录数。
    """
    if keep_run_ids is None:
        from lib.run_warehouse.store import list_running_ids

        keep = set(list_running_ids())
    else:
        keep = set(keep_run_ids)
    deleted = 0
    for run_id in list_sidecar_run_ids():
        if run_id in keep:
            continue
        if remove_sidecar_dir(run_id):
            deleted += 1
    return deleted


def sidecar_path(run_id: str, worker_id: str) -> Path:
    """返回某分片的 JSONL 路径。"""
    return sidecar_dir(run_id) / f"{worker_id}.jsonl"


def append_case_record(
    run_id: str,
    worker_id: str,
    nodeid: str,
    outcome: str,
    duration: float = 0.0,
    message: str | None = None,
) -> None:
    """
    追加一条用例记录到分片 JSONL。

    Args:
        run_id: 跑次 id
        worker_id: 分片 id
        nodeid: pytest nodeid
        outcome: 结果
        duration: 耗时
        message: 失败消息
    """
    path = sidecar_path(run_id, worker_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "nodeid": nodeid,
        "outcome": outcome,
        "duration": duration,
        "message": message,
        "worker_id": worker_id,
    }
    with open(path, "a", encoding="utf-8") as fp:
        fp.write(json.dumps(record, ensure_ascii=False) + "\n")


def _read_jsonl(path: Path) -> tuple[list[dict[str, Any]], int]:
    """
    读取 JSONL，跳过损坏行。

    Returns:
        (有效记录列表, 损坏行数)
    """
    records: list[dict[str, Any]] = []
    bad = 0
    if not path.is_file():
        return records, bad
    with open(path, encoding="utf-8") as fp:
        for line in fp:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                bad += 1
    return records, bad


def merge_into_run(
    run_id: str,
    shard_results: list[Any],
    *,
    runner_exit_code: int,
) -> None:
    """
    合并分片 JSONL 到 run_cases 并收尾跑次。

    Args:
        run_id: 跑次 id
        shard_results: ShardResult 列表（需 worker_id、exit_code）
        runner_exit_code: runner 进程退出码
    """
    side_dir = sidecar_dir(run_id)
    bad_total = 0
    messages: list[str] = []

    if side_dir.is_dir():
        for jsonl in sorted(side_dir.glob("*.jsonl")):
            records, bad = _read_jsonl(jsonl)
            bad_total += bad
            for rec in records:
                upsert_case(
                    run_id,
                    rec.get("nodeid", ""),
                    rec.get("outcome", "error"),
                    float(rec.get("duration") or 0),
                    rec.get("message"),
                    rec.get("worker_id"),
                )

    if bad_total:
        messages.append(f"跳过 {bad_total} 行损坏 JSONL")

    failed_shards = [s for s in shard_results if getattr(s, "exit_code", 0) != 0]
    if failed_shards:
        workers = ", ".join(getattr(s, "worker_id", "?") for s in failed_shards)
        messages.append(f"分片失败: {workers}")

    missing_workers = []
    for shard in shard_results:
        worker = getattr(shard, "worker_id", "")
        path = sidecar_path(run_id, worker)
        if not path.is_file():
            missing_workers.append(worker)
    if missing_workers:
        messages.append(f"缺失旁路文件: {', '.join(missing_workers)}")

    error_message = "; ".join(messages) if messages else None

    with get_conn() as conn:
        summary = _compute_summary(conn, run_id)
    has_fail_cases = (
        int(summary.get("failed") or 0) + int(summary.get("error") or 0) > 0
    )

    if failed_shards and not has_fail_cases:
        finalize_run(
            run_id,
            runner_exit_code,
            status="error",
            error_message=error_message,
        )
    else:
        finalize_run(run_id, runner_exit_code, error_message=error_message)
    # JSONL 已入库，旁路目录只是临时文件
    remove_sidecar_dir(run_id)


def recording_disabled() -> bool:
    """是否跳过记账。"""
    return bool((os.environ.get("AUTO_TEST_NO_RECORD") or "").strip())
