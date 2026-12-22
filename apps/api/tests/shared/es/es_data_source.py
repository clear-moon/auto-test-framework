"""
共享 ES 数据源：按 table_id + 逻辑连接解析 engaged 索引，统一 count/search 与证据输出。

各业务 ES Oracle 组合本模块，不再各自维护 _ES_SHELL / get_engaged_index_name / 请求日志。
本模块位于 tests/shared/es，相对 lib/es 连接壳：此处含 engaged 解析与执行编排，不含业务 DSL。
"""

from __future__ import annotations

import time
from typing import Any, Callable, Mapping, Optional, Protocol

from lib.database.resolver import get_db_for_env
from lib.es.resolver import EsConnectionShell
from lib.evidence import begin_roundtrip, emit

# MySQL 逻辑库名（medical_databases.engaged）
DEFAULT_LOGICAL_DB_NAME = "demo_db"


class IndexNameProvider(Protocol):
    """索引名提供协议，便于单测注入。"""

    def __call__(self) -> str: ...


def resolve_engaged_index_name(
    *,
    table_id: str,
    logical_db_name: str = DEFAULT_LOGICAL_DB_NAME,
) -> str:
    """
    查当前 pytest 环境 MySQL 的 medical_databases.engaged，返回启用的 ES 索引名。

    Args:
        table_id: medical_databases.table_name
        logical_db_name: MySQL 逻辑连接名

    Returns:
        ES 索引名

    Raises:
        ValueError: 未找到可用 engaged
    """
    db = get_db_for_env(logical_db_name)
    sql = "SELECT engaged FROM medical_databases WHERE table_name = %s LIMIT 1"
    row = db.select_one(sql, params=(table_id,))
    if not row or not (row.get("engaged") or "").strip():
        raise ValueError(
            f"medical_databases 未找到可用 engaged: table_name={table_id}"
        )
    return row["engaged"].strip()


class SharedEsDataSource:
    """
    可注入的共享 ES 数据源。

    默认行为与原先各 Service 内嵌逻辑一致：按 table_id 解析索引，经 EsConnectionShell 执行。
    """

    def __init__(
        self,
        *,
        table_id: str,
        logical_es_name: str,
        logical_db_name: str = DEFAULT_LOGICAL_DB_NAME,
        es_shell: Optional[EsConnectionShell] = None,
        index_provider: Optional[Callable[[], str]] = None,
    ) -> None:
        """
        初始化共享 ES 数据源。

        Args:
            table_id: medical_databases.table_name
            logical_es_name: 逻辑 ES 连接名（5.0 各库统一为 demo_es）
            logical_db_name: MySQL 逻辑连接名
            es_shell: 可选注入的 ES Shell（单测 fake）
            index_provider: 可选注入的索引名提供函数（单测 fake）
        """
        self._table_id = table_id
        self._logical_es_name = logical_es_name
        self._logical_db_name = logical_db_name
        self._es_shell = es_shell or EsConnectionShell(logical_es_name)
        self._index_provider = index_provider

    def get_index_name(self) -> str:
        """返回当前环境启用的 ES 索引名。"""
        if self._index_provider is not None:
            return self._index_provider()
        return resolve_engaged_index_name(
            table_id=self._table_id,
            logical_db_name=self._logical_db_name,
        )

    def _logical_es_name_for_evidence(self) -> str | None:
        """返回逻辑 ES 连接名；注入 shell 无该属性时省略。"""
        if hasattr(self._es_shell, "logical_name"):
            return str(self._es_shell.logical_name)
        return self._logical_es_name

    def _emit_es_request(
        self,
        *,
        index: str,
        body: Mapping[str, Any],
        kind: str,
    ) -> int:
        """输出 ES 请求证据，返回往返序号。"""
        seq = begin_roundtrip()
        payload: dict[str, Any] = {
            "index": index,
            "kind": kind,
            "body": dict(body),
        }
        logical_name = self._logical_es_name_for_evidence()
        if logical_name:
            payload["logical_es_name"] = logical_name
        # 全量请求体只落 debug.log（log.log 为 info 级）
        emit("ES", f"请求 {kind} {index}", payload, seq=seq, level="debug")
        return seq

    def _emit_es_response(
        self,
        *,
        index: str,
        kind: str,
        response: Mapping[str, Any],
        elapsed_seconds: float,
        seq: int,
    ) -> None:
        """输出 ES 响应证据（与请求同序号）。"""
        payload: dict[str, Any] = {
            "index": index,
            "kind": kind,
            "elapsed_seconds": elapsed_seconds,
            "response": dict(response),
        }
        logical_name = self._logical_es_name_for_evidence()
        if logical_name:
            payload["logical_es_name"] = logical_name
        # 全量响应体只落 debug.log（log.log 为 info 级）
        emit("ES", f"响应 {kind} {index}", payload, seq=seq, level="debug")

    def count(self, body: Mapping[str, Any]) -> int:
        """
        执行 ES count。

        Args:
            body: ES count 请求体（通常含 query）

        Returns:
            文档数

        Raises:
            AssertionError: 响应缺少 count
        """
        index = self.get_index_name()
        payload = dict(body)
        seq = self._emit_es_request(index=index, body=payload, kind="count")
        started = time.perf_counter()
        result = self._es_shell.count(index=index, body=payload)
        elapsed = time.perf_counter() - started
        self._emit_es_response(
            index=index,
            kind="count",
            response=result,
            elapsed_seconds=elapsed,
            seq=seq,
        )
        if "count" not in result:
            raise AssertionError(f"ES count 响应缺少 count: {result}")
        return int(result["count"])

    def search_raw(
        self,
        body: Mapping[str, Any],
        *,
        kind: str = "search",
    ) -> dict[str, Any]:
        """
        执行 ES search，不强制要求 aggregations（用于 hit 采样等）。

        Args:
            body: ES search 请求体
            kind: 日志标签（search / aggregate）

        Returns:
            完整 search 响应
        """
        index = self.get_index_name()
        payload = dict(body)
        seq = self._emit_es_request(index=index, body=payload, kind=kind)
        started = time.perf_counter()
        result = self._es_shell.search(index=index, body=payload)
        elapsed = time.perf_counter() - started
        self._emit_es_response(
            index=index,
            kind=kind,
            response=result,
            elapsed_seconds=elapsed,
            seq=seq,
        )
        return result

    def search(self, body: Mapping[str, Any]) -> dict[str, Any]:
        """
        执行 ES search，并校验响应含 aggregations。

        Args:
            body: ES search 请求体

        Returns:
            完整 search 响应

        Raises:
            AssertionError: 响应缺少 aggregations
        """
        result = self.search_raw(body, kind="aggregate")
        aggregations = result.get("aggregations")
        if aggregations is None:
            raise AssertionError(f"ES 聚合响应缺少 aggregations: {result}")
        return result

    def search_aggregations(self, body: Mapping[str, Any]) -> dict[str, Any]:
        """执行 search 并仅返回 aggregations 段。"""
        return self.search(body)["aggregations"]

    def assert_terms_complete(
        self,
        agg_result: Mapping[str, Any],
        *,
        agg_name: str,
        size: int,
    ) -> None:
        """
        校验 terms 聚合未截断（sum_other_doc_count != 0 则失败）。

        内联于此避免 shared 依赖任一 biz 包。
        """
        other = int(agg_result.get("sum_other_doc_count") or 0)
        if other != 0:
            buckets = agg_result.get("buckets") or []
            raise AssertionError(
                f"ES terms bucket 不够: agg={agg_name}, size={size}, "
                f"returned_buckets={len(buckets)}, sum_other_doc_count={other}"
            )
