"""跑次仓 SQLite 存取与查询。"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from collections.abc import Sequence
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator

from lib.path import WAREHOUSE_DATA_DIR, WAREHOUSE_DB_PATH

_SINCE_RE = re.compile(r"^\d+[hd]$")
_ZOMBIE_HOURS = 2
_FAIL_OUTCOMES = ("failed", "error")
_PASS_OUTCOMES = ("passed", "xpassed")
_FLAKY_OUTCOMES = ("passed", "xpassed", "failed", "error")
_NONPASS_OUTCOMES = ("failed", "error", "xfailed", "skipped")
_OUTCOME_ORDER = {name: i for i, name in enumerate(_NONPASS_OUTCOMES)}
_COUNT_KEYS = ("passed", "failed", "error", "xfailed", "skipped", "xpassed")


class UnknownRunIdsError(LookupError):
    """部分跑次 id 在仓里不存在。"""

    def __init__(self, run_ids: tuple[str, ...]) -> None:
        self.run_ids = run_ids
        super().__init__(f"跑次不存在: {', '.join(run_ids)}")


class NoRunsError(LookupError):
    """仓里没有任何跑次。"""


# 可注入，供测试隔离
_db_path = WAREHOUSE_DB_PATH
_data_dir = WAREHOUSE_DATA_DIR


def _effective_db_path() -> str:
    """当前生效的库路径（支持测试环境变量覆盖）。"""
    override = (os.environ.get("AUTO_TEST_WAREHOUSE_DB_PATH") or "").strip()
    return override if override else _db_path


def _effective_data_dir() -> str:
    """当前生效的数据目录。"""
    override = (os.environ.get("AUTO_TEST_WAREHOUSE_DATA_DIR") or "").strip()
    if override:
        return override
    return os.path.dirname(_effective_db_path())


def set_db_path(path: str) -> None:
    """测试用：切换 SQLite 路径。"""
    global _db_path, _data_dir
    _db_path = path
    _data_dir = os.path.dirname(path)


def reset_db_path() -> None:
    """测试用：恢复默认路径。"""
    global _db_path, _data_dir
    _db_path = WAREHOUSE_DB_PATH
    _data_dir = WAREHOUSE_DATA_DIR


def _utc_now() -> str:
    """返回 UTC ISO8601 时间字符串。"""
    return datetime.now(timezone.utc).isoformat()


def parse_since(since: str) -> datetime:
    """
    解析 --since 为 UTC 起始时间。

    Args:
        since: 如 24h、7d

    Returns:
        UTC datetime

    Raises:
        ValueError: 格式非法
    """
    if not _SINCE_RE.match(since):
        raise ValueError(f"非法 --since 格式: {since}，应为 ^\\d+[hd]$")
    unit = since[-1]
    amount = int(since[:-1])
    delta = timedelta(hours=amount) if unit == "h" else timedelta(days=amount)
    return datetime.now(timezone.utc) - delta


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """获取 SQLite 连接。"""
    conn = sqlite3.connect(_effective_db_path(), check_same_thread=False, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    """返回表已有列名。"""
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {row[1] for row in rows}


def _add_column_if_missing(conn: sqlite3.Connection, table: str, col: str, ddl: str) -> None:
    """ALTER TABLE 补列（已存在则跳过）。"""
    if col in _table_columns(conn, table):
        return
    conn.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")


def ensure_schema() -> None:
    """确保数据目录、runs/run_cases 表与索引存在。"""
    os.makedirs(_effective_data_dir(), exist_ok=True)
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS runs (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                started_at TEXT,
                finished_at TEXT,
                biz TEXT NOT NULL,
                env TEXT NOT NULL,
                paths_json TEXT NOT NULL,
                marker TEXT,
                status TEXT NOT NULL,
                summary_json TEXT,
                report_path TEXT,
                report_available INTEGER NOT NULL DEFAULT 0,
                exit_code INTEGER,
                error_message TEXT,
                pid INTEGER,
                trigger TEXT,
                shard_count INTEGER NOT NULL DEFAULT 1,
                command TEXT
            )
            """
        )
        _add_column_if_missing(conn, "runs", "trigger", "trigger TEXT")
        _add_column_if_missing(conn, "runs", "shard_count", "shard_count INTEGER NOT NULL DEFAULT 1")
        _add_column_if_missing(conn, "runs", "command", "command TEXT")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS run_cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                nodeid TEXT NOT NULL,
                outcome TEXT NOT NULL,
                duration REAL NOT NULL DEFAULT 0,
                message TEXT,
                worker_id TEXT,
                UNIQUE(run_id, nodeid)
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_runs_biz_env_created ON runs(biz, env, created_at)"
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_run_cases_run_id ON run_cases(run_id)")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_run_cases_nodeid_run ON run_cases(nodeid, run_id)"
        )
        conn.commit()


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    """将 runs Row 转为对外字典。"""
    if row is None:
        return None
    data = dict(row)
    data["paths"] = json.loads(data.pop("paths_json") or "[]")
    summary_raw = data.pop("summary_json", None)
    data["summary"] = json.loads(summary_raw) if summary_raw else None
    data["report_available"] = bool(data.get("report_available"))
    return data


