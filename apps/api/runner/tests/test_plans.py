"""plans 计划加载与校验、--plan 参数解析与计划/CLI 合并。"""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from runner.__main__ import merge_plan_defaults, parse_runner_argv
from runner.plans import Plan, PlanError, list_plans, load_plan

# 仓库内稳定存在的目录，供临时计划引用
_EXISTING_DIR = "tests/biz"

_VALID_CONTENT = f"""
description: demo
env: test
n: 2
paths:
  - {_EXISTING_DIR}
extra:
  - -k
  - demo
"""


def _write_plan(directory: Path, name: str, content: str) -> None:
    """在临时计划目录写一份 yaml。"""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{name}.yaml").write_text(content, encoding="utf-8")


def test_load_plan_ok(tmp_path: Path) -> None:
    """全字段计划加载后各值原样返回，paths 保持相对路径字符串。"""
    _write_plan(tmp_path, "demo", _VALID_CONTENT)
    plan = load_plan("demo", plans_dir=tmp_path)
    assert plan.name == "demo"
    assert plan.description == "demo"
    assert plan.env == "test"
    assert plan.n == 2
    assert plan.paths == (_EXISTING_DIR,)
    assert plan.extra == ("-k", "demo")


def test_load_plan_minimal_fields(tmp_path: Path) -> None:
    """只写必填 paths 时，可选字段均为缺省（None / 空元组）。"""
    _write_plan(
        tmp_path, "mini", f"paths:\n  - {_EXISTING_DIR}\n"
    )
    plan = load_plan("mini", plans_dir=tmp_path)
    assert plan.description is None
    assert plan.env is None
    assert plan.n is None
    assert plan.paths == (_EXISTING_DIR,)
    assert plan.extra == ()


def test_load_plan_missing_file(tmp_path: Path) -> None:
    """计划不存在时报错，并列出目录下可用计划。"""
    _write_plan(tmp_path, "demo", _VALID_CONTENT)
    with pytest.raises(PlanError, match="demo2"):
        load_plan("demo2", plans_dir=tmp_path)


def test_load_plan_unknown_field(tmp_path: Path) -> None:
    """未知字段直接报错，避免拼写错误被静默忽略。"""
    _write_plan(
        tmp_path,
        "bad",
        f"foo: 1\npaths:\n  - {_EXISTING_DIR}\n",
    )
    with pytest.raises(PlanError, match="未知字段"):
        load_plan("bad", plans_dir=tmp_path)


def test_load_plan_missing_paths(tmp_path: Path) -> None:
    """缺少必填 paths 报错。"""
    _write_plan(tmp_path, "nopaths", "env: test\n")
    with pytest.raises(PlanError, match="必填字段"):
        load_plan("nopaths", plans_dir=tmp_path)


def test_load_plan_paths_not_exist(tmp_path: Path) -> None:
    """paths 指向不存在的目录时报错并列出缺失项。"""
    _write_plan(
        tmp_path, "gone", "paths:\n  - tests/biz/no_such_dir\n"
    )
    with pytest.raises(PlanError, match="no_such_dir"):
        load_plan("gone", plans_dir=tmp_path)


def test_load_plan_bad_n(tmp_path: Path) -> None:
    """n 为 0 或非整数时报错。"""
    _write_plan(tmp_path, "zero", f"n: 0\npaths:\n  - {_EXISTING_DIR}\n")
    with pytest.raises(PlanError, match="n 必须"):
        load_plan("zero", plans_dir=tmp_path)
    _write_plan(tmp_path, "strn", f'n: "4"\npaths:\n  - {_EXISTING_DIR}\n')
    with pytest.raises(PlanError, match="n 必须"):
        load_plan("strn", plans_dir=tmp_path)


def test_load_plan_bad_name(tmp_path: Path) -> None:
    """计划名含路径分隔符或扩展名时报错。"""
    with pytest.raises(PlanError, match="计划名不合法"):
        load_plan("a/b", plans_dir=tmp_path)
    with pytest.raises(PlanError, match="计划名不合法"):
        load_plan("demo.yaml", plans_dir=tmp_path)


def test_list_plans_skips_broken(tmp_path: Path) -> None:
    """列举时跳过解析失败的文件，只返回合法计划。"""
    _write_plan(tmp_path, "good", _VALID_CONTENT)
    _write_plan(tmp_path, "broken", "paths: not-a-list\n")
    names = [item.name for item in list_plans(plans_dir=tmp_path)]
    assert names == ["good"]


def test_default_plans_dir_branch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """不注入 plans_dir 时走 PLANS_DIR 默认分支（回归：默认值是 str 须转 Path）。"""
    monkeypatch.setattr("runner.plans.PLANS_DIR", str(tmp_path))
    _write_plan(tmp_path, "demo", _VALID_CONTENT)
    plan = load_plan("demo")
    assert plan.name == "demo"
    assert [item.name for item in list_plans()] == ["demo"]


def test_plan_arg_parsed_as_runner_flag() -> None:
    """--plan 由 runner 声明，不落入 pytest 透传。"""
    args, extra, _dropped = parse_runner_argv(["--plan", "demo-smoke", "-k", "a"])
    assert args.plan == "demo-smoke"
    assert extra == ["-k", "a"]


def test_plan_without_value_gives_empty_sentinel() -> None:
    """--plan 不带值时得到空串哨兵（main 据此列出计划后退出）。"""
    args, _extra, _dropped = parse_runner_argv(["--plan"])
    assert args.plan == ""


def _ns(path=None, n=None, env=None) -> argparse.Namespace:
    """构造 merge_plan_defaults 用的 runner 参数命名空间。"""
    return argparse.Namespace(path=path, n=n, env=env)


def test_merge_plan_fills_defaults() -> None:
    """无 CLI 参数时计划字段生效，n 落到计划值。"""
    plan = Plan(
        name="p",
        description=None,
        env="test",
        n=2,
        paths=("tests/biz/demo",),
        extra=(),
    )
    paths, n, env = merge_plan_defaults(_ns(), plan)
    assert paths == ["tests/biz/demo"]
    assert n == 2
    assert env == "test"


def test_merge_cli_overrides_plan() -> None:
    """显式 CLI 的 -n / --env 优先于计划字段。"""
    plan = Plan(
        name="p",
        description=None,
        env="test",
        n=2,
        paths=("tests/biz/demo",),
        extra=(),
    )
    _paths, n, env = merge_plan_defaults(_ns(n=8, env="beta"), plan)
    assert n == 8
    assert env == "beta"


def test_merge_without_plan_keeps_legacy_default() -> None:
    """无计划时维持原行为：--path 展平、n 默认 4、env 默认 None。"""
    paths, n, env = merge_plan_defaults(
        _ns(path=[["tests/biz/demo", "tests/biz/demo_b"]]), None
    )
    assert paths == ["tests/biz/demo", "tests/biz/demo_b"]
    assert n == 4
    assert env is None


def test_merge_plan_partial_fields() -> None:
    """计划缺 n / env 时回退内置默认（n=4、env=None）。"""
    plan = Plan(
        name="p", description=None, env=None, n=None, paths=("tests/biz",), extra=()
    )
    _paths, n, env = merge_plan_defaults(_ns(), plan)
    assert n == 4
    assert env is None
