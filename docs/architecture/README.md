# 架构文档索引

本目录放 AUTO_TEST 两套测试栈的架构说明，均以 mermaid 图为主。口径来自仓库当前代码结构：

- API 栈：[api-architecture.md](./api-architecture.md)
- UI 栈：[ui-architecture.md](./ui-architecture.md)
- API 项目层细节：[apps/api/docs/PROJECT_ARCHITECTURE.md](../../apps/api/docs/PROJECT_ARCHITECTURE.md)
- UI 分层边界：[apps/ui/docs/playwright-layer-boundaries-guide.md](../../apps/ui/docs/playwright-layer-boundaries-guide.md)

## 总览

```mermaid
flowchart LR
    subgraph api [apps/api]
        A1["pytest / runner"] --> A2["tests/biz/demo"]
        A2 --> A3["lib/ 基建"]
        A2 --> A4["mock_server（本地）"]
        A5["maker/"] -.OpenAPI 生成.-> A2
        A3 --> A6[".artifacts/ + warehouse"]
    end

    subgraph ui [apps/ui]
        U1["Playwright Test"] --> U2["tests/biz/demo"]
        U2 --> U3["tests/shared/ 共享引擎"]
        U2 --> U4["mock-app（本地）"]
        U3 --> U5[".artifacts/ui/playwright-runs"]
    end

    subgraph perf [apps/perf]
        P1["Locust"] --> P2["server/app.py 靶机"]
        P1 --> P3["analyze.py"]
    end
```

| 栈 | 定位 | 入口 | 产物 |
| --- | --- | --- | --- |
| API | 接口契约、业务编排与数据校验自动化 | `pytest`（串行）/ `python -m runner`（并行） | Allure 结果与报告、`.artifacts/api/`、跑次仓 |
| UI | 页面交互、筛选项矩阵与导出能力自动化 | `npx playwright test` | HTML 报告、trace / video、`.artifacts/ui/playwright-runs/` |
| 性能 | 本地靶机 + 阶梯加压 + 拐点判读演示 | `locust` / `python analyze.py` | `.artifacts/perf/` |

## 维护提示

- 修改 API 结构时同步更新 [api-architecture.md](./api-architecture.md) 与 `apps/api/docs/PROJECT_ARCHITECTURE.md`。
- 修改 UI 分层、project 或共享引擎时同步更新 [ui-architecture.md](./ui-architecture.md) 与 `apps/ui/docs/playwright-layer-boundaries-guide.md`。
- 层级新增或消失时同步更新根 [README.md](../../README.md) 与 [AGENTS.md](../../AGENTS.md)。