def _reap_stale_running(conn: sqlite3.Connection) -> None:
    """将超时 running 跑次标为 error。"""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=_ZOMBIE_HOURS)
    cutoff_str = cutoff.isoformat()
    conn.execute(
        """
        UPDATE runs
        SET status = 'error',
            finished_at = ?,
            error_message = '跑次超时未收尾（僵尸收口，超过 2 小时仍为 running）'
        WHERE status = 'running' AND created_at < ?
        """,
        (_utc_now(), cutoff_str),
    )


def create_run(
    *,
    biz: str,
    env: str,
    paths: list[str],
    trigger: str,
    shard_count: int = 1,
    command: str | None = None,
    marker: str | None = None,
    status: str = "running",
) -> dict[str, Any]:
    """
    创建跑次记录。

    Args:
        biz: 业务线
        env: 环境
        paths: 路径列表
        trigger: pytest 或 runner
        shard_count: 分片数
        command: 完整命令行
        marker: pytest -m
        status: 初始状态，默认 running

    Returns:
        跑次字典
    """
    ensure_schema()
    run_id = uuid.uuid4().hex
    now = _utc_now()
    with get_conn() as conn:
        _reap_stale_running(conn)
        conn.execute(
            """
            INSERT INTO runs (
                id, created_at, started_at, biz, env, paths_json, marker,
                status, report_available, trigger, shard_count, command
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
            """,
            (
                run_id,
                now,
                now,
                biz,
                env,
                json.dumps(paths, ensure_ascii=False),
                marker,
                status,
                trigger,
                shard_count,
                command,
            ),
        )
        conn.commit()
    result = get_run(run_id)
    assert result is not None
    return result


