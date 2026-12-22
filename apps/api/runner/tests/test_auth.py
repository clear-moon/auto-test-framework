"""runner 预登录：凭据分组去重与共享环境变量名。"""

from __future__ import annotations

from runner.auth import (
    group_by_credentials,
    shared_no_permission_env_name,
    shared_user_info_env_name,
)


def test_group_by_credentials_dedups_same_account() -> None:
    """同账号同密码的 biz 归一组（只登一次），不同账号各自成组。"""
    creds = {
        "demo": ("a", "p"),
        "demo_b": ("a", "p"),
        "demo_auth": ("b", "q"),
    }
    groups = group_by_credentials(
        ["demo", "demo_b", "demo_auth"], lambda biz: creds[biz]
    )
    assert groups == {("a", "p"): ["demo", "demo_b"], ("b", "q"): ["demo_auth"]}


def test_group_by_credentials_skips_unconfigured() -> None:
    """未配置凭据（None）的 biz 不参与分组。"""
    creds = {"demo": ("a", "p"), "demo_auth": None}
    groups = group_by_credentials(["demo", "demo_auth"], lambda biz: creds[biz])
    assert groups == {("a", "p"): ["demo"]}


def test_group_by_credentials_preserves_order() -> None:
    """组顺序按首次出现稳定，保证预登录顺序可复现。"""
    creds = {"b": ("x", "y"), "a": ("x", "y"), "c": ("z", "w")}
    groups = group_by_credentials(["b", "a", "c"], lambda biz: creds[biz])
    assert list(groups.items()) == [
        (("x", "y"), ["b", "a"]),
        (("z", "w"), ["c"]),
    ]


def test_shared_env_names() -> None:
    """主身份与第二身份的共享环境变量名约定。"""
    assert shared_user_info_env_name("demo") == "AUTO_TEST_SHARED_USER_INFO_DEMO"
    assert (
        shared_no_permission_env_name("demo_b")
        == "AUTO_TEST_SHARED_NO_PERMISSION_USER_INFO_DEMO_B"
    )