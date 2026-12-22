# apps/perf —— Locust 性能测试学习项目

自带靶机 + 压测脚本 + 结果判读，用来快速补齐性能测试的「基本流程」。
没有外部依赖、不需要数据库，本地起两个进程就能跑通完整闭环。

## 目录

| 文件 | 作用 |
| --- | --- |
| `server/app.py` | 演示靶机（FastAPI）：登录、检索、详情、导出，内置并发上限用来稳定复现拐点；账号密码为合成演示值 `demopassword` |
| `locustfile.py` | 压测脚本：登录态、任务权重、业务断言、思考时间 |
| `stairs.py` | 阶梯加压曲线：10→30→60→100→150→200→300 并发 |
| `analyze.py` | 结果判读：按档位汇总、定位拐点、生成 Markdown 报告 |

## 快速开始（在 `apps/perf` 下执行）

```powershell
# 1. 首次使用建环境
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe "fastapi>=0.115" "locust>=2.32" "uvicorn>=0.34" httpx

# 2. 起靶机（单独开一个终端，保持运行）
.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000

# 3. Web UI 模式，打开 http://localhost:8089
.venv\Scripts\python.exe -m locust -f locustfile.py --host http://127.0.0.1:8000

# 4. 无头模式跑阶梯加压并出报告
.venv\Scripts\python.exe -m locust -f locustfile.py,stairs.py --host http://127.0.0.1:8000 `
    --headless --html ..\..\.artifacts\perf\stairs.html --csv ..\..\.artifacts\perf\stairs --only-summary

# 5. 判读结果，生成报告
.venv\Scripts\python.exe analyze.py ..\..\.artifacts\perf\stairs --out ..\..\.artifacts\perf\report.md
```

## 靶机可调参数

| 环境变量 | 默认值 | 含义 |
| --- | --- | --- |
| `PERF_MAX_CONCURRENCY` | 5 | 服务端处理槽位数，决定理论吞吐上限 |
| `PERF_QUEUE_TIMEOUT_MS` | 3000 | 排队超时，超时返回 503 |
| `PERF_JITTER` | 0.2 | 响应时间抖动比例，让 P95 与均值拉开差距 |

理论吞吐 ≈ `PERF_MAX_CONCURRENCY / 平均处理耗时`。默认配置约 100 TPS，
所以 200 并发附近开始吃力、300 并发时 P95 明显恶化——正好是想要的拐点形态。

改法示例（放大容量，观察拐点右移）：

```powershell
$env:PERF_MAX_CONCURRENCY=20
.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
```

## 学习重点

跑通只是第一步，重点看这三个现象：

1. **并发涨、TPS 不涨** → 请求在排队，扩容或加槽位才有用，加并发无益。
2. **P95 暴涨但均值平缓** → 长尾问题，只看平均值会漏掉。
3. **失败率抬头** → 已经超过容量上限，先降并发再定位。

## 已知边界

- 靶机用 `asyncio.Semaphore` 模拟容量，属教学模型，不代表真实中间件瓶颈；
- 同机压测会与靶机抢 CPU，300 并发时压测机自身也可能成为瓶颈，真实项目要分离压测机与被测机；
- 单机 Locust 通常压不到几千 QPS，超过后需要分布式（master/worker），本期不涉及。
