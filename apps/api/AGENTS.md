# API 栈规则（L1）

进 `apps/api` 才读本页。仓规则见根 [AGENTS.md](../../AGENTS.md)。
命令见 [README.md](README.md)，架构见 [docs/PROJECT_ARCHITECTURE.md](docs/PROJECT_ARCHITECTURE.md)，
架构决策见 [docs/adr/0001-demo-service-layer.md](docs/adr/0001-demo-service-layer.md)。

## 调用链

```text
testcases/  → 只调 services；允许 models / assertions；禁止 api / generated / httpx 直连
services/   → 业务编排（AuthService、ItemService 等）
api/        → clients（薄封装） + transport（基于 lib.http_transport.HttpTransport）
models/     → Pydantic 数据结构
assertions/ → 响应信封断言（code / message / data）
data/       → 数据驱动用例的合成数据集
```

强约束：业务逻辑与用例只放 `tests/biz/<biz>/`，不在 `lib/` 写业务代码或业务线名称。

## 依赖与环境

- 使用 `uv`，环境在 `.venv/`；加依赖用 `uv add <package>`，`uv.lock` 必须提交。
- 运行命令都在 `apps/api` 目录执行，根目录不提供 workspace。
- 默认环境 `local`（`pytest.ini` 的 `--env=local`）；Demo 的 `api_base_url` 指向本地 mock server。
- **禁止在代码或配置里硬编码真实域名 / 账号 / 密码 / token / cookie**；
  示例统一使用 `demo`、`example.com`、`example.invalid`、`192.0.2.x` 等保留值。
- 真实环境配置放 `tests/biz/<biz>/conf/*.yaml` 或环境变量，模板文件提交 `${ENV_VAR}` 占位符。
- `.env`、`config/databases/*.yaml`（非 `.example.yaml`）、`tests/biz/*/api/generated/` 均已忽略，禁止提交。

## 登录与配置约定

- `tests/biz/login_registry.py` 不硬编码业务线：按约定发现
  `tests/biz/<biz>/services/auth_service.py` 的 `login(account, password)`（可选 `from_yaml_token`），
  也可通过 `register_login_provider(...)` 显式注册。
- `token_only: true` 写在 `env_settings.yaml` 环境节时，该业务线仅支持 `access_token` 注入。
- `cm.initialize(env=...)` 自动加载 `tests/shared/conf/` 与所有 `tests/biz/*/conf/`。

## 易错点

- **环境预检**：收集后先跑 `lib/preflight/`；新增 / 改业务线依赖只改 `tests/biz/<biz>/preflight.py`，
  不要把 URL、连接名写进 `lib/preflight/`。预检不含登录。
- **失败排查**：`.artifacts/api/logs/debug.log` 的 `[PYTEST] result` → 沿 nodeid 看 `[HTTP]` / 断言堆栈。
- **并行运行**：`python -m runner --path tests/biz/demo -n 2`；`serial` 标记用例会自动排到串行尾段。
- **外部连接**：HTTP 统一走 `lib/http_transport.py`（`HttpTransport`），返回 `ApiHttpResponse`；
  MySQL / ES 分别走 `lib/database/`、`lib/es/`（配置模板见 `config/databases/*.example.yaml`）。
- **生成物**：`tests/biz/<biz>/api/generated/` 由 `maker.run` 生成，禁止手改、不入库。
- **跑次仓**：结果自动写入 `.artifacts/api/warehouse/`，用 `python -m warehouse` 查询。
