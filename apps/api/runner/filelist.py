"""分片测试文件清单：写 sidecar，由 pytest 插件注入收集路径。"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from pathlib import Path

# 只传清单文件路径（短），不把路径内容塞进环境变量（Windows 环境块同样约 32K）
FILELIST_ENV = "AUTO_TEST_FILELIST"

# 供 pytest -p 加载
FILELIST_PLUGIN = "runner.filelist_plugin"


def shard_filelist_path(worker_id: str, parallel_results_dir: str | Path) -> Path:
    """
    返回某分片的测试文件清单路径。

    Args:
        worker_id: 分片标识，如 gw0
        parallel_results_dir: 并行 Allure 结果根目录

    Returns:
        该分片 sidecar 清单路径
    """
    return Path(parallel_results_dir) / "_filelists" / f"{worker_id}.txt"


def write_filelist(files: Sequence[Path], dest: str | Path) -> Path:
    """
    把测试文件绝对路径写成一行一条的清单。

    Args:
        files: 测试文件
        dest: 清单输出路径

    Returns:
        写入后的清单路径
    """
    dest_path = Path(dest)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [str(Path(path).resolve()) for path in files]
    text = "\n".join(lines)
    if lines:
        text += "\n"
    dest_path.write_text(text, encoding="utf-8")
    return dest_path


def read_filelist(source: str | Path) -> list[Path]:
    """
    读取清单中的测试文件路径（跳过空行）。

    Args:
        source: 清单路径

    Returns:
        路径列表（保持文件中的顺序）
    """
    text = Path(source).read_text(encoding="utf-8")
    return [Path(line.strip()) for line in text.splitlines() if line.strip()]


def should_ignore_collect(
    collection_path: Path,
    allowed: set[Path] | None,
) -> bool | None:
    """
    清单模式下是否忽略该收集路径。

    Args:
        collection_path: pytest 正在考虑的文件或目录
        allowed: 清单中的绝对路径集合；None 表示未启用清单

    Returns:
        True 忽略；False 明确收集；None 不干预
    """
    if not allowed:
        return None
    resolved = Path(collection_path).resolve()
    if resolved in allowed:
        return False
    prefix = str(resolved)
    sep = os.sep
    if any(
        str(item) == prefix or str(item).startswith(prefix + sep) for item in allowed
    ):
        return False
    return True


def inject_filelist_args(
    args: list[str],
    *,
    env: Mapping[str, str] | None = None,
) -> list[Path] | None:
    """
    若环境变量指向清单，则把其中的路径插到 pytest args 开头。

    清单已设置但文件缺失或为空时直接失败，避免回落到 pytest.ini 的 testpaths
    而误跑全量。未设置环境变量时不改 args。

    Args:
        args: pytest 命令行参数列表（会被原地修改）
        env: 环境变量；默认 os.environ

    Returns:
        注入的路径列表；未启用清单时为 None

    Raises:
        FileNotFoundError: 清单路径不存在
        ValueError: 清单为空
    """
    mapping = os.environ if env is None else env
    raw = (mapping.get(FILELIST_ENV) or "").strip()
    if not raw:
        return None
    path = Path(raw)
    if not path.is_file():
        raise FileNotFoundError(f"测试文件清单不存在: {path}")
    files = read_filelist(path)
    if not files:
        raise ValueError(f"测试文件清单为空: {path}")
    args[:0] = [str(item) for item in files]
    return files
