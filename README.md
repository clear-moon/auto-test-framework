# AUTO_TEST

面向接口自动化（Python + pytest）与 Web UI 自动化（Playwright + TypeScript）的双栈测试框架 Demo：开箱即用的本地 mock 业务线、清晰的分层约束、并行执行器、环境预检、跑次仓与 Agent 协作技能一应俱全。

## 架构总览

```mermaid
flowchart TB
    subgraph api [apps/api · API 自动化栈]
        A_TC["tests/biz/demo/testcases<br/>test_*.py"] --> A_SVC["services/ 业务编排"]
        A_SVC --> A_API["api/ clients · transport"]
        A_API --> A_MOCK["mock_server.py<br/>127.0.0.1:8765"]
        A_SVC --> A_LIB["lib/ 基建<br/>config · database · es · preflight<br/>reporting · run_warehouse"]
        A_RUN["runner/ 分片并行"] --> A_TC
        A_MK["maker/ OpenAPI sanitize · codegen"] -.生成.-> A_API
        A_TC --> A_RPT["Allure 3 + warehouse 跑次仓"]
    end

    subgraph ui [apps/ui · UI 自动化栈]
        U_TC["tests/biz/demo/testcases<br/>*.spec.ts"] --> U_FIX["fixtures/ 注入"]
        U_FIX --> U_SVC["services/ 业务编排"]
        U_SVC --> U_PAGE["pages/ · components/"]
        U_PAGE --> U_MOCK["mock-app/server.mjs<br/>127.0.0.1:4173"]
        U_SVC --> U_SHARED["tests/shared/<br/>filter-matrix · database-smoke<br/>auth · network"]
        U_TC --> U_RPT["Playwright HTML<br/>trace · video · summarize:e2e"]
    end

    subgraph perf [apps/perf · 性能测试演示]
        P_LOC["locustfile.py · stairs.py"] --> P_SRV["server/app.py 本地靶机"]
        P_LOC --> P_ANA["analyze.py 拐点判读"]
    end

    subgraph agent [Agent 协作]
        SK[".agents/skills/<br/>写作 · 执行 · 分析 · 脑图"] --> TL["tools/ 校验 · 技能镜像同步"]
    end
```

## 技术栈

| 领域 | 技术 |
| --- | --- |
| API 自动化 | Python 3.12+、pytest、Allure 3、pydantic、httpx、uv |
| API 工具链 | OpenAPI 清洗与客户端生成（`openapi-python-client` / `openapi-generator-cli`） |
| API 基建 | MySQL / Elasticsearch 客户端封装、文件级分片并行 runner、SQLite 跑次仓 |
| UI 自动化 | TypeScript、Playwright Test、Node.js、npm |
| UI 共享能力 | 认证 storageState、筛选项矩阵引擎、数据库冒烟套件、网络失败捕获 |
| 性能演示 | Locust、FastAPI、uvicorn |
| CI / 协作 | GitHub Actions、Agent Skills（`.agents/skills/`） |

## 目录结构

```text
.
├─ apps/
│  ├─ api/                    Python + pytest API 自动化
│  │  ├─ lib/                 基建：配置 / 数据库 / ES / HTTP 传输 / 预检 / 报告 / 跑次仓
│  │  ├─ runner/              文件级分片并行运行器（python -m runner）
│  │  ├─ maker/               OpenAPI 清洗与代码生成
│  │  ├─ warehouse/           跑次仓 CLI（python -m warehouse）
│  │  ├─ config/databases/    MySQL / ES 连接模板（*.example.yaml）
│  │  ├─ middlewares/         pytest 中间件骨架
│  │  ├─ plans/               命名测试计划
│  │  ├─ docs/                架构说明与 ADR
│  │  └─ tests/
│  │     ├─ shared/           共享配置与 ES 数据源
│  │     └─ biz/demo/         Demo 业务线（本地 mock server + 分层用例）
│  ├─ ui/                     Playwright + TypeScript UI 自动化
│  │  ├─ scripts/             跑次目录 / 报告摘要 / 报告打开脚本
│  │  ├─ docs/                分层边界与定位约定
│  │  ├─ tests/shared/        认证 / 组件 / filter-matrix / database-smoke / network
│  │  └─ tests/biz/demo/      Demo 业务线
│  └─ perf/                   Locust 性能测试演示（自带靶机与结果判读）
├─ docs/architecture/         API / UI 架构说明（mermaid）
├─ .agents/skills/            Agent 技能源（写作 / 执行 / 分析 / 脑图 / Playwright）
├─ tools/                     技能镜像同步、文档链接校验、catalog 守卫
└─ .github/workflows/ci.yml   API / UI Demo 持续集成
```

## 快速开始

