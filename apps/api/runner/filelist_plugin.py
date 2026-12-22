"""仅供 runner 通过 -p 显式加载；把 AUTO_TEST_FILELIST 注入 pytest 收集路径。"""

from __future__ import annotations

from pathlib import Path

import pytest

from runner.filelist import inject_filelist_args, should_ignore_collect

_FILELIST_STASH = pytest.StashKey[set[Path]]()


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_load_initial_conftests(early_config, parser, args):
    """
    在 pytest 根据 args / testpaths 加载初始 conftest 之前，把清单路径插到 args 开头。

    必须用 wrapper + tryfirst：内置实现也是 tryfirst，普通钩子插不进它前面。
    未设置 AUTO_TEST_FILELIST 时不改 args，普通 pytest 不受影响。

    Args:
        early_config: pytest 早期配置
        parser: pytest 参数解析器（钩子约定参数，本插件不使用）
        args: pytest 命令行参数列表（原地插入清单路径）

    Returns:
        内层钩子的返回值
    """
    _ = parser
    files = inject_filelist_args(args)
    if files:
        early_config.stash[_FILELIST_STASH] = {path.resolve() for path in files}
    return (yield)


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool | None:
    """
    清单已启用时，忽略清单之外的路径，避免 pytest.ini testpaths 把全量目录收进来。

    Args:
        collection_path: 正在考虑的文件或目录
        config: pytest 配置（读取 load_initial 阶段存入的清单）

    Returns:
        True 忽略；False 收集；None 不干预
    """
    allowed = config.stash.get(_FILELIST_STASH, None)
    return should_ignore_collect(collection_path, allowed)