def upsert_case(
    run_id: str,
    nodeid: str,
    outcome: str,
    duration: float = 0.0,
    message: str | None = None,
    worker_id: str | None = None,
) -> None:
    """
    按 (run_id, nodeid) UPSERT 用例结果。

    Args:
        run_id: 跑次 id
        nodeid: pytest nodeid
        outcome: passed/failed/skipped/error/xfailed/xpassed
        duration: 耗时秒
        message: 失败 / skip / xfail 原因（截断）
        worker_id: 分片 id
    """
    ensure_schema()
    if message and len(message) > 2000:
        message = message[:2000]
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO run_cases (run_id, nodeid, outcome, duration, message, worker_id)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id, nodeid) DO UPDATE SET
                outcome = excluded.outcome,
                duration = excluded.duration,
                message = excluded.message,
                worker_id = excluded.worker_id
            """,
            (run_id, nodeid, outcome, duration, message, worker_id),
        )
        conn.commit()


def _tally_rows(rows: Sequence[Any]) -> dict[str, Any]:
    """按 outcome 拆开计数；failed_names 仅含 failed/error。"""
    counts = {key: 0 for key in _COUNT_KEYS}
    duration_total = 0.0
    failed_names: list[str] = []
    for row in rows:
        outcome = row["outcome"]
        duration_total += float(row["duration"] or 0)
        if outcome in counts:
            counts[outcome] += 1
        if outcome in _FAIL_OUTCOMES:
            failed_names.append(row["nodeid"])
    counts["tests"] = len(rows)
    counts["duration"] = round(duration_total, 3)
    counts["failed_names"] = failed_names
    return counts


def _fail_count(summary: dict[str, Any]) -> int:
    """failed + error 条数（兼容旧 summary 把 error 并进 failed）。"""
    return int(summary.get("failed") or 0) + int(summary.get("error") or 0)


def _compute_summary(conn: sqlite3.Connection, run_id: str) -> dict[str, Any]:
    """从 run_cases 汇总 summary_json。"""
    rows = conn.execute(
        "SELECT nodeid, outcome, duration FROM run_cases WHERE run_id = ?",
        (run_id,),
    ).fetchall()
    return _tally_rows(rows)


def finalize_run(
    run_id: str,
    exit_code: int,
    *,
    status: str | None = None,
    error_message: str | None = None,
) -> dict[str, Any] | None:
    """
    收尾跑次：汇总 summary、写状态与时间。

    Args:
        run_id: 跑次 id
        exit_code: 进程退出码
        status: 显式状态；省略则按用例 failed/error 判断
        error_message: 附加错误说明

    Returns:
        更新后的跑次
    """
    ensure_schema()
    now = _utc_now()
    with get_conn() as conn:
        summary = _compute_summary(conn, run_id)
        has_fail = _fail_count(summary) > 0
        if status is None:
            final_status = "failed" if has_fail else "passed"
        else:
            final_status = status
        conn.execute(
            """
            UPDATE runs SET
                finished_at = ?,
                exit_code = ?,
                status = ?,
                summary_json = ?,
                error_message = ?
            WHERE id = ?
            """,
            (
                now,
                exit_code,
                final_status,
                json.dumps(summary, ensure_ascii=False),
                error_message,
                run_id,
            ),
        )
        conn.commit()
    return get_run(run_id)


def get_run(run_id: str) -> dict[str, Any] | None:
    """按 id 查询跑次。"""
    ensure_schema()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    return _row_to_dict(row)


def list_runs(
    *,
    limit: int = 20,
    biz: str | None = None,
    env: str | None = None,
    status: str | None = None,
    since: str | None = None,
) -> list[dict[str, Any]]:
    """
    按条件列出跑次（created_at 倒序）。

    Args:
        limit: 条数上限
        biz: 业务线过滤
        env: 环境过滤
        status: 状态过滤
        since: 时间窗，如 7d

    Returns:
        跑次列表
    """
    ensure_schema()
    clauses: list[str] = []
    params: list[Any] = []
    if biz:
        clauses.append("biz = ?")
        params.append(biz)
    if env:
        clauses.append("env = ?")
        params.append(env)
    if status:
        clauses.append("status = ?")
        params.append(status)
    if since:
        since_dt = parse_since(since)
        clauses.append("created_at >= ?")
        params.append(since_dt.isoformat())
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM runs {where} ORDER BY created_at DESC LIMIT ?",
            params,
        ).fetchall()
    return [_row_to_dict(r) for r in rows if r is not None]  # type: ignore[misc]


def stats(
    *,
    biz: str | None = None,
    env: str | None = None,
    since: str = "7d",
) -> dict[str, Any]:
    """
    时间窗内通过率与失败 Top。

    Args:
        biz: 业务线
        env: 环境
        since: 默认 7d

    Returns:
        统计字典
    """
    ensure_schema()
    since_dt = parse_since(since)
    clauses = ["created_at >= ?", "status IN ('passed', 'failed', 'error')"]
    params: list[Any] = [since_dt.isoformat()]
    if biz:
        clauses.append("biz = ?")
        params.append(biz)
    if env:
        clauses.append("env = ?")
        params.append(env)
    where = " AND ".join(clauses)
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT summary_json FROM runs WHERE {where}",
            params,
        ).fetchall()
        passed_total = failed_total = 0
        for row in rows:
            raw = row["summary_json"]
            if not raw:
                continue
            s = json.loads(raw)
            passed_total += int(s.get("passed") or 0)
            failed_total += _fail_count(s)
        denom = passed_total + failed_total
        pass_rate = (passed_total / denom) if denom > 0 else None

        fail_rows = conn.execute(
            f"""
            SELECT rc.nodeid, COUNT(*) AS cnt
            FROM run_cases rc
            INNER JOIN runs r ON r.id = rc.run_id
            WHERE r.created_at >= ?
              AND rc.outcome IN ('failed', 'error')
              {(" AND r.biz = ?" if biz else "")}
              {(" AND r.env = ?" if env else "")}
            GROUP BY rc.nodeid
            ORDER BY cnt DESC
            LIMIT 10
            """,
            tuple(
                [since_dt.isoformat()]
                + ([biz] if biz else [])
                + ([env] if env else [])
            ),
        ).fetchall()
    top_failed = [{"nodeid": r["nodeid"], "count": r["cnt"]} for r in fail_rows]
    return {
        "since": since,
        "biz": biz,
        "env": env,
        "passed": passed_total,
        "failed": failed_total,
        "pass_rate": pass_rate,
        "top_failed": top_failed,
    }


def distinct_nodeids_matching(substring: str) -> list[str]:
    """
    大小写敏感子串匹配 distinct nodeid。

    Args:
        substring: 子串

    Returns:
        排序后的 nodeid 列表
    """
    ensure_schema()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT DISTINCT nodeid FROM run_cases WHERE nodeid LIKE ? ORDER BY nodeid",
            (f"%{substring}%",),
        ).fetchall()
    return [r["nodeid"] for r in rows]


def _flaky_bucket(outcome: str) -> str | None:
    """把 outcome 归成 pass / fail；skip、xfail 不参与 Flaky 判定。"""
    if outcome in _FAIL_OUTCOMES:
        return "fail"
    if outcome in _PASS_OUTCOMES:
        return "pass"
    return None


def _count_flips(buckets: list[str]) -> int:
    """统计 pass↔fail 翻转次数。"""
    compact: list[str] = []
    for bucket in buckets:
        if not compact or compact[-1] != bucket:
            compact.append(bucket)
    return max(len(compact) - 1, 0)


def flaky_report(
    *,
    biz: str | None = None,
    env: str | None = None,
    since: str = "7d",
    limit: int = 50,
) -> dict[str, Any]:
    """
    时间窗内既有通过又有失败的用例，按失败率排序。

    skip / xfail 不计入；xpassed 视为通过。

    Args:
        biz: 业务线
        env: 环境
        since: 时间窗，默认 7d
        limit: 返回条数上限

    Returns:
        since / biz / env / count / items
    """
    ensure_schema()
    since_dt = parse_since(since)
    clauses = [
        "r.created_at >= ?",
        "r.status IN ('passed', 'failed', 'error')",
        f"rc.outcome IN ({','.join('?' * len(_FLAKY_OUTCOMES))})",
    ]
    params: list[Any] = [since_dt.isoformat(), *_FLAKY_OUTCOMES]
    if biz:
        clauses.append("r.biz = ?")
        params.append(biz)
    if env:
        clauses.append("r.env = ?")
        params.append(env)
    where = " AND ".join(clauses)
    with get_conn() as conn:
        rows = conn.execute(
            f"""
            SELECT rc.nodeid, rc.outcome, rc.run_id, r.biz, r.env,
                   COALESCE(r.finished_at, r.created_at) AS at
            FROM run_cases rc
            INNER JOIN runs r ON r.id = rc.run_id
            WHERE {where}
            ORDER BY rc.nodeid, at
            """,
            params,
        ).fetchall()

    grouped: dict[str, list[Any]] = {}
    for row in rows:
        grouped.setdefault(row["nodeid"], []).append(row)

    items: list[dict[str, Any]] = []
    for nodeid, history in grouped.items():
        buckets: list[str] = []
        passed = failed = 0
        for row in history:
            bucket = _flaky_bucket(row["outcome"])
            if bucket is None:
                continue
            buckets.append(bucket)
            if bucket == "pass":
                passed += 1
            else:
                failed += 1
        if passed <= 0 or failed <= 0:
            continue
        last = history[-1]
        denom = passed + failed
        items.append(
            {
                "nodeid": nodeid,
                "passed": passed,
                "failed": failed,
                "runs": denom,
                "fail_rate": round(failed / denom, 4) if denom else 0.0,
                "flips": _count_flips(buckets),
                "last_outcome": last["outcome"],
                "last_at": last["at"],
                "last_run_id": last["run_id"],
                "biz": last["biz"],
                "env": last["env"],
            }
        )
    items.sort(key=lambda item: (-item["fail_rate"], -item["flips"], -item["failed"], item["nodeid"]))
    items = items[:limit]
    return {
        "since": since,
        "biz": biz,
        "env": env,
        "count": len(items),
        "items": items,
    }


def case_history(nodeid: str, limit: int = 10) -> list[dict[str, Any]]:
    """
    某 nodeid 最近 N 次结果（按跑次 finished_at 倒序）。

    Args:
        nodeid: 完整 pytest nodeid
        limit: 条数

    Returns:
        历史记录列表
    """
    ensure_schema()
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT rc.nodeid, rc.outcome, rc.duration, rc.message, rc.worker_id,
                   r.id AS run_id, r.biz, r.env, r.status AS run_status,
                   r.finished_at, r.created_at
            FROM run_cases rc
            INNER JOIN runs r ON r.id = rc.run_id
            WHERE rc.nodeid = ?
            ORDER BY COALESCE(r.finished_at, r.created_at) DESC
            LIMIT ?
            """,
            (nodeid, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def _unique_run_ids(run_ids: Sequence[str]) -> list[str]:
    """去空白、去重并保持原顺序。"""
    unique: list[str] = []
    seen: set[str] = set()
    for raw in run_ids:
        rid = str(raw).strip()
        if not rid or rid in seen:
            continue
        seen.add(rid)
        unique.append(rid)
    return unique


def nonpass_report(run_id: str | None = None) -> dict[str, Any]:
    """
    单次跑次的非通过清单（failed / error / xfailed / skipped）。

    Args:
        run_id: 指定跑次；None 表示最近一次（created_at 倒序）

    Returns:
        run_id / biz / env / status / summary / items

    Raises:
        NoRunsError: 仓里没有任何跑次
        UnknownRunIdsError: 指定 run_id 不存在
    """
    ensure_schema()
    if run_id:
        run = get_run(run_id)
        if run is None:
            raise UnknownRunIdsError((run_id,))
    else:
        runs = list_runs(limit=1)
        if not runs:
            raise NoRunsError("无跑次记录")
        run = runs[0]
        run_id = run["id"]

    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT nodeid, outcome, duration, message
            FROM run_cases
            WHERE run_id = ?
            """,
            (run_id,),
        ).fetchall()

    tallied = _tally_rows(rows)
    items: list[dict[str, Any]] = []
    for row in rows:
        if row["outcome"] not in _NONPASS_OUTCOMES:
            continue
        items.append(
            {
                "nodeid": row["nodeid"],
                "outcome": row["outcome"],
                "duration": round(float(row["duration"] or 0), 3),
                "message": row["message"],
            }
        )
    items.sort(key=lambda item: (_OUTCOME_ORDER.get(item["outcome"], 9), item["nodeid"]))
    return {
        "run_id": run_id,
        "biz": run["biz"],
        "env": run["env"],
        "status": run["status"],
        "summary": {key: tallied[key] for key in ("tests", *_COUNT_KEYS)},
        "duration": tallied["duration"],
        "items": items,
    }


def failed_nodeids(run_ids: Sequence[str]) -> list[str]:
    """
    取出一个或多个跑次中 failed/error 的 nodeid 并集。

    Args:
        run_ids: 跑次 id，可重复；空字符串会被丢掉

    Returns:
        按 nodeid 排序的去重列表；不含 passed / skipped / xfailed / xpassed

    Raises:
        ValueError: 没有有效 run_id
        UnknownRunIdsError: 存在未知跑次
    """
    unique = _unique_run_ids(run_ids)
    if not unique:
        raise ValueError("至少需要一个 run_id")
    ensure_schema()
    placeholders = ",".join("?" * len(unique))
    with get_conn() as conn:
        found_rows = conn.execute(
            f"SELECT id FROM runs WHERE id IN ({placeholders})",
            unique,
        ).fetchall()
        found = {row["id"] for row in found_rows}
        missing = tuple(rid for rid in unique if rid not in found)
        if missing:
            raise UnknownRunIdsError(missing)
        case_rows = conn.execute(
            f"""
            SELECT DISTINCT nodeid FROM run_cases
            WHERE run_id IN ({placeholders})
              AND outcome IN ({",".join("?" * len(_FAIL_OUTCOMES))})
            ORDER BY nodeid
            """,
            (*unique, *_FAIL_OUTCOMES),
        ).fetchall()
    return [row["nodeid"] for row in case_rows]


def infer_rerun_env(run_ids: Sequence[str]) -> str | None:
    """
    跑次环境一致时返回该 env，否则 None（调用方应已确认跑次存在）。

    Args:
        run_ids: 跑次 id

    Returns:
        单一 env，或环境不一致 / 无有效 id 时为 None
    """
    unique = _unique_run_ids(run_ids)
    if not unique:
        return None
    ensure_schema()
    placeholders = ",".join("?" * len(unique))
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT DISTINCT env FROM runs WHERE id IN ({placeholders})",
            unique,
        ).fetchall()
    envs = [row["env"] for row in rows]
    if len(envs) == 1:
        return envs[0]
    return None


def list_running_ids() -> list[str]:
    """返回当前 status=running 的跑次 id。"""
    ensure_schema()
    with get_conn() as conn:
        rows = conn.execute("SELECT id FROM runs WHERE status = 'running'").fetchall()
    return [row["id"] for row in rows]


def _vacuum() -> None:
    """VACUUM 收缩库文件；必须在自动提交模式下执行。"""
    conn = sqlite3.connect(_effective_db_path(), check_same_thread=False, timeout=30.0)
    try:
        conn.isolation_level = None
        conn.execute("VACUUM")
    finally:
        conn.close()


def prune(*, before: str = "30d", dry_run: bool = False, vacuum: bool = True) -> dict[str, Any]:
    """
    删除早于时间窗的跑次及用例，并清掉已收尾跑次的 sidecar。

    running 中的跑次即使过期也不删。VACUUM 仅在实际删除后执行。

    Args:
        before: 时间窗，如 30d、24h
        dry_run: 只统计不删除
        vacuum: 删除后是否 VACUUM

    Returns:
        统计字典（dry_run 时 deleted_* 表示将删除的数量）
    """
    cutoff = parse_since(before)
    cutoff_str = cutoff.isoformat()
    ensure_schema()
    running_ids = list_running_ids()
    with get_conn() as conn:
        run_rows = conn.execute(
            """
            SELECT id FROM runs
            WHERE created_at < ? AND status != 'running'
            """,
            (cutoff_str,),
        ).fetchall()
        run_ids = [row["id"] for row in run_rows]
        deleted_cases = 0
        if run_ids:
            placeholders = ",".join("?" * len(run_ids))
            deleted_cases = conn.execute(
                f"SELECT COUNT(*) FROM run_cases WHERE run_id IN ({placeholders})",
                run_ids,
            ).fetchone()[0]
            if not dry_run:
                conn.execute(
                    f"DELETE FROM run_cases WHERE run_id IN ({placeholders})",
                    run_ids,
                )
                conn.execute(
                    f"DELETE FROM runs WHERE id IN ({placeholders})",
                    run_ids,
                )
            conn.commit()

    from lib.run_warehouse.sidecar import cleanup_finished_sidecars, list_sidecar_run_ids

    keep = set(running_ids)
    if dry_run:
        deleted_sidecars = sum(1 for rid in list_sidecar_run_ids() if rid not in keep)
        did_vacuum = False
    else:
        deleted_sidecars = cleanup_finished_sidecars(keep_run_ids=running_ids)
        did_vacuum = False
        if vacuum:
            _vacuum()
            did_vacuum = True

    return {
        "before": before,
        "cutoff": cutoff_str,
        "dry_run": dry_run,
        "deleted_runs": len(run_ids),
        "deleted_cases": deleted_cases,
        "deleted_sidecars": deleted_sidecars,
        "kept_running": len(running_ids),
        "vacuum": did_vacuum,
    }

