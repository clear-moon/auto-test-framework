"""预检命令行：不启动 pytest 也能探测当前环境是否就绪。

用法：

    python -m lib.preflight --env test --biz demo
    python -m lib.preflight --env test --biz demo --biz demo_a
    python -m lib.preflight --env test --all

退出码与 pytest 门禁一致：0 通过，2 失败。
"""

from __future__ import annotations

import argparse
import os
import sys

from lib.config.config_settings import cm
from lib.preflight.runner import run_preflight


def _discover_all_biz() -> list[str]:
    """枚举 tests/biz 下声明了 preflight.py 的业务线。

    Returns:
        业务线标识列表（按目录名排序）
    """
    from lib.path import BIZ_DIR

    if not os.path.isdir(BIZ_DIR):
        return []
    result: list[str] = []
    for name in sorted(os.listdir(BIZ_DIR)):
        if not os.path.isdir(os.path.join(BIZ_DIR, name)):
            continue
        if os.path.isfile(os.path.join(BIZ_DIR, name, "preflight.py")):
            result.append(name.lower())
    return result


def _build_parser() -> argparse.ArgumentParser:
    """构造预检命令的参数解析器。

    Returns:
        ArgumentParser
    """
    parser = argparse.ArgumentParser(
        prog="python -m lib.preflight",
        description="环境预检：检查指定业务线在当前环境下的配置、HTTP、ES、MySQL 是否就绪",
    )
    parser.add_argument("--env", required=True, help="运行环境名，如 test / beta / prod")
    parser.add_argument(
        "--biz",
        action="append",
        default=[],
        help="业务线标识，可重复传入；与 --all 二选一",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        default=False,
        help="预检所有提供了 preflight.py 声明的业务线",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """命令行入口。

    Args:
        argv: 参数列表，默认取 sys.argv[1:]

    Returns:
        进程退出码：0 通过，2 失败，1 参数错误
    """
    args = _build_parser().parse_args(argv)

    if args.all and args.biz:
        print("[预检] --all 与 --biz 不能同时使用", file=sys.stderr)
        return 1

    if args.all:
        biz_keys = _discover_all_biz()
        if not biz_keys:
            print("[预检] 未发现任何 preflight.py 声明", file=sys.stderr)
            return 1
    elif args.biz:
        biz_keys = [item.strip().lower() for item in args.biz if item.strip()]
    else:
        print("[预检] 请用 --biz 指定业务线，或 --all 全量", file=sys.stderr)
        return 1

    cm.initialize(env=args.env)

    unknown: list[str] = []
    for biz_key in biz_keys:
        try:
            getattr(cm, biz_key)
        except AttributeError:
            unknown.append(biz_key)
    if unknown:
        print(f"[预检] 未加载的业务线配置: {', '.join(unknown)}", file=sys.stderr)
        return 1

    report = run_preflight(biz_keys, args.env)
    return 0 if report.ok else 2


if __name__ == "__main__":
    sys.exit(main())
