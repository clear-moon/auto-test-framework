"""测试文件发现与按用例数 LPT 装箱分片。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from lib.path import BASE_DIR
from runner.filelist import FILELIST_ENV, FILELIST_PLUGIN, write_filelist


@dataclass(frozen=True)
class CollectCounts:
    """一次 --collect-only 的分片权重结果（并行 / 串行双计数）。"""

    weights: dict[Path, int]
    serial: dict[Path, int]
    fallback: bool


def discover_test_files(root: str | Path) -> list[Path]:
    """
    递归发现根目录下全部 test_*.py 文件，按路径排序。

    Args:
        root: 测试根目录（相对或绝对路径）

    Returns:
        排序后的测试文件路径列表

    Raises:
        FileNotFoundError: 根目录不存在
        NotADirectoryError: 根路径不是目录
    """
    root_path = Path(root).resolve()
    if not root_path.exists():
        raise FileNotFoundError(f"测试路径不存在: {root_path}")
    if not root_path.is_dir():
        raise NotADirectoryError(f"测试路径不是目录: {root_path}")
    return sorted(root_path.rglob("test_*.py"))


def discover_test_files_from_paths(roots: Sequence[str | Path]) -> list[Path]:
    """
    从多个根目录发现 test_*.py，去重后按路径排序。

    Args:
        roots: 测试根目录列表（相对或绝对路径）

    Returns:
        去重并排序后的测试文件路径列表

    Raises:
        FileNotFoundError: 任一根目录不存在
        NotADirectoryError: 任一根路径不是目录
    """
    found: set[Path] = set()
    for root in roots:
        found.update(discover_test_files(root))
    return sorted(found)


def map_collect_counts(
    raw: dict[str, dict[str, int]], files: Sequence[Path]
) -> tuple[dict[Path, int], dict[Path, int]]:
    """
    把 collect_plugin 写出的 {绝对路径: {"parallel": n, "serial": m}} 映射回文件对象。

    Args:
        raw: 插件 JSON 反序列化结果（双计数格式）
        files: 本批测试文件

    Returns:
        (并行权重表, 串行计数表)；未出现的文件两桶均计 0
    """
    by_resolved = {path.resolve(): path for path in files}
    parallel = {path: 0 for path in files}
    serial = {path: 0 for path in files}
    for key, value in raw.items():
        try:
            resolved = Path(key).resolve()
        except OSError:
            continue
        original = by_resolved.get(resolved)
        if original is None or not isinstance(value, dict):
            continue
        parallel[original] = int(value.get("parallel", 0))
        serial[original] = int(value.get("serial", 0))
    return parallel, serial


def tail_files(files: Sequence[Path], serial: dict[Path, int]) -> list[Path]:
    """
    挑出含 serial 标记用例的文件，作为串行尾段清单（保持发现顺序）。

    Args:
        files: 已发现的测试文件
        serial: 每文件 serial 用例数

    Returns:
        serial 计数 > 0 的文件列表
    """
    return [path for path in files if int(serial.get(path, 0)) > 0]


def collect_test_counts(
    files: Sequence[Path],
    *,
    extra_args: Sequence[str] | None = None,
    cwd: Path | None = None,
) -> CollectCounts:
    """
    子进程 pytest --collect-only，按与正式跑测相同的 -m / -k / --env 统计每文件用例数。

    收集失败（插件未写出 JSON）时，回退为每文件并行权重 1、串行计数 0
    （仍均分文件，不中断跑测；此时无法识别 serial 用例，串行尾段跳过）。

    Args:
        files: 已发现的测试文件
        extra_args: 与分片执行相同的透传 pytest 参数
        cwd: 工作目录；默认项目根

    Returns:
        CollectCounts：weights（并行）交给 shard_files，serial 交给尾段清单；
        fallback 表示未用到真实收集结果
    """
    file_list = list(files)
    if not file_list:
        return CollectCounts(weights={}, serial={}, fallback=False)

    workdir = Path(cwd or BASE_DIR)
    extra = list(extra_args or [])
    fallback_weights = {path: 1 for path in file_list}
    fallback_serial = {path: 0 for path in file_list}

    with tempfile.TemporaryDirectory(prefix="runner-collect-") as tmp:
        tmp_root = Path(tmp)
        allure_dir = str(tmp_root / "allure")
        cache_dir = str(tmp_root / "pytest-cache")
        fixed = [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-p",
            FILELIST_PLUGIN,
            "-p",
            "runner.collect_plugin",
            "--tb=no",
            f"--alluredir={allure_dir}",
        ]
        # cache_dir 放在 extra 之后，避免收集阶段写到默认 .pytest_cache
        cache_args = ["-o", f"cache_dir={cache_dir}"]
        json_path = tmp_root / "counts.json"
        env = os.environ.copy()
        env["AUTO_TEST_WORKER_ID"] = "collect"
        env["AUTO_TEST_COLLECT_JSON"] = str(json_path)
        env[FILELIST_ENV] = str(write_filelist(file_list, tmp_root / "files.txt"))
        cmd = [*fixed, *extra, *cache_args]

        try:
            subprocess.run(
                cmd,
                cwd=workdir,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if not json_path.is_file():
                return CollectCounts(
                    weights=fallback_weights, serial=fallback_serial, fallback=True
                )
            raw = json.loads(json_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return CollectCounts(
                    weights=fallback_weights, serial=fallback_serial, fallback=True
                )
            parallel, serial = map_collect_counts(raw, file_list)
            return CollectCounts(weights=parallel, serial=serial, fallback=False)
        except (OSError, json.JSONDecodeError):
            return CollectCounts(
                weights=fallback_weights, serial=fallback_serial, fallback=True
            )


def shard_files(
    files: list[Path],
    n: int,
    *,
    weights: dict[Path, int] | None = None,
) -> list[list[Path]]:
    """
    按权重将文件 LPT 装箱成 n 片（最长优先，放入当前载荷最小的片）；空片丢弃。

    权重可信（提供 weights 且合计 > 0）时，**丢弃零权重文件**：它们未被 `-m` / `-k`
    选中，一条用例都不会跑，却会按「载荷最小优先」整堆进同一片，把该片变成空跑。
    无权重、或权重全为 0 时，每文件按 1 处理（退化为均分文件数），以便暴露
    「一条用例都没选中」而不是静默不跑。
    片内文件按路径排序，便于清单与日志稳定。

    Args:
        files: 测试文件列表
        n: 目标分片数（正整数）
        weights: 每文件权重（通常为收集到的用例数）；缺省则每文件 1

    Returns:
        非空分片列表；进程数 = min(n, 参与分片的文件数)

    Raises:
        ValueError: n < 1
    """
    if n < 1:
        raise ValueError(f"分片数 n 须 >= 1，实际为 {n}")
    if not files:
        return []

    loads_by_file: dict[Path, int] = {}
    for path in files:
        raw = 1 if weights is None else int(weights.get(path, 0))
        loads_by_file[path] = max(0, raw)
    if sum(loads_by_file.values()) == 0:
        loads_by_file = {path: 1 for path in files}
    elif weights is not None:
        files = [path for path in files if loads_by_file[path] > 0]
        loads_by_file = {path: loads_by_file[path] for path in files}
        if not files:
            return []

    process_count = min(n, len(files))
    ordered = sorted(files, key=lambda path: (-loads_by_file[path], str(path)))
    shards: list[list[Path]] = [[] for _ in range(process_count)]
    loads = [0] * process_count
    for path in ordered:
        index = min(range(process_count), key=lambda i: (loads[i], i))
        shards[index].append(path)
        loads[index] += loads_by_file[path]

    for shard in shards:
        shard.sort()
    return [shard for shard in shards if shard]


def shard_loads(shards: Sequence[Sequence[Path]], weights: dict[Path, int]) -> list[int]:
    """
    计算各分片的权重合计（用于 runner 日志）。

    Args:
        shards: 分片文件列表
        weights: 每文件权重

    Returns:
        与 shards 等长的载荷列表
    """
    return [sum(max(0, int(weights.get(path, 0))) for path in shard) for shard in shards]
