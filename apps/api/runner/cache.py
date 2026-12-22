"""并行分片 pytest cache 隔离与 lastfailed 合并。"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from lib.path import BASE_DIR

# 与 pytest cacheprovider 一致：{cache_dir}/v/cache/lastfailed
_LASTFAILED_RELATIVE = Path("v") / "cache" / "lastfailed"


def default_cache_dir(*, root: Path | None = None) -> Path:
    """
    返回项目默认 pytest cache 目录（串行 pytest --lf 读取的那份）。

    Args:
        root: 项目根；默认 apps/api

    Returns:
        `.pytest_cache` 路径
    """
    return Path(root or BASE_DIR) / ".pytest_cache"


def shard_cache_dir(worker_id: str, parallel_results_dir: str | Path) -> Path:
    """
    返回某分片的独立 cache 目录（不放进 Allure gw* 结果目录，避免污染报告）。

    Args:
        worker_id: 分片标识，如 gw0
        parallel_results_dir: 并行 Allure 结果根目录

    Returns:
        该分片 cache 路径
    """
    return Path(parallel_results_dir) / "_pytest-cache" / worker_id


def lastfailed_path(cache_dir: str | Path) -> Path:
    """
    返回 cache 目录下 lastfailed 文件路径。

    Args:
        cache_dir: pytest cache 根目录

    Returns:
        lastfailed JSON 路径
    """
    return Path(cache_dir) / _LASTFAILED_RELATIVE


def read_lastfailed(cache_dir: str | Path) -> dict[str, bool]:
    """
    读取一份 cache 的 lastfailed；缺文件或损坏时视为空。

    Args:
        cache_dir: pytest cache 根目录

    Returns:
        {nodeid: True}；只保留值为真的条目
    """
    path = lastfailed_path(cache_dir)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(key): True for key, value in data.items() if value}


def write_lastfailed(cache_dir: str | Path, lastfailed: dict[str, bool]) -> None:
    """
    把 lastfailed 写成 pytest cacheprovider 可识别的 JSON。

    Args:
        cache_dir: 目标 pytest cache 根目录
        lastfailed: {nodeid: True}
    """
    path = lastfailed_path(cache_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {nodeid: True for nodeid in lastfailed}
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def merge_shard_lastfailed(
    shard_cache_dirs: Sequence[str | Path],
    dest_cache_dir: str | Path,
) -> dict[str, bool]:
    """
    将各分片 lastfailed 求并集，覆盖写入目标 cache（本轮失败集合，不含目标里旧残留）。

    Args:
        shard_cache_dirs: 各分片独立 cache 目录
        dest_cache_dir: 默认 `.pytest_cache`，供随后串行 pytest --lf 读取

    Returns:
        合并后的 lastfailed
    """
    merged: dict[str, bool] = {}
    for cache_dir in shard_cache_dirs:
        merged.update(read_lastfailed(cache_dir))
    write_lastfailed(dest_cache_dir, merged)
    return merged
