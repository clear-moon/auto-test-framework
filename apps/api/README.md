# API 自动化（apps/api）

基于 **Python 3.12 + pytest + Allure + httpx + Pydantic** 的接口自动化框架，配套一条零外部依赖的
`demo` 业务线（本地 mock server）用于演示分层设计、配置管理、环境预检、并行执行与跑次仓。

## 目录结构

```text
apps/api/
├─ conftest.py          # 全局 pytest 钩子：命令行参数、配置初始化、日志、证据、Allure 标签
├─ lib/                 # 基建：config / database / es / preflight / reporting / run_warehouse / evidence / log / path
├─ runner/              # 文件级分片并行运行器（python -m runner）
├─ warehouse/           # 跑次仓 CLI（python -m warehouse），实现在 lib/run_warehouse/
├─ maker/               # OpenAPI 清洗与 API Client 生成（python -m maker.run）
├─ middlewares/         # pytest 中间件配置
├─ plans/               # 命名测试计划（plans/demo-smoke.yaml）
├─ config/databases/    # MySQL / ES 配置模板（*.example.yaml）
├─ tests/
│  ├─ biz/              # 业务线：demo/（conf、testcases、services、api、models、assertions、data、mock_server.py）
│  └─ shared/           # 共享配置（conf/*.yaml）与共享 ES 数据源（es/es_data_source.py）
├─ docs/                # 架构与 ADR
├─ pytest.ini
├─ pyproject.toml / uv.lock
├─ allurerc.json        # Allure 3 报告配置
└─ .env.example         # 本地密钥文件模板（复制为 .env，已忽略）
```

## 快速开始

```powershell
cd apps/api
uv sync
uv run pytest tests/biz/demo -v
```

- 默认 `--env=local`（见 `pytest.ini`）；`demo` 业务线的 `api_base_url` 指向本地 mock server
  `http://127.0.0.1:8765`，由 `tests/biz/demo/preflight.py` / `conftest.py` 自动启动，无需手工起服务。
- 也可单独启动 mock server：`uv run python -m tests.biz.demo.mock_server`。
- 框架自测（不依赖任何外部服务）：

```powershell
uv run pytest lib/preflight/tests lib/run_warehouse/tests runner/tests lib/reporting/tests -q
```

## 常用命令

| 目的 | 命令 |
|------|------|
| 跑全部 Demo 用例（默认串行） | `uv run pytest tests/biz/demo -v` |
| 只跑冒烟标记 | `uv run pytest tests/biz/demo -m smoke -v` |
| 指定环境 | `uv run pytest tests/biz/demo --env=local`（可选 `local` / `test` / `dev`） |
| 免登（用环境配置里的 access_token） | `uv run pytest tests/biz/demo --use-yaml-token` |
| 并行执行（文件级分片） | `python -m runner --path tests/biz/demo -n 2` |
| 按命名计划执行 | `python -m runner --plan demo-smoke` |
| 只做环境预检 | `python -m lib.preflight --env local --biz demo` |
| 查看跑次仓历史 | `python -m warehouse --help` |
| OpenAPI 代码生成 | `python -m maker.run --help`（详见 [maker/MAKER_USAGE.md](maker/MAKER_USAGE.md)） |

> 运行产物统一落在仓库根 `.artifacts/api/`（日志、Allure 原始结果、跑次仓），已被 `.gitignore` 忽略。
> Allure HTML：`npx allure generate ../../.artifacts/api/report/allure/allure-results -o ../../.artifacts/api/report/allure/allure-report --clean`（需全局 Allure 3）。

## Demo 业务线（`tests/biz/demo/`）

| 端点 | 说明 |
|------|------|
| `POST /api/auth/login` | 合成账号 `demo` / `demo` → 返回 `demo-token`（Bearer）并下发 `demo_session` Cookie |
| `GET /api/auth/me` | 需 Bearer token，返回当前用户 |
| `GET /api/items` | 需 Bearer token，支持 `status` / `keyword` / `page` / `page_size` |
| `GET /api/items/{id}` | 条目详情；不存在返回 404 |
| `POST /api/items` | 创建条目；缺少 `name` 返回 400 |
| `POST /api/items/export` | 导出任务（`mode=list|custom`，`format=csv|xlsx`） |
| `GET /health` | 健康检查（预检 / Playwright webServer 复用） |

用例分层：`testcases/`（登录、列表筛选、详情与创建、导出参数化）→ `services/`（`AuthService`、`ItemService`）
→ `api/`（`DemoClient` → `transport` → `lib.http_transport.HttpTransport`）→ 本地 mock server。
响应断言统一走 `assertions/response_assertions.py`，测试数据在 `data/items.py`。

## 配置与密钥

- 配置分层：`tests/shared/conf/`（全局） + `tests/biz/<biz>/conf/`（业务线）；由 `cm.initialize(env=...)` 自动加载。
- 模板文件中的 `${ENV_VAR}` 占位符由使用者按实际环境替换；仓库内**不保存**真实域名、账号、密码、token。
- 数据库连接模板：`config/databases/mysql.example.yaml`、`config/databases/es.example.yaml`；
  使用时复制为 `mysql.yaml` / `es.yaml`（已被 `.gitignore` 忽略）。
- 本地个人密钥放 `apps/api/.env`（参考 `.env.example`，已被忽略，禁止提交）。

## 新增业务线

1. 复制 `tests/biz/demo/` 为 `tests/biz/<biz>/`，改 `conf/env_settings.yaml` 的 `api_base_url` 与账号占位符；
2. 在 `services/auth_service.py` 提供 `login(account, password)`（可选 `from_yaml_token`），
   `tests/biz/login_registry.py` 会按约定自动发现，无需改框架；
3. 如需环境预检，在 `tests/biz/<biz>/preflight.py` 声明
   `PREFLIGHT = {"http": [...], "es": [...], "mysql": [...]}`；
4. 其余目录（api/clients、services、assertions、data、testcases）按 [docs/PROJECT_ARCHITECTURE.md](docs/PROJECT_ARCHITECTURE.md) 组织。

## 文档

- [docs/PROJECT_ARCHITECTURE.md](docs/PROJECT_ARCHITECTURE.md) — 架构、目录与运行链路
- [docs/adr/0001-demo-service-layer.md](docs/adr/0001-demo-service-layer.md) — 服务层与接口层形态
- [maker/MAKER_USAGE.md](maker/MAKER_USAGE.md) — OpenAPI 清洗与 Client 生成
- [AGENTS.md](AGENTS.md) — 协作与编码规则
