# PROJECT_ARCHITECTURE

> API 项目层 SSOT：描述目录、运行链路、架构边界与设计取舍。
> 命令入口见 [README.md](../README.md)，架构决策见 [adr/](adr/)。

## 0. 架构总览

```mermaid
flowchart TB
    subgraph tool [工具层 maker]
        SPECS["OpenAPI JSON（本地，不入库）"]
        SAN[sanitize]
        GENC[generate-client]
    end

    subgraph platform [基建层 lib]
        CFG["config: ConfigManager cm"]
        DB["database / es 连接与 resolver"]
        EVD["evidence / log"]
        RPT["reporting: Allure"]
        PATH["path: 路径 SSOT"]
        PF["preflight: 环境预检"]
    end

    subgraph business [业务层 tests/biz]
        GEN["generated/"]
        API["api/ HTTP 接入子树"]
        SVC["services/ 业务服务"]
        CONF["conf/*.yaml"]
        TC["testcases/"]
    end

    subgraph runtime [运行层]
        PY["pytest + pytest.ini"]
        CF["conftest.py"]
        AL["Allure 3"]
        RUN["runner: 分片并行"]
        WH["warehouse: 跑次仓"]
    end

    SPECS --> SAN --> GENC --> GEN
    PY --> CF --> CFG --> CONF
    TC --> SVC
    SVC --> API --> GEN
    SVC --> DB
    SVC --> EVD
    PY --> AL
    RUN --> PY
    CF --> WH
    PATH -.-> CFG
    PATH -.-> RPT
```

| 层级 | 路径 | 关注内容 |
|------|------|----------|
| 路径 SSOT | [lib/path.py](../lib/path.py) | 业务目录、共享配置、日志、Allure 路径 |
| 基建 | [lib/](../lib/) | `config/`、`database/`、`es/`、`preflight/`、`reporting/`、`evidence`、`log`、`path`、`auth_models` |
| 业务 | [tests/biz/](../tests/biz/) | `demo/` 下 generated、conf、testcases、services、api |
| 共享配置 | [tests/shared/](../tests/shared/) | 与 biz 同级的全局配置与共享 ES 数据源 |
| 工具 | [maker/run.py](../maker/run.py) | OpenAPI 清洗与 generate-client |
| 运行 | [pytest.ini](../pytest.ini) + [conftest.py](../conftest.py) | 环境、fixture、报告钩子 |

---

## 1. 定位

API 栈以 `apps/api/lib/` 为基建、`apps/api/tests/biz/` 承载业务测试资产、`apps/api/maker/` 负责代码生成，
由 pytest 与 Allure 完成运行和报告。

活跃业务线：`demo`（本地 mock 服务，零外部依赖）。

---

## 2. 目录与发现规则

```text
apps/api/
├─ conftest.py          # 全局 pytest 钩子、命令行参数、配置初始化
├─ lib/                 # 基建：config、database、es、preflight、reporting、evidence、utils、log、path
├─ tests/
│  ├─ biz/              # 业务：<biz>/conf、testcases、services、api/；conftest.py 与 login_registry.py
│  └─ shared/           # 共享配置与共享 ES 数据源
├─ maker/               # OpenAPI 清洗与 generate-client（specs/ 本地放置，不入库）
├─ runner/              # 文件级分片并行运行器（python -m runner），自测见 runner/tests/
├─ warehouse/           # 跑次仓 CLI（python -m warehouse），实现在 lib/run_warehouse/
├─ plans/               # 命名测试计划（python -m runner --plan <name> 读 plans/<name>.yaml）
├─ config/databases/    # MySQL + ES 物理连接与逻辑映射（*.example.yaml 模板入库）
├─ middlewares/         # pytest 中间件骨架
└─ pytest.ini
```

