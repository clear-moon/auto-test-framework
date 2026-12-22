"""sidecar 合并测试。"""

from __future__ import annotations

import json
from dataclasses import dataclass

from lib.run_warehouse.sidecar import merge_into_run, sidecar_dir, sidecar_path
from lib.run_warehouse.store import create_run, get_run


@dataclass
class FakeShard:
    """模拟 ShardResult。"""

    worker_id: str
    exit_code: int = 0


def test_merge_two_jsonl(warehouse_db) -> None:
    """两个分片 JSONL 合并为一条跑次。"""
    run = create_run(
        biz="demo",
        env="beta",
        paths=["tests/biz/demo"],
        trigger="runner",
        shard_count=2,
    )
    run_id = run["id"]
    for worker, nodeid in [("gw0", "a::test_1"), ("gw1", "b::test_2")]:
        path = sidecar_path(run_id, worker)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fp:
            fp.write(
                json.dumps(
                    {
                        "nodeid": nodeid,
                        "outcome": "passed",
                        "duration": 0.1,
                        "message": None,
                        "worker_id": worker,
                    }
                )
                + "\n"
            )
    merge_into_run(
        run_id,
        [FakeShard("gw0"), FakeShard("gw1")],
        runner_exit_code=0,
    )
    updated = get_run(run_id)
    assert updated is not None
    assert updated["status"] == "passed"
    assert updated["summary"]["tests"] == 2
    assert not sidecar_dir(run_id).exists()


def test_merge_bad_jsonl_line(warehouse_db) -> None:
    """损坏 JSONL 行跳过并记入 error_message。"""
    run = create_run(
        biz="demo",
        env="beta",
        paths=["tests/biz/demo"],
        trigger="runner",
        shard_count=1,
    )
    run_id = run["id"]
    path = sidecar_path(run_id, "gw0")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        fp.write("{bad json\n")
        fp.write(
            json.dumps(
                {
                    "nodeid": "x::test_ok",
                    "outcome": "passed",
                    "duration": 0,
                    "worker_id": "gw0",
                }
            )
            + "\n"
        )
    merge_into_run(run_id, [FakeShard("gw0", exit_code=1)], runner_exit_code=1)
    updated = get_run(run_id)
    assert updated is not None
    assert "跳过" in (updated.get("error_message") or "")
    assert updated["summary"]["tests"] == 1
    assert not sidecar_dir(run_id).exists()