前置要求：Python 3.12+、[uv](https://docs.astral.sh/uv/)、Node.js 20+、npm。

### API Demo

```powershell
cd apps/api
uv sync --frozen
uv run pytest tests/biz/demo -v --tb=short
```

- Demo 用例依赖本地 mock server（`tests/biz/demo/mock_server.py`），由会话 fixture 自动在 `127.0.0.1:8765` 启动，无需外部服务。
- 演示账号为合成值（`demo / demo`），可在 `tests/biz/demo/conf/env_settings.yaml` 查看。
- 并行运行（文件级分片）：`uv run python -m runner --path tests/biz/demo`。
- 跑次仓查询：`uv run python -m warehouse --json failures --latest`。
- 更多命令、分层约束与生成工具用法见 [apps/api/docs/PROJECT_ARCHITECTURE.md](apps/api/docs/PROJECT_ARCHITECTURE.md) 与 [apps/api/maker/MAKER_USAGE.md](apps/api/maker/MAKER_USAGE.md)。

### UI Demo

```powershell
cd apps/ui
npm ci
npx playwright install chromium
npx playwright test tests/biz/demo
```

- 本地演示站（`mock-app/server.mjs`）由 Playwright `webServer` 自动在 `127.0.0.1:4173` 拉起。
- 默认 `TEST_ENV=local`、串行执行（`workers=1`）；`demo-chromium` 依赖 `demo-setup` 完成登录态准备。
- 常用脚本：`npm run test:demo`、`npm run summarize:e2e`、`npm run report:e2e`、`npm run typecheck`。
- 更多说明见 `apps/ui/AGENTS.md` 与 [apps/ui/docs/playwright-layer-boundaries-guide.md](apps/ui/docs/playwright-layer-boundaries-guide.md)。

### 性能测试 Demo（可选）

```powershell
cd apps/perf
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe "fastapi>=0.115" "locust>=2.32" "uvicorn>=0.34" httpx
.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
# 另开终端：
.venv\Scripts\python.exe -m locust -f locustfile.py,stairs.py --host http://127.0.0.1:8000 --headless
```

详见 `apps/perf/README.md`。

## 设计亮点

- **分层清晰、边界可检查**：API 为 `testcases → services → api/clients → transport → generated`；UI 为 `testcases → services → pages/components → locator`。基建与业务物理分离，技能中内置分层审查清单。
- **API 基建完备**（`apps/api/lib/`）：统一配置管理（`ConfigManager`）、MySQL / ES「逻辑连接 → 环境映射 → 物理连接」解析、`http_transport`、日志 / 证据 / 路径 SSOT、Allure 报告归档与跑次仓。
- **环境预检**（`lib/preflight/`）：用例收集后、执行前校验配置、HTTP、ES、MySQL 可达性；失败即整场中止（退出码 2），避免把环境问题误报为用例失败；支持 `--skip-preflight` 与 `--preflight-only`。
- **并行执行器**（`runner/`）：按用例数 LPT 的文件级分片、预登录 token 共享、`serial` 标记用例自动排入串行尾段、独立 Allure 结果目录与日志，最终统一生成报告。
- **跑次仓与报告**（`lib/run_warehouse/`、`lib/report_archive/`）：每次运行记录用例结果与失败摘要，`python -m warehouse` 查询 / 复跑；`pytest` 结束后自动归档报告产物到 `.artifacts/`。
- **OpenAPI 工具链**（`maker/`）：`sanitize` 预处理与 `generate-client` 代码生成，生成的客户端位于业务线 `api/generated/`。
- **UI 共享引擎**（`apps/ui/tests/shared/`）：`filter-matrix` 以 profile + catalog 驱动筛选项 / 导出矩阵；`database-smoke` 提供共享套件；`auth` 管理 storageState；`network` 捕获失败接口；`summarize-playwright-run.mjs` 输出耗时与摘要。
- **Agent 协作技能**（`.agents/skills/`）：测试分析、用例编写（含审查子代理提示词）、执行与报告、脑图生成工作流，配合 `tools/sync_skills.py` 与 `tools/check_knowledge.py` 做一致性校验。

## Demo 业务线说明

- **API：`apps/api/tests/biz/demo/`** — 本地 mock server 提供登录、当前用户、条目列表 / 详情 / 创建与导出接口；数据为合成条目（`item-001` 起，含 `active / archived / draft` 等状态），覆盖登录、参数化导出、列表筛选、详情与创建等分层示例。
- **UI：`apps/ui/tests/biz/demo/`** — 配套本地演示站（`mock-app/server.mjs`）与 Playwright 配置，展示 `demo-setup` 登录态、`demo-chromium` 受保护页面与 `demo-login` 匿名登录三类 project。
- **性能：`apps/perf/`** — 自带 FastAPI 靶机（限并发 + 排队超时模拟容量上限），演示登录态、任务权重、思考时间、阶梯加压与拐点判读。

所有 Demo 账号、口令、token、数据均为合成演示值，不包含任何真实业务或个人信息。

## Roadmap

- [ ] 扩充 Demo 业务线的接口 / UI 用例，覆盖更多分层与断言范式
- [ ] 为 `maker` 流水线与 `runner` 增加更多端到端示例与文档
- [ ] 完善 `docs/architecture/` 的架构图与 ADR
- [ ] 增加更多通用共享组件与开箱即用的 CI 模板
- [ ] 提供可选的测试报告聚合视图与插件示例

## 文档索引

- [docs/architecture/README.md](docs/architecture/README.md)：API / UI 架构说明
- [apps/api/docs/PROJECT_ARCHITECTURE.md](apps/api/docs/PROJECT_ARCHITECTURE.md)：API 架构与目录
- [apps/api/maker/MAKER_USAGE.md](apps/api/maker/MAKER_USAGE.md)：OpenAPI 工具链用法
- [apps/ui/AGENTS.md](apps/ui/AGENTS.md)：UI 工程门禁与约定
- [apps/perf/README.md](apps/perf/README.md)：性能测试演示说明
- [AGENTS.md](AGENTS.md)：仓库级协作规则

## License

[MIT](LICENSE) © 2026 clear-moon
