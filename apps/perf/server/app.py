"""性能测试演示靶机：一个带「容量上限」的模拟业务服务。

设计意图
--------
真实系统的瓶颈往往表现为：并发上到某个点后，TPS 不再上涨、响应时间指数级上升、
错误率抬头。本服务用「限并发 + 排队超时」来稳定复现这一现象，方便学习者
反复观察拐点，而不依赖真实数据库或外部依赖。

三个可调环境变量
----------------
- PERF_MAX_CONCURRENCY：服务端处理槽位数（默认 5），决定理论吞吐上限
- PERF_QUEUE_TIMEOUT_MS：排队超时（默认 3000ms），超时返回 503
- PERF_JITTER：响应时间抖动幅度（默认 0.2，即 ±20%），让分位数有区分度

理论吞吐上限 ≈ PERF_MAX_CONCURRENCY / 平均处理耗时（秒）
默认 5 个槽位 × 混合耗时约 47ms → 约 100 TPS，压到 100 并发以上即可看到拐点。
"""

from __future__ import annotations

import asyncio
import os
import random
import time
import uuid

from fastapi import FastAPI, Header, HTTPException, Query
from pydantic import BaseModel

MAX_CONCURRENCY = int(os.getenv("PERF_MAX_CONCURRENCY", "5"))
QUEUE_TIMEOUT_MS = int(os.getenv("PERF_QUEUE_TIMEOUT_MS", "3000"))
JITTER = float(os.getenv("PERF_JITTER", "0.2"))

app = FastAPI(title="Perf Demo Target", version="1.0.0")

# 处理槽位：超过槽位数的请求进入排队，排队过久直接失败
_slots = asyncio.Semaphore(MAX_CONCURRENCY)
# 内存态会话表：登录后签发 token，业务接口校验
_tokens: dict[str, str] = {}

# 合成演示数据，供检索与详情接口复用
_ITEMS = [
    {
        "id": i,
        "name": f"{['alpha', 'beta', 'gamma', 'delta', 'zeta'][i % 5]}-item-{i:04d}",
        "code": f"D{i:04d}",
        "status": ["draft", "active", "archived"][i % 3],
    }
    for i in range(1, 201)
]


class LoginBody(BaseModel):
    """登录请求体。"""

    username: str
    password: str


async def _simulate(cost_ms: int) -> None:
    """模拟一次业务处理：占用一个槽位，超时排队则返回 503。

    Args:
        cost_ms: 本次业务的基准处理耗时（毫秒）。

    Raises:
        HTTPException: 排队超过 PERF_QUEUE_TIMEOUT_MS 时返回 503。
    """
    try:
        await asyncio.wait_for(_slots.acquire(), timeout=QUEUE_TIMEOUT_MS / 1000)
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=503, detail="server busy: queue timeout") from exc

    try:
        # 加入抖动，使 P95 与平均值产生可见差距
        factor = 1 + random.uniform(-JITTER, JITTER)
        await asyncio.sleep(cost_ms * factor / 1000)
    finally:
        _slots.release()


def _require_auth(authorization: str | None) -> str:
    """校验请求头中的 Bearer token，返回登录用户名。

    Args:
        authorization: 请求头 Authorization 原值。

    Raises:
        HTTPException: 未携带或 token 失效时返回 401。
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="missing token")
    token = authorization.removeprefix("Bearer ").strip()
    username = _tokens.get(token)
    if not username:
        raise HTTPException(status_code=401, detail="invalid token")
    return username


@app.get("/api/health")
async def health() -> dict:
    """健康检查：压测脚本启动前用它确认靶机已就绪。"""
    return {"code": 0, "data": {"status": "ok", "slots": MAX_CONCURRENCY}}


@app.post("/api/login")
async def login(body: LoginBody) -> dict:
    """登录并签发 token，模拟真实系统的一次性鉴权开销。"""
    await _simulate(30)
    if body.password != "demopassword":
        # 业务失败仍返回 HTTP 200，便于演示「HTTP 200 不代表业务成功」
        return {"code": 1001, "msg": "用户名或密码错误", "data": None}
    token = uuid.uuid4().hex
    _tokens[token] = body.username
    return {"code": 0, "msg": "ok", "data": {"token": token}}


@app.get("/api/search")
async def search(
    keyword: str = Query("item", description="检索关键词，长度需 ≥ 2"),
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=50),
    authorization: str | None = Header(default=None),
) -> dict:
    """列表检索：压测主链路，单次处理耗时约 50ms。"""
    _require_auth(authorization)
    await _simulate(50)
    if len(keyword) < 2:
        return {"code": 1001, "msg": "关键词至少 2 个字符", "data": None}
    hits = [x for x in _ITEMS if keyword in x["name"]]
    start = (page - 1) * size
    return {
        "code": 0,
        "msg": "ok",
        "data": {"total": len(hits), "list": hits[start: start + size]},
    }


@app.get("/api/detail/{item_id}")
async def detail(item_id: int, authorization: str | None = Header(default=None)) -> dict:
    """详情查询：轻量接口，单次处理耗时约 20ms。"""
    _require_auth(authorization)
    await _simulate(20)
    item = next((x for x in _ITEMS if x["id"] == item_id), None)
    if item is None:
        return {"code": 1002, "msg": "记录不存在", "data": None}
    return {"code": 0, "msg": "ok", "data": item}


@app.get("/api/export")
async def export(authorization: str | None = Header(default=None)) -> dict:
    """导出任务：重接口，单次处理耗时约 150ms，最容易被压垮。"""
    _require_auth(authorization)
    await _simulate(150)
    return {"code": 0, "msg": "ok", "data": {"rows": len(_ITEMS), "cost_ms": 150}}


@app.get("/api/_probe")
async def probe() -> dict:
    """探针：返回服务启动时间与当前时间戳，便于肉眼确认服务仍在响应。"""
    return {"code": 0, "data": {"now": time.time(), "slots": MAX_CONCURRENCY}}
