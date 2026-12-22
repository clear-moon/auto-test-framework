# API 架构（apps/api）

API 栈以 `apps/api/lib/` 为基建、`apps/api/tests/biz/` 承载业务测试资产、`apps/api/maker/` 负责代码生成，由 pytest 完成收集与执行，Allure 3 与跑次仓负责产物与记录。

## 1. 分层总览

```mermaid
flowchart TB
    subgraph data [上游资料（本地，不入库）]
        SPEC["OpenAPI JSON<br/>maker/specs/&lt;biz&gt;/"]
        DOC["接口说明 / 功能说明"]
    end

    subgraph maker [工具层 apps/api/maker]
        SAN["sanitize<br/>预处理清洗"]
        GENC["generate-client<br/>客户端生成"]
        SPEC --> SAN --> GENC
    end

    subgraph biz [业务层 apps/api/tests/biz/&lt;biz&gt;]
        TC["testcases/<br/>test_*.py"] --> SVC["services/<br/>业务编排"]
        SVC --> API["api/<br/>clients · transport"]
        API --> GEN["generated/<br/>生成客户端"]
        SVC --> MOD["models · assertions · data"]
        CONF["conf/<br/>global + env YAML"]
    end

    subgraph lib [基建层 apps/api/lib（禁止写业务逻辑）]
        CFG["config · cm"]
        DB["database · es<br/>resolver + manager"]
        HTTP["http_transport"]
        PF["preflight<br/>环境预检"]
        RPT["reporting · report_archive<br/>evidence · log · path"]
        WH["run_warehouse<br/>跑次仓"]
    end

    subgraph runtime [运行层]
        PY["pytest + pytest.ini + conftest.py"]
        RUN["runner<br/>分片并行 + 预登录"]
        ALLURE["Allure 3<br/>generate / inspect"]
        CLI["warehouse CLI"]
    end

    GENC --> GEN
    DOC -.参考.-> TC
    PY --> CONF
    PY --> PF
    PY --> RPT
    RUN --> PY
    TC --> SVC
    SVC --> HTTP
    SVC --> DB
    SVC --> RPT
    PY --> ALLURE
    PY --> WH
    WH --> CLI
    CFG --> CONF
```

## 2. 目录结构

```text
apps/api/
├─ conftest.py              # 全局 pytest 钩子、命令行参数与配置初始化
├─ pytest.ini               # 默认环境、标记、Allure 输出目录等
├─ pyproject.toml / uv.lock # 依赖与 pytest 插件入口
├─ allurerc.json            # Allure 3 报告配置
├─ lib/
│  ├─ config/               # ConfigManager：扫描并加载 biz / shared 配置
│  ├─ database/             # MySQL 逻辑连接 → 环境映射 → 物理连接
│  ├─ es/                   # Elasticsearch 连接解析与封装
│  ├─ preflight/            # 收集后、执行前的环境预检
│  ├─ reporting/            # Allure 命令封装
│  ├─ report_archive/       # 报告产物归档插件
│  ├─ run_warehouse/        # 跑次记录存储、查询、复跑
│  ├─ http_transport.py     # HTTP 传输与 biz 基础地址解析
│  ├─ evidence.py / log.py / path.py / auth_models.py
│  └─ utils/                # 通用工具
├─ runner/                  # 文件级分片并行运行器（python -m runner）
├─ maker/                   # OpenAPI sanitize 与 generate-client
│  └─ codegen/ · sanitize/
├─ warehouse/               # 跑次仓 CLI 壳（python -m warehouse）
├─ config/databases/        # mysql.example.yaml / es.example.yaml 模板
├─ middlewares/             # pytest 中间件骨架
├─ plans/                   # 命名测试计划（demo-smoke.yaml）
├─ docs/                    # PROJECT_ARCHITECTURE.md 与 ADR
└─ tests/
   ├─ shared/               # 共享配置与共享 ES 数据源
   └─ biz/
      ├─ conftest.py        # 业务公共 fixture 与共享登录信息读取
      ├─ login_registry.py  # 按约定发现各业务线 login 实现
      └─ demo/              # Demo 业务线（本地 mock）
         ├─ conf/           # global_settings.yaml / env_settings.yaml
         ├─ api/            # clients / transport
         ├─ services/       # auth_service / item_service
         ├─ models/ · assertions/ · data/
         ├─ mock_server.py  # 本地 mock server（127.0.0.1:8765）
         ├─ preflight.py    # 预检依赖声明
         └─ testcases/      # 登录 / 条目
```

## 3. 设计时链路（OpenAPI → generated）

```mermaid
flowchart LR
    A["OpenAPI 规格<br/>maker/specs/&lt;biz&gt;/"] --> B["maker.run sanitize"]
    B --> C["maker.run generate-client"]
    C --> D["tests/biz/&lt;biz&gt;/api/generated"]
    D --> E["人工补齐<br/>clients / transport / services / testcases"]
```

