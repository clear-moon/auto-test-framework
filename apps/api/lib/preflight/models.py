"""环境预检数据模型：项目依赖声明、单条检查结果与整体报告。

本模块只定义结构，不读配置、不发请求，供 scope / checks / report 共用。
"""

from __future__ import annotations

from dataclasses import dataclass, field

# 检查层短名（终端与快照里展示用）
LAYER_CONFIG = "配置"
LAYER_HTTP = "HTTP"
LAYER_ES = "ES"
LAYER_MYSQL = "MySQL"

# 层排序：配置先于连通性，保证「缺配置」不会被「连不上」掩盖
LAYER_ORDER = {LAYER_CONFIG: 0, LAYER_HTTP: 1, LAYER_ES: 2, LAYER_MYSQL: 3}

STATUS_PASS = "pass"
STATUS_FAIL = "fail"
STATUS_WARN = "warn"
STATUS_SKIP = "skip"

# 失败类别：终端处置提示与后续分类都按这几个码走
CODE_CONFIG_MISSING = "CONFIG_MISSING"
CODE_HTTP_UNREACHABLE = "HTTP_UNREACHABLE"
CODE_ES_UNREACHABLE = "ES_UNREACHABLE"
CODE_MYSQL_UNREACHABLE = "MYSQL_UNREACHABLE"
CODE_SPEC_INVALID = "SPEC_INVALID"
CODE_NO_SPEC = "NO_SPEC"

# 失败类别 -> 处置提示（打印在预检报告末尾，不写进 bugs.md）
CODE_HINTS: dict[str, str] = {
    CODE_CONFIG_MISSING: "检查 tests/biz/<biz>/conf/env_settings.yaml 当前环境节与 config/databases/*.yaml 的环境映射",
    CODE_HTTP_UNREACHABLE: "检查网络 / VPN / 前置服务是否启动；不要当成产品缺陷",
    CODE_ES_UNREACHABLE: "检查 ES 集群与端口连通性；不要当成产品缺陷",
    CODE_MYSQL_UNREACHABLE: "检查 MySQL 主机与端口连通性；不要当成产品缺陷",
    CODE_SPEC_INVALID: "修正 tests/biz/<biz>/preflight.py 的声明结构",
    CODE_NO_SPEC: "该业务线缺少 preflight.py 声明，预检未覆盖；补声明后再依赖本门禁",
}

# 失败类别 -> 中文短名（汇总行用）
CODE_LABELS: dict[str, str] = {
    CODE_CONFIG_MISSING: "配置缺失",
    CODE_HTTP_UNREACHABLE: "HTTP 不可达",
    CODE_ES_UNREACHABLE: "ES 不可达",
    CODE_MYSQL_UNREACHABLE: "MySQL 不可达",
    CODE_SPEC_INVALID: "声明非法",
    CODE_NO_SPEC: "缺少声明",
}


@dataclass(frozen=True)
class BizSpec:
    """单个业务线的预检依赖声明。

    Attributes:
        biz_key: 业务线标识，如 demo
        http_keys: 需要做连通性探测的 env_settings 键名（值须为 base URL）
        es_logicals: 逻辑 ES 连接名，如 demo_es
        mysql_logicals: 逻辑库名，如 demo_db
    """

    biz_key: str
    http_keys: tuple[str, ...] = ()
    es_logicals: tuple[str, ...] = ()
    mysql_logicals: tuple[str, ...] = ()

    def is_empty(self) -> bool:
        """声明是否没有任何依赖（预检不会产生检查项）。"""
        return not (self.http_keys or self.es_logicals or self.mysql_logicals)


@dataclass
class CheckResult:
    """一条预检结果。

    Attributes:
        biz_key: 归属业务线
        layer: 检查层，见 LAYER_* 常量
        target: 被检查对象（URL / 逻辑名 / 连接名）
        status: pass / fail / warn / skip
        code: 失败类别码，成功时为空串
        detail: 一句话结论或异常首行
        elapsed_ms: 耗时毫秒
    """

    biz_key: str
    layer: str
    target: str
    status: str
    code: str = ""
    detail: str = ""
    elapsed_ms: int = 0

    @property
    def is_failure(self) -> bool:
        """是否为阻断性失败。"""
        return self.status == STATUS_FAIL


@dataclass
class PreflightReport:
    """一次预检的完整报告。

    Attributes:
        env: 当前运行环境名
        biz_keys: 本次收集到的业务线（按出现顺序）
        results: 全部检查项
    """

    env: str
    biz_keys: list[str] = field(default_factory=list)
    results: list[CheckResult] = field(default_factory=list)

    def sorted_results(self) -> list[CheckResult]:
        """按业务线出现顺序、层顺序、对象名排序，保证输出稳定。"""
        biz_rank = {biz: idx for idx, biz in enumerate(self.biz_keys)}
        return sorted(
            self.results,
            key=lambda item: (
                biz_rank.get(item.biz_key, len(biz_rank)),
                LAYER_ORDER.get(item.layer, 99),
                item.target,
            ),
        )

    @property
    def failures(self) -> list[CheckResult]:
        """阻断性失败项。"""
        return [item for item in self.results if item.is_failure]

    @property
    def ok(self) -> bool:
        """是否全部通过（warn / skip 不算阻断）。"""
        return not self.failures

    def failure_codes(self) -> list[str]:
        """失败类别码去重列表（保持出现顺序）。"""
        codes: list[str] = []
        for item in self.failures:
            if item.code and item.code not in codes:
                codes.append(item.code)
        return codes
