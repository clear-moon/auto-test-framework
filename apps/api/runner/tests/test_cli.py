"""runner CLI：parse_known_args 透传 pytest 参数。"""

from __future__ import annotations

from runner.__main__ import parse_runner_argv, strip_alluredir_args


def test_pytest_flags_pass_through_without_dashdash() -> None:
    """-k / -m 不必写在 -- 之后，直接进入透传。"""
    args, extra, dropped = parse_runner_argv(
        ["--path", "tests/biz/demo", "-n", "4", "-k", "剂型", "-m", "smoke"]
    )
    assert args.n == 4
    assert extra == ["-k", "剂型", "-m", "smoke"]
    assert dropped is False


def test_optional_dashdash_still_works() -> None:
    """仍可用 -- 分隔 runner 与 pytest 参数。"""
    _args, extra, _dropped = parse_runner_argv(
        ["--path", "tests/biz", "--", "-m", "demo_export"]
    )
    assert extra == ["-m", "demo_export"]


def test_env_consumed_by_runner_not_left_in_extra() -> None:
    """--env 由 runner 声明，不会留在透传列表里（main 会再统一注入）。"""
    args, extra, _dropped = parse_runner_argv(["--env", "test", "-k", "foo"])
    assert args.env == "test"
    assert extra == ["-k", "foo"]


def test_use_yaml_token_consumed_by_runner() -> None:
    """--use-yaml-token 由 runner 声明。"""
    args, extra, _dropped = parse_runner_argv(
        ["--use-yaml-token", "--tb=short"]
    )
    assert args.use_yaml_token is True
    assert extra == ["--tb=short"]


def test_strip_alluredir_space_and_equals() -> None:
    """--alluredir 两种写法都从透传中剔除。"""
    extra, dropped = strip_alluredir_args(
        ["-k", "a", "--alluredir", "x", "--tb=short", "--alluredir=y"]
    )
    assert extra == ["-k", "a", "--tb=short"]
    assert dropped is True


def test_parse_strips_alluredir_and_flags() -> None:
    """parse_runner_argv 会剥离 --alluredir 并打标。"""
    _args, extra, dropped = parse_runner_argv(
        ["-n", "2", "--alluredir=oops", "-vv"]
    )
    assert extra == ["-vv"]
    assert dropped is True


def test_no_tail_consumed_by_runner() -> None:
    """--no-tail 由 runner 声明，不会留在透传列表里。"""
    args, extra, _dropped = parse_runner_argv(["--no-tail", "-n", "2"])
    assert args.no_tail is True
    assert args.n == 2
    assert extra == []
