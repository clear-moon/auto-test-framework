"""runner 分片：LPT 装箱与 collect-only 双计数输出解析。"""

from __future__ import annotations

from pathlib import Path

from runner.sharding import (
    map_collect_counts,
    shard_files,
    shard_loads,
    tail_files,
)


def test_lpt_puts_heaviest_file_alone() -> None:
    """最重文件独占一片，轻文件堆到另一片。"""
    heavy, light_a, light_b, light_c = (
        Path("heavy.py"),
        Path("a.py"),
        Path("b.py"),
        Path("c.py"),
    )
    weights = {heavy: 10, light_a: 1, light_b: 1, light_c: 1}
    shards = shard_files([heavy, light_a, light_b, light_c], 2, weights=weights)
    loads = shard_loads(shards, weights)
    assert sorted(loads) == [3, 10]
    alone = next(shard for shard in shards if heavy in shard)
    assert alone == [heavy]


def test_equal_weights_spread_across_shards() -> None:
    """权重全为 1 时按路径稳定均分，不会全部堆进 gw0。"""
    files = [Path(f"t{i}.py") for i in range(8)]
    shards = shard_files(files, 4, weights={path: 1 for path in files})
    assert len(shards) == 4
    assert [len(shard) for shard in shards] == [2, 2, 2, 2]


def test_zero_weights_fallback_to_file_count() -> None:
    """权重全 0 时按每文件 1 均分，避免全部落入第一片。"""
    files = [Path(f"t{i}.py") for i in range(4)]
    shards = shard_files(files, 4, weights={path: 0 for path in files})
    assert len(shards) == 4
    assert all(len(shard) == 1 for shard in shards)


def test_shard_count_capped_by_file_count() -> None:
    """分片数不超过文件数。"""
    files = [Path("a.py"), Path("b.py")]
    shards = shard_files(files, 8, weights={Path("a.py"): 3, Path("b.py"): 1})
    assert len(shards) == 2


def test_zero_weight_files_dropped_when_others_selected() -> None:
    """有权重非零的文件时，零权重文件（未被 -m / -k 选中）不参与分片。"""
    hit_a, hit_b, miss_a, miss_b, miss_c = (
        Path("hit_a.py"),
        Path("hit_b.py"),
        Path("miss_a.py"),
        Path("miss_b.py"),
        Path("miss_c.py"),
    )
    weights = {hit_a: 2, hit_b: 1, miss_a: 0, miss_b: 0, miss_c: 0}
    shards = shard_files([hit_a, hit_b, miss_a, miss_b, miss_c], 8, weights=weights)
    assert [sorted(shard) for shard in shards] == [[hit_a], [hit_b]]


def test_map_collect_counts_matches_resolved_paths(tmp_path: Path) -> None:
    """插件 JSON 的绝对路径能映射回发现阶段的 Path（双计数）。"""
    foo = tmp_path / "test_foo.py"
    bar = tmp_path / "test_bar.py"
    foo.write_text("#", encoding="utf-8")
    bar.write_text("#", encoding="utf-8")
    raw = {
        str(foo.resolve()): {"parallel": 3, "serial": 1},
        str(bar.resolve()): {"parallel": 1, "serial": 0},
    }
    parallel, serial = map_collect_counts(raw, [foo, bar])
    assert parallel[foo] == 3
    assert serial[foo] == 1
    assert parallel[bar] == 1
    assert serial[bar] == 0


def test_map_collect_counts_missing_file_is_zero(tmp_path: Path) -> None:
    """JSON 未出现的文件两桶均计 0。"""
    foo = tmp_path / "test_foo.py"
    foo.write_text("#", encoding="utf-8")
    parallel, serial = map_collect_counts({}, [foo])
    assert parallel[foo] == 0
    assert serial[foo] == 0


def test_tail_files_picks_serial_only_in_order() -> None:
    """尾段清单只含 serial 计数 > 0 的文件，保持发现顺序。"""
    a, b, c = Path("a.py"), Path("b.py"), Path("c.py")
    serial = {a: 0, b: 2, c: 1}
    assert tail_files([a, b, c], serial) == [b, c]


def test_tail_files_empty_when_no_serial() -> None:
    """无 serial 用例时尾段清单为空（尾段自动跳过）。"""
    a, b = Path("a.py"), Path("b.py")
    assert tail_files([a, b], {a: 0, b: 0}) == []