- `maker/specs/` 为本地原料目录，不随仓库分发。
- `generated/` 为生成产物，不手改；Demo 业务线为了零外部依赖直接提供手写 `api/clients` 与 `transport`。
- 配置与命令见 `apps/api/maker/MAKER_USAGE.md`。

## 4. 运行时链路

```mermaid
sequenceDiagram
    participant CLI as pytest / runner
    participant CF as conftest.py
    participant CM as lib.config
    participant PF as lib.preflight
    participant TC as testcases
    participant SVC as services
    participant API as api/clients/transport
    participant SUT as mock_server / 被测 API
    participant RPT as Allure + warehouse

    CLI->>CF: 解析 --env 等参数
    CF->>CM: initialize(env)
    CM-->>CF: 加载 tests/biz/*/conf + tests/shared/conf
    CF->>PF: 收集后执行环境预检
    PF-->>CF: 配置 / HTTP / ES / MySQL 检查
    CF->>TC: 执行用例
    TC->>SVC: 业务动作（check_* / service）
    SVC->>API: 调用客户端
    API->>SUT: HTTP 请求
    SUT-->>API: 响应信封
    API-->>SVC: 结果
    SVC-->>TC: 断言结果
    TC->>RPT: Allure 原始结果 + 跑次记录
```

关键点：

- **配置链**：`--env` → `cm.initialize()` → 扫描 `tests/biz/*/conf/` 与 `tests/shared/conf/` → `cm.get_biz("<biz>").get_env(...)`。
- **环境预检**：`lib/preflight/` 在收集后执行；业务线通过 `tests/biz/<biz>/preflight.py` 声明依赖；不通过时 pytest 以退出码 2 中止，不执行用例、不写跑次记录。
- **登录**：`tests/biz/login_registry.py` 按约定动态发现 `tests/biz/<biz>/services/auth_service.py` 的 `login(account, password)`，也支持显式注册；并行 runner 主进程预登录并共享 token。
- **报告与跑次仓**：`pytest.ini` 将 Allure 原始结果写到 `.artifacts/api/report/allure/allure-results/`；`lib/report_archive/` 归档跑次；`lib/run_warehouse/` 记录结果并支持 `python -m warehouse` 查询与复跑。
- **并行 runner**：主进程按文件用例数做 LPT 分片，`serial` 标记用例进入串行尾段；各分片使用独立 Allure 目录与日志。

## 5. 依赖规则

```mermaid
flowchart LR
    TC["用例层 testcases/"] --> SVC["服务层 services/"]
    SVC --> API["接口层 api/"]
    API --> GEN["generated/"]
    API --> HTTP["lib.http_transport"]
    SVC --> DB["lib.database / lib.es"]
    SVC --> CFG["lib.config"]
    TC --> LIB["models / assertions / data / conf"]
```

| 允许 | 禁止 |
| --- | --- |
| `testcases → services` | 用例直连 HTTP（requests / httpx / urllib） |
| `services → api → generated` 或 `transport` | 用例 import `api/`、`generated/`、`clients` |
| `services → lib.database / lib.es / lib.config` | `lib/` 中写业务逻辑 |
| 通过 `lib.http_transport` 发起请求 | 手改 `generated/` 或把真实 token 写进代码 |

## 6. 配置与数据库模板

```mermaid
flowchart LR
    CALL["Service / 用例"] --> RESOLVER["resolver：逻辑名 + env"]
    RESOLVER --> LOGICAL["yaml · logical"]
    LOGICAL --> MANAGER["manager：物理连接"]
    MANAGER --> CONN["yaml · connections"]
    CONN --> CLIENT["MySQL / ES client"]
```

- 模板：`config/databases/mysql.example.yaml`、`es.example.yaml`；使用前复制为 `mysql.yaml` / `es.yaml` 并填入本地环境。
- 真实账密通过环境变量或本地未跟踪配置注入，禁止入库。
- 业务环境域名、账号、token 放 `tests/biz/<biz>/conf/*.yaml`，Demo 均为合成值。

## 7. Demo 业务线

`apps/api/tests/biz/demo/` 是唯一的 Demo 业务线：

- 依赖进程内 `mock_server.py`（默认 `127.0.0.1:8765`，仅标准库实现），无需外部服务。
- 接口：`POST /api/auth/login`、`GET /api/auth/me`、`GET/POST /api/items`、`GET /api/items/{id}`、`POST /api/items/export`。
- 分层示例：`testcases → services → DemoClient → transport → mock_server`，含登录、列表筛选、详情与创建、参数化导出等用例。
- 合成账号：`demo / demo`（见 `conf/env_settings.yaml`），token 为 `demo-token`。