- 应用布局路径约定写在 [`lib/path.py`](../lib/path.py)，改布局只改该文件。
- 强约束：业务逻辑与用例只放 `tests/biz/`，不在 `lib/` 写业务代码。
- `cm.initialize(env=...)` 自动扫描 `tests/biz/*/conf/`，并显式加载 `tests/shared/conf/`。
- 登录实现不硬编码业务线：`tests/biz/login_registry.py` 按约定动态发现
  `tests/biz/<biz>/services/auth_service.py` 的 `login(account, password)`，
  也可通过 `register_login_provider(...)` 显式注册。

### 业务线

| biz | 定位 | 说明 |
|-----|------|------|
| `demo` | 本地 mock 业务线 | 依赖进程内 mock server，零外部服务 |

---

## 3. 运行入口与链路

**入口**：`pytest` 读取 `pytest.ini` 的环境配置；`conftest.py` 完成配置初始化、日志、证据与 Allure 标签；
收集结束后由 `lib/preflight/` 按命中业务线做环境预检（配置 / HTTP / ES / MySQL），失败即整场中止。

**请求链**：`testcases → services → api/clients → api/transport → mock/真实服务`。

**配置链**：`--env` → `cm.initialize()` → 扫描 `tests/biz/*/conf/` + `tests/shared/conf/` →
`cm.get_biz("<biz>").get_env(...)` / `cm.shared`。

### 配置与数据库

MySQL 与 ES 均采用「逻辑连接 + 环境映射 + 物理连接」两层模型：

```mermaid
flowchart LR
    CALL["Service / 用例"] --> RESOLVER["resolver: 逻辑名 + env"]
    RESOLVER --> LOGICAL["yaml · logical"]
    LOGICAL --> MANAGER["manager: 物理连接"]
    MANAGER --> CONN["yaml · connections"]
    CONN --> CLIENT["MySQL / ES client"]
```

模板文件：`config/databases/mysql.example.yaml`、`config/databases/es.example.yaml`；
使用前复制为 `mysql.yaml` / `es.yaml` 并填入本地环境（真实账密用环境变量注入，**不入库**）。

---

## 4. 编码约定

- 用例分层：`testcases/` 只调 `services/`；`services/` 负责业务编排；`api/` 负责 HTTP 接入。
- 用例文件头包含「测试目标」「测试步骤」。
- 所有环境相关的域名 / 账号 / token 放 `conf/*.yaml` 或环境变量，禁止硬编码进代码。

---

## 5. 特殊逻辑

1. **自动 Token**：`transport/` 与 Service 可从 fixture 或 `cm` 注入 `access_token`。
2. **动态 Allure 标签**：`feature` 取 `testcases/` 下一级目录名，`epic` 取 `tests/biz/<biz>/` 目录名。
3. **环境预检**：`lib/preflight/` 在收集后执行，业务线可通过 `tests/biz/<biz>/preflight.py` 声明
   `PREFLIGHT = {"http": [...], "es": [...], "mysql": [...]}`；无声明时仅告警不阻断。
4. **跑次仓**：`lib/run_warehouse/` 记录每次运行的用例结果（SQLite + sidecar），`python -m warehouse` 查看。

---

## 6. 技术债与 Maker

- **Maker 流水线**：OpenAPI 导出 → `maker/specs/<biz>/` → `maker.run sanitize` →
  `maker.run generate-client` → `tests/biz/<biz>/api/generated` → 人工补齐 services / clients / testcases。
  命令与工作流见 [maker/MAKER_USAGE.md](../maker/MAKER_USAGE.md)。
- **报告链**：`pytest --alluredir` 写 `.artifacts/api/report/allure/allure-results`，
  HTML 由 Allure 3 `allure generate` 到 `.artifacts/api/report/allure/allure-report`。

---

## 相关文档

- [README.md](../README.md) — 命令入口
- [AGENTS.md](../AGENTS.md) — 协作与编码规则
- [adr/0001-demo-service-layer.md](adr/0001-demo-service-layer.md) — Demo 服务层与接口层形态
