"""CLI 测试。"""

from __future__ import annotations

import json

from lib.run_warehouse.store import create_run, finalize_run, upsert_case


def test_cli_show_missing_exit_2() -> None:
    """show 不存在 id 退出码 2。"""
    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["show", "nonexistent"])
    assert result.exit_code == 2


def test_cli_case_multi_match_exit_2(warehouse_db) -> None:
    """case 多匹配退出码 2。"""
    run = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    upsert_case(run["id"], "tests/biz/demo/a.py::test_one", "passed")
    upsert_case(run["id"], "tests/biz/demo/b.py::test_one", "passed")
    finalize_run(run["id"], 0)

    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["case", "test_one"])
    assert result.exit_code == 2


def test_cli_runs_json(warehouse_db) -> None:
    """runs --json 可解析。"""
    create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["--json", "runs", "--limit", "1"])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert isinstance(data, list)


def test_cli_flaky_json(warehouse_db) -> None:
    """--json flaky 给出既通过又失败的用例。"""
    node = "tests/a.py::test_flaky"
    r1 = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    upsert_case(r1["id"], node, "passed")
    finalize_run(r1["id"], 0)
    r2 = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    upsert_case(r2["id"], node, "failed")
    finalize_run(r2["id"], 1)

    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["--json", "flaky", "--since", "7d"])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["count"] == 1
    assert data["items"][0]["nodeid"] == node
    assert data["items"][0]["flips"] == 1


def test_cli_failures_json_latest(warehouse_db) -> None:
    """--json failures --latest 给出拆开的计数与逐条原因。"""
    run = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(run["id"], "tests/a.py::test_ok", "passed")
    upsert_case(run["id"], "tests/a.py::test_fail", "failed", message="AssertionError: 差 3 个")
    upsert_case(run["id"], "tests/a.py::test_skip", "skipped", message="Skipped: 环境门禁")
    finalize_run(run["id"], 1)

    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["--json", "failures", "--latest"])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["run_id"] == run["id"]
    assert data["summary"]["passed"] == 1
    assert data["summary"]["failed"] == 1
    assert data["summary"]["skipped"] == 1
    assert data["summary"]["error"] == 0
    assert [item["nodeid"] for item in data["items"]] == [
        "tests/a.py::test_fail",
        "tests/a.py::test_skip",
    ]
    assert data["items"][0]["message"] == "AssertionError: 差 3 个"


def test_cli_failures_text_groups(warehouse_db) -> None:
    """无 --json 时按类分列，原因取首行。"""
    run = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(
        run["id"],
        "tests/a.py::test_fail",
        "failed",
        message="AssertionError: 第一行\n第二行",
    )
    finalize_run(run["id"], 1)

    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["failures", run["id"]])
    assert result.exit_code == 0
    assert "失败:" in result.stdout
    assert "tests/a.py::test_fail — AssertionError: 第一行" in result.stdout
    assert "第二行" not in result.stdout


def test_cli_failures_missing_exit_2(warehouse_db) -> None:
    """未知跑次退出码 2。"""
    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["failures", "missing-id"])
    assert result.exit_code == 2
    assert "跑次不存在" in (result.stderr or result.stdout)


def test_cli_failures_empty_store_exit_2(warehouse_db) -> None:
    """仓里无跑次退出码 2。"""
    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["--json", "failures", "--latest"])
    assert result.exit_code == 2
    assert "无跑次记录" in (result.stderr or result.stdout)


def test_cli_rerun_print_union(warehouse_db) -> None:
    """--print 输出两次失败并集，不调 pytest。"""
    r1 = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(r1["id"], "tests/a.py::test_fail", "failed")
    upsert_case(r1["id"], "tests/a.py::test_ok", "passed")
    finalize_run(r1["id"], 1)
    r2 = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(r2["id"], "tests/b.py::test_err", "error")
    finalize_run(r2["id"], 1)

    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["rerun", r1["id"], r2["id"], "--print"])
    assert result.exit_code == 0
    assert "tests/a.py::test_fail" in result.stdout
    assert "tests/b.py::test_err" in result.stdout
    assert "2 条失败用例" in result.stdout


def test_cli_rerun_print_json(warehouse_db) -> None:
    """--json --print 输出 nodeid 列表。"""
    run = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(run["id"], "tests/a.py::test_fail", "failed")
    finalize_run(run["id"], 1)

    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["--json", "rerun", run["id"], "--print"])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["count"] == 1
    assert data["nodeids"] == ["tests/a.py::test_fail"]
    assert data["env"] == "test"


def test_cli_rerun_missing_exit_2(warehouse_db) -> None:
    """未知跑次退出码 2。"""
    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["rerun", "missing-id", "--print"])
    assert result.exit_code == 2
    assert "跑次不存在" in (result.stderr or result.stdout)


def test_cli_rerun_no_failures_exit_2(warehouse_db) -> None:
    """无 failed/error 退出码 2。"""
    run = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(run["id"], "tests/a.py::test_ok", "passed")
    finalize_run(run["id"], 0)

    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["rerun", run["id"], "--print"])
    assert result.exit_code == 2
    assert "没有 failed/error" in (result.stderr or result.stdout)


def test_cli_rerun_invokes_pytest(warehouse_db, monkeypatch) -> None:
    """默认路径调用 pytest 并传入 env 与透传参数。"""
    run = create_run(biz="demo", env="beta", paths=["p"], trigger="pytest")
    upsert_case(run["id"], "tests/a.py::test_fail", "failed")
    finalize_run(run["id"], 1)
    called: dict[str, object] = {}

    def fake(nodeids, extra_args=(), env=None):
        called["nodeids"] = list(nodeids)
        called["extra"] = list(extra_args)
        called["env"] = env
        return 0

    monkeypatch.setattr("lib.run_warehouse.cli.run_pytest_lastfailed", fake)
    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["rerun", run["id"], "-q"])
    assert result.exit_code == 0
    assert called["env"] == "beta"
    assert called["nodeids"] == ["tests/a.py::test_fail"]
    assert "-q" in called["extra"]


def test_cli_prune_dry_run_json(warehouse_db) -> None:
    """prune --dry-run --json 给出将删除计数且不删库。"""
    from datetime import datetime, timedelta, timezone

    from lib.run_warehouse.store import get_conn, get_run

    run = create_run(biz="demo", env="test", paths=["p"], trigger="pytest")
    upsert_case(run["id"], "tests/a.py::test_old", "failed")
    finalize_run(run["id"], 1)
    ts = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
    with get_conn() as conn:
        conn.execute("UPDATE runs SET created_at = ? WHERE id = ?", (ts, run["id"]))
        conn.commit()

    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["--json", "prune", "--dry-run", "--before", "30d"])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["dry_run"] is True
    assert data["before"] == "30d"
    assert data["deleted_runs"] == 1
    assert data["deleted_cases"] == 1
    assert data["vacuum"] is False
    assert get_run(run["id"]) is not None


def test_cli_prune_invalid_before_exit_2(warehouse_db) -> None:
    """非法 --before 退出码 2。"""
    from typer.testing import CliRunner
    from lib.run_warehouse.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["prune", "--before", "30days"])
    assert result.exit_code == 2
