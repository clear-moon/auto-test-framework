"""压测结果判读：从 Locust CSV 中找拐点，并生成 Markdown 报告。

输入是 Locust 以 --csv 前缀导出的 `*_stats_history.csv`（含每个时间片的
聚合 TPS、P95、失败率），输出是控制台报告 + 可选的 Markdown 文件。

判读思路（贴近真实工作流）：
1. 启动爬坡和「还没发出请求」的首秒属于噪声，必须先剔除；
2. 按并发档位分组，每档取后半段的均值，得到「该并发下的稳定表现」；
3. 找到 TPS 不再上涨、P95 明显抬升、失败率抬头的第一个档位，即容量拐点。

用法：
    uv run python analyze.py ../../.artifacts/perf/result --out ../../.artifacts/perf/report.md
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Sample:
    """一个时间片的聚合指标快照。"""

    second: int
    users: int
    rps: float
    p95_ms: float
    fail_ratio: float


@dataclass
class Level:
    """一个并发档位的稳定期汇总。"""

    users: int
    start_second: int
    rps: float
    p95_ms: float
    fail_ratio: float
    sample_count: int


def load_samples(history_csv: Path) -> list[Sample]:
    """读取 Locust 历史 CSV，抽出聚合行并剔除无效时间片。

    Args:
        history_csv: `*_stats_history.csv` 路径。

    Returns:
        按时间排序、且已剔除 N/A 与零请求时间片的采样点列表。
    """
    samples: list[Sample] = []
    with history_csv.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            # Locust 历史 CSV 中，聚合行的 Name 固定为 Aggregated；
            # 分接口行的 Name 是接口名，这里只取总量
            if row.get("Name") != "Aggregated":
                continue

            p95_raw = (row.get("95%") or "").strip()
            # 刚启动尚未产生请求时 P95 为 N/A，这类时间片不能参与判读
            if not p95_raw or p95_raw.upper() == "N/A":
                continue

            total = float(row.get("Total Request Count") or 0)
            rps = float(row.get("Requests/s") or 0)
            # 累计请求数仍为 0 说明这一秒一个请求都没完成，属启动噪声
            if total <= 0 or rps <= 0:
                continue

            failures = float(row.get("Total Failure Count") or 0)
            samples.append(
                Sample(
                    second=int(float(row["Timestamp"])),
                    users=int(float(row.get("User Count") or 0)),
                    rps=rps,
                    p95_ms=float(p95_raw),
                    fail_ratio=(failures / total * 100) if total else 0.0,
                )
            )

    if not samples:
        raise SystemExit(f"未在 {history_csv} 中找到有效数据行，请确认压测确实产生了请求")

    # 时间戳归零，便于阅读相对时间
    base = samples[0].second
    for s in samples:
        s.second -= base
    return samples


def group_levels(samples: list[Sample], trim_ratio: float = 0.25) -> list[Level]:
    """按并发数分组，并丢弃每档开头 trim_ratio 比例的爬坡数据。

    同一并发档位内，开头几秒仍在爬坡或用户尚未进入稳定循环，
    取后半段均值更接近该档位的真实承载表现。

    Args:
        samples: 全部采样点。
        trim_ratio: 每档需要丢弃的起始比例。

    Returns:
        按出现顺序排列的档位汇总列表。
    """
    # 连续相同并发数视为同一档
    buckets: list[list[Sample]] = []
    for s in samples:
        if buckets and buckets[-1][-1].users == s.users:
            buckets[-1].append(s)
        else:
            buckets.append([s])

    levels: list[Level] = []
    for bucket in buckets:
        # 少于 4 个采样点的档位不稳定，直接跳过
        if len(bucket) < 4:
            continue
        keep_from = int(len(bucket) * trim_ratio)
        stable = bucket[keep_from:]
        if not stable:
            continue
        levels.append(
            Level(
                users=stable[0].users,
                start_second=stable[0].second,
                rps=sum(x.rps for x in stable) / len(stable),
                p95_ms=sum(x.p95_ms for x in stable) / len(stable),
                fail_ratio=sum(x.fail_ratio for x in stable) / len(stable),
                sample_count=len(stable),
            )
        )
    return levels


def find_knee(levels: list[Level]) -> tuple[Level | None, Level | None]:
    """定位容量拐点：并发继续加，TPS 几乎不涨但延迟显著恶化。

    真实系统的饱和很少表现为绝对回落，更常见的是「TPS 边际收益趋近于零、
    P95 成倍抬升」。因此逐档比较相邻两级，命中以下任一即认定进入饱和：

    1. TPS 增长率低于 15%，且 P95 相比上一档翻倍以上；
    2. TPS 相比历史峰值回落超过 10%，且 P95 超过基线 2 倍；
    3. 平均失败率超过 1%。

    Args:
        levels: 按并发递增排列的档位汇总。

    Returns:
        (拐点档位, 峰值档位)；未出现拐点时拐点为 None。
    """
    if not levels:
        return None, None

    peak = max(levels, key=lambda lv: lv.rps)
    baseline_p95 = min(lv.p95_ms for lv in levels)

    for idx, lv in enumerate(levels):
        # 条件 3：失败率抬头，最明确的饱和信号
        if lv.fail_ratio > 1:
            return lv, peak

        if idx == 0:
            continue

        prev = levels[idx - 1]
        growth = (lv.rps - prev.rps) / prev.rps if prev.rps else 0.0

        # 条件 1：并发加了不少，TPS 却几乎不涨，同时延迟翻倍
        if growth < 0.15 and lv.p95_ms > prev.p95_ms * 2:
            return lv, peak

        # 条件 2：TPS 已从峰值回落，且延迟远高于基线
        if lv.rps < peak.rps * 0.9 and lv.p95_ms > baseline_p95 * 2:
            return lv, peak

    return None, peak


def build_report(levels: list[Level], knee: Level | None, peak: Level | None, title: str) -> str:
    """生成 Markdown 报告：结论置顶，分档数据在后。

    Args:
        levels: 各并发档位汇总。
        knee: 拐点档位，可为 None。
        peak: 峰值档位，可为 None。
        title: 报告标题。

    Returns:
        Markdown 文本。
    """
    lines = [f"# {title}", "", "## 一、结论", ""]

    if not levels:
        lines += ["- 数据不足以判读，请确认压测时长是否过短。", ""]
        return "\n".join(lines)

    peak_rps = peak.rps if peak else 0.0
    worst_fail = max(lv.fail_ratio for lv in levels)

    if knee:
        idx = levels.index(knee)
        prev = levels[idx - 1] if idx > 0 else None
        lines.append(
            f"- 系统容量上限约 **{peak_rps:.0f} TPS**（{peak.users} 并发档达到）。"
        )
        if prev:
            lines.append(
                f"- 拐点出现在 **{knee.users} 并发**：并发从 {prev.users} 加到 {knee.users}"
                f"（+{(knee.users - prev.users) / prev.users * 100:.0f}%），"
                f"TPS 只从 {prev.rps:.0f} 涨到 {knee.rps:.0f}"
                f"（+{(knee.rps - prev.rps) / prev.rps * 100:.0f}%），"
                f"而 P95 从 {prev.p95_ms:.0f} ms 恶化到 {knee.p95_ms:.0f} ms。"
            )
        else:
            lines.append(
                f"- 拐点出现在 {knee.users} 并发：TPS {knee.rps:.0f}，P95 {knee.p95_ms:.0f} ms，"
                f"失败率 {knee.fail_ratio:.2f}%。"
            )
        safe_users = int(knee.users * 0.7)
        lines.append(
            f"- 结论：继续加并发只会把请求堆在队列里，**建议线上并发水位不超过 {safe_users}**"
            f"（拐点的 70%）。"
        )
    else:
        lines += [
            f"- 本次未观察到明显拐点，峰值 TPS {peak_rps:.0f}（{peak.users} 并发）。",
            "- 靶机尚未被压满，建议提高最高并发档位后复测。",
        ]
    lines += [f"- 全程最高失败率 {worst_fail:.2f}%。", ""]

    lines += [
        "## 二、压测场景",
        "",
        "| 项 | 内容 |",
        "| --- | --- |",
        "| 工具 | Locust |",
        "| 业务模型 | 检索 60% / 详情 30% / 导出 10% |",
        "| 思考时间 | 1~3 秒随机 |",
        "| 加压方式 | 阶梯加压，每档 60 秒 |",        "",
        "## 三、分档数据",
        "",
        "> 数值为每档剔除爬坡段后的稳定期均值。",
        "",
        "| 并发 | 起始(s) | TPS | P95(ms) | 失败率(%) |",
        "| ---: | ---: | ---: | ---: | ---: |",
    ]
    for lv in levels:
        mark = " ← 拐点" if lv is knee else ""
        lines.append(
            f"| {lv.users} | {lv.start_second} | {lv.rps:.0f} | {lv.p95_ms:.0f} | {lv.fail_ratio:.2f}{mark} |"
        )

    lines += [
        "",
        "## 四、瓶颈分析",
        "",
        "> 按实际观察填写，以下为需要回答的问题清单。",
        "",
        "1. TPS 卡住时，P95 是暴涨（排队 / 锁等待）还是平缓（下游限流）？",
        "2. 失败请求集中在哪一类：超时 / 5xx / 连接拒绝？",
        "3. 服务端 CPU、内存、IO 哪一项先到瓶颈？",
        "4. 是否存在慢查询、连接池耗尽、线程池打满？",
        "",
        "## 五、结论与建议",
        "",
        f"- 当前容量：约 {peak_rps:.0f} TPS。",
        "- 建议扩容方式与预期收益：待补充。",
        "- 复测计划：调整后按同一档位重跑，对比拐点是否右移。",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    """命令行入口：解析参数、判读、输出报告。"""
    parser = argparse.ArgumentParser(description="Locust 结果判读与报告生成")
    parser.add_argument("prefix", help="Locust --csv 的前缀，例如 ../../.artifacts/perf/result")
    parser.add_argument("--out", help="报告输出路径，缺省只打印到控制台")
    parser.add_argument("--title", default="性能压测报告", help="报告标题")
    args = parser.parse_args()

    history_csv = Path(f"{args.prefix}_stats_history.csv")
    if not history_csv.exists():
        raise SystemExit(f"找不到 {history_csv}，请确认 locust 使用了 --csv {args.prefix}")

    samples = load_samples(history_csv)
    levels = group_levels(samples)
    knee, peak = find_knee(levels)
    report = build_report(levels, knee, peak, args.title)

    print(report)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report, encoding="utf-8")
        print(f"\n报告已写入 {out_path}")


if __name__ == "__main__":
    main()
