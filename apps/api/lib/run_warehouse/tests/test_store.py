"""store 单元测试。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from lib.run_warehouse.infer import infer_biz_from_paths
from lib.run_warehouse.sidecar import sidecar_dir
from lib.run_warehouse.store import (
    NoRunsError,
    UnknownRunIdsError,
    case_history,
    create_run,
    distinct_nodeids_matching,
    failed_nodeids,
    finalize_run,
    flaky_report,
    get_conn,
    get_run,
    infer_rerun_env,
    list_runs,
    list_running_ids,
    nonpass_report,
    parse_since,
    prune,
    stats,
    upsert_case,
)


def _backdate(run_id: str, days: int) -> None:
    """把跑次 created_at 改到若干天前。"""
    ts = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with get_conn() as conn:
        conn.execute("UPDATE runs SET created_at = ? WHERE id = ?", (ts, run_id))
        conn.commit()


def test_infer_biz_mixed(warehouse_db) -> None:
    """跨 biz 路径推断为 mixed。"""
    biz = infer_biz_from_paths(
        ["tests/biz/demo/testcases/a.py", "tests/biz/demo_auth/testcases/b.py"]
    )
    assert biz == "mixed"


def test_create_upsert_finalize(warehouse_db) -> None:
    """建跑次、UPSERT 用例、收尾汇总。"""
    run = create_run(
        biz="demo",
        env="beta",
        paths=["tests/biz/demo/testcases/test_a.py"],
        trigger="pytest",
    )
    run_id = run["id"]
    upsert_case(run_id, "tests/biz/demo/testcases/test_a.py::test_ok", "passed", 0.1)
    upsert_case(run_id, "tests/biz/demo/testcases/test_a.py::test_bad", "failed", 0.2, "assert 1==2")
    upsert_case(run_id, "tests/biz/demo/testcases/test_a.py::test_ok", "failed", 0.3, "rerun fail")
    finalize_run(run_id, 1)
    updated = get_run(run_id)
    assert updated is not None
    assert updated["status"] == "failed"
    assert updated["summary"]["tests"] == 2
    assert updated["summary"]["passed"] == 0
    assert updated["summary"]["failed"] == 2
    assert updated["summary"]["error"] == 0
    assert updated["summary"]["xfailed"] == 0
    assert updated["summary"]["skipped"] == 0


def test_stats_pass_rate_zero_denominator(warehouse_db) -> None:
    """无跑次时通过率应为 null。"""
    data = stats(since="7d")
    assert data["pass_rate"] is None
    assert data["passed"] == 0
    assert data["failed"] == 0


def test_list_runs_filter(warehouse_db) -> None:
    """按 biz 过滤列表。"""
    create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    create_run(biz="demo_b", env="beta", paths=["p"], trigger="pytest")
    rows = list_runs(biz="demo", limit=10)
    assert len(rows) == 1
    assert rows[0]["biz"] == "demo"


def test_case_history(warehouse_db) -> None:
    """用例历史按时间倒序。"""
    r1 = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    upsert_case(r1["id"], "tests/biz/demo/testcases/t.py::test_x", "passed")
    finalize_run(r1["id"], 0)
    r2 = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    upsert_case(r2["id"], "tests/biz/demo/testcases/t.py::test_x", "failed", message="err")
    finalize_run(r2["id"], 1)
    hist = case_history("tests/biz/demo/testcases/t.py::test_x", limit=5)
    assert len(hist) == 2
    assert hist[0]["outcome"] == "failed"
    assert hist[1]["outcome"] == "passed"


def test_flaky_report_only_includes_pass_and_fail(warehouse_db) -> None:
    """既通过又失败才进榜；纯失败 / 纯通过 / 仅 skip 都不算。"""
    node_flaky = "tests/biz/demo/testcases/a.py::test_flaky"
    node_fail = "tests/biz/demo/testcases/a.py::test_always_fail"
    node_pass = "tests/biz/demo/testcases/a.py::test_always_pass"
    node_skip = "tests/biz/demo/testcases/a.py::test_skip_then_fail"

    r1 = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    upsert_case(r1["id"], node_flaky, "passed")
    upsert_case(r1["id"], node_fail, "failed")
    upsert_case(r1["id"], node_pass, "passed")
    upsert_case(r1["id"], node_skip, "skipped")
    finalize_run(r1["id"], 1)

    r2 = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    upsert_case(r2["id"], node_flaky, "failed")
    upsert_case(r2["id"], node_fail, "failed")
    upsert_case(r2["id"], node_pass, "passed")
    upsert_case(r2["id"], node_skip, "failed")
    finalize_run(r2["id"], 1)

    data = flaky_report(since="7d")
    nodeids = [item["nodeid"] for item in data["items"]]
    assert nodeids == [node_flaky]
    item = data["items"][0]
    assert item["passed"] == 1
    assert item["failed"] == 1
    assert item["flips"] == 1
    assert item["fail_rate"] == 0.5
    assert item["last_outcome"] == "failed"


def test_flaky_report_sorts_by_fail_rate_and_filters(warehouse_db) -> None:
    """失败率高的排前面；biz / 时间窗过滤生效。"""
    node_high = "tests/biz/demo/testcases/a.py::test_high"
    node_low = "tests/biz/demo/testcases/a.py::test_low"
    node_other = "tests/biz/demo_a/testcases/a.py::test_other"

    for outcome in ("passed", "failed", "failed"):
        run = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
        upsert_case(run["id"], node_high, outcome)
        finalize_run(run["id"], 0 if outcome == "passed" else 1)

    for outcome in ("passed", "passed", "failed"):
        run = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
        upsert_case(run["id"], node_low, outcome)
        finalize_run(run["id"], 0 if outcome == "passed" else 1)

    other = create_run(biz="demo_a", env="beta", paths=["p"], trigger="pytest")
    upsert_case(other["id"], node_other, "passed")
    finalize_run(other["id"], 0)
    other2 = create_run(biz="demo_a", env="beta", paths=["p"], trigger="pytest")
    upsert_case(other2["id"], node_other, "failed")
    finalize_run(other2["id"], 1)

    ranked = [item["nodeid"] for item in flaky_report(since="7d", biz="demo")["items"]]
    assert ranked == [node_high, node_low]
    assert flaky_report(since="7d", biz="demo")["items"][0]["fail_rate"] == 0.6667

    old = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    upsert_case(old["id"], "tests/biz/demo/testcases/a.py::test_old", "passed")
    finalize_run(old["id"], 0)
    old2 = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    upsert_case(old2["id"], "tests/biz/demo/testcases/a.py::test_old", "failed")
    finalize_run(old2["id"], 1)
    ts = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
    with get_conn() as conn:
        conn.execute(
            "UPDATE runs SET created_at = ?, finished_at = ? WHERE id IN (?, ?)",
            (ts, ts, old["id"], old2["id"]),
        )
        conn.commit()
    nodeids = [item["nodeid"] for item in flaky_report(since="7d", biz="demo")["items"]]
    assert "tests/biz/demo/testcases/a.py::test_old" not in nodeids


def test_distinct_nodeids(warehouse_db) -> None:
    """子串匹配 nodeid。"""
    run = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    upsert_case(run["id"], "tests/biz/demo/testcases/t.py::test_only", "passed")
    matches = distinct_nodeids_matching("test_only")
    assert matches == ["tests/biz/demo/testcases/t.py::test_only"]


def test_parse_since_invalid() -> None:
    """非法 since 抛 ValueError。"""
    with pytest.raises(ValueError):
        parse_since("bad")


def test_failed_nodeids_union_excludes_non_fail(warehouse_db) -> None:
    """多次跑次取 failed/error 并集，不含 passed/skipped/xfailed。"""
    r1 = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(r1["id"], "tests/a.py::test_fail", "failed")
    upsert_case(r1["id"], "tests/a.py::test_pass", "passed")
    upsert_case(r1["id"], "tests/a.py::test_skip", "skipped")
    upsert_case(r1["id"], "tests/a.py::test_xfail", "xfailed")
    finalize_run(r1["id"], 1)
    r2 = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(r2["id"], "tests/a.py::test_fail", "failed")
    upsert_case(r2["id"], "tests/b.py::test_err", "error")
    upsert_case(r2["id"], "tests/b.py::test_ok", "passed")
    finalize_run(r2["id"], 1)

    nodeids = failed_nodeids([r1["id"], r2["id"], r1["id"]])
    assert nodeids == ["tests/a.py::test_fail", "tests/b.py::test_err"]


def test_failed_nodeids_unknown_run(warehouse_db) -> None:
    """未知跑次抛 UnknownRunIdsError。"""
    with pytest.raises(UnknownRunIdsError) as exc:
        failed_nodeids(["missing-id"])
    assert "missing-id" in exc.value.run_ids


def test_failed_nodeids_empty(warehouse_db) -> None:
    """无有效 run_id 抛 ValueError。"""
    with pytest.raises(ValueError, match="至少需要一个 run_id"):
        failed_nodeids(["  ", ""])


def test_summary_splits_skip_xfail_error(warehouse_db) -> None:
    """收尾时 skipped / xfailed / error 分开计数，不再并进 skipped/failed。"""
    run = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(run["id"], "tests/a.py::test_ok", "passed")
    upsert_case(run["id"], "tests/a.py::test_fail", "failed", message="assert 1==2")
    upsert_case(run["id"], "tests/a.py::test_err", "error", message="setup boom")
    upsert_case(run["id"], "tests/a.py::test_xfail", "xfailed", message="暂未上线")
    upsert_case(run["id"], "tests/a.py::test_skip", "skipped", message="Skipped: 环境门禁")
    finalize_run(run["id"], 1)
    summary = get_run(run["id"])["summary"]
    assert summary["tests"] == 5
    assert summary["passed"] == 1
    assert summary["failed"] == 1
    assert summary["error"] == 1
    assert summary["xfailed"] == 1
    assert summary["skipped"] == 1
    assert summary["failed_names"] == ["tests/a.py::test_fail", "tests/a.py::test_err"]


def test_nonpass_report_latest_and_items(warehouse_db) -> None:
    """省略 run_id 取最近一次；items 按 outcome 再按 nodeid，含 skip 原因。"""
    old = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(old["id"], "tests/old.py::test_fail", "failed", message="old")
    finalize_run(old["id"], 1)
    new = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    upsert_case(new["id"], "tests/a.py::test_ok", "passed")
    upsert_case(new["id"], "tests/a.py::test_skip", "skipped", message="Skipped: 环境门禁")
    upsert_case(new["id"], "tests/a.py::test_fail", "failed", message="AssertionError: 差 3 个")
    upsert_case(new["id"], "tests/a.py::test_xfail", "xfailed", message="暂未上线")
    finalize_run(new["id"], 1)

    report = nonpass_report()
    assert report["run_id"] == new["id"]
    assert report["env"] == "beta"
    assert report["summary"]["passed"] == 1
    assert report["summary"]["failed"] == 1
    assert report["summary"]["xfailed"] == 1
    assert report["summary"]["skipped"] == 1
    assert [item["outcome"] for item in report["items"]] == ["failed", "xfailed", "skipped"]
    assert report["items"][0]["message"] == "AssertionError: 差 3 个"
    assert report["items"][2]["message"] == "Skipped: 环境门禁"

    by_id = nonpass_report(old["id"])
    assert by_id["run_id"] == old["id"]
    assert [item["nodeid"] for item in by_id["items"]] == ["tests/old.py::test_fail"]


def test_nonpass_report_all_passed(warehouse_db) -> None:
    """全通过时 items 为空，计数仍完整。"""
    run = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(run["id"], "tests/a.py::test_ok", "passed")
    finalize_run(run["id"], 0)
    report = nonpass_report(run["id"])
    assert report["items"] == []
    assert report["summary"]["passed"] == 1
    assert report["summary"]["tests"] == 1


def test_nonpass_report_unknown_and_empty(warehouse_db) -> None:
    """无跑次 / 未知 id 抛错。"""
    with pytest.raises(NoRunsError):
        nonpass_report()
    with pytest.raises(UnknownRunIdsError) as exc:
        nonpass_report("missing-id")
    assert "missing-id" in exc.value.run_ids


def test_infer_rerun_env_same_and_mixed(warehouse_db) -> None:
    """环境一致返回该 env，不一致返回 None。"""
    a = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    b = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    c = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    assert infer_rerun_env([a["id"], b["id"]]) == "test"
    assert infer_rerun_env([a["id"], c["id"]]) is None


def test_prune_deletes_old_keeps_recent_and_running(warehouse_db) -> None:
    """过期跑次连同用例删除；30 天内与 running 保留。"""
    old = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(old["id"], "tests/a.py::test_old", "failed", message="old")
    finalize_run(old["id"], 1)
    _backdate(old["id"], 40)

    recent = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(recent["id"], "tests/a.py::test_new", "passed")
    finalize_run(recent["id"], 0)

    running = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(running["id"], "tests/a.py::test_live", "passed")
    _backdate(running["id"], 40)

    result = prune(before="30d", vacuum=False)
    assert result["deleted_runs"] == 1
    assert result["deleted_cases"] == 1
    assert result["kept_running"] == 1
    assert result["dry_run"] is False
    assert get_run(old["id"]) is None
    assert get_run(recent["id"]) is not None
    assert get_run(running["id"]) is not None
    assert list_running_ids() == [running["id"]]


def test_prune_dry_run_does_not_delete(warehouse_db) -> None:
    """dry_run 只统计。"""
    run = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(run["id"], "tests/a.py::test_old", "failed")
    finalize_run(run["id"], 1)
    _backdate(run["id"], 40)

    result = prune(before="30d", dry_run=True, vacuum=True)
    assert result["dry_run"] is True
    assert result["deleted_runs"] == 1
    assert result["deleted_cases"] == 1
    assert result["vacuum"] is False
    assert get_run(run["id"]) is not None


def test_prune_removes_finished_sidecars(warehouse_db) -> None:
    """已收尾跑次的 sidecar 一并清掉，即使跑次仍保留。"""
    run = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    finalize_run(run["id"], 0)
    leftover = sidecar_dir(run["id"])
    leftover.mkdir(parents=True, exist_ok=True)
    (leftover / "gw0.jsonl").write_text("{}\n", encoding="utf-8")

    result = prune(before="30d", vacuum=False)
    assert result["deleted_runs"] == 0
    assert result["deleted_sidecars"] == 1
    assert not leftover.exists()
