# UI 架构（apps/ui）

UI 栈基于 Playwright Test + TypeScript，以 `tests/biz/<biz>/` 承载业务资产，`tests/shared/` 提供认证、组件、筛选项矩阵、数据库冒烟与网络捕获等共享能力。

## 1. 分层总览

```mermaid
flowchart TB
    subgraph config [配置与运行入口]
        PC["playwright.config.ts<br/>projects · webServer · reporter"]
        ENV["tests/biz/&lt;biz&gt;/config/environments.ts<br/>TEST_ENV → baseURL / authState"]
    end

    subgraph biz [业务层 tests/biz/&lt;biz&gt;]
        TC["testcases/<br/>*.spec.ts"] --> FIX["fixtures/<br/>注入 service"]
        FIX --> SVC["services/<br/>业务编排"]
        SVC --> PAGE["pages/<br/>Page Object · 唯一 locator 层"]
        SVC --> CMP["components/"]
        TC --> MD["models · data · assertions"]
        SETUP["setup/*.setup.ts<br/>登录态前置"] --> AUTH["playwright/.auth/"]
    end

    subgraph shared [共享层 tests/shared]
        SH_AUTH["auth/"]
        SH_CMP["components/<br/>table · dialog · filter-form · ace-editor"]
        SH_FM["filter-matrix/<br/>catalog · widgets · runner"]
        SH_DB["database-smoke/<br/>pages · services · assertions"]
        SH_NET["network/<br/>失败接口捕获"]
        SH_CFG["config/<br/>target-env · monorepo-root"]
    end

    subgraph runtime [运行与产物]
        PW["Playwright Test + Chromium"]
        MOCK["mock-app/server.mjs<br/>127.0.0.1:4173"]
        SCR["scripts/<br/>playwright-run-dir · summarize · show-report"]
        RPT[".artifacts/ui/playwright-runs/&lt;时间戳&gt;/<br/>report · test-results · results.json"]
    end

    PC --> ENV
    PC --> PW
    PW --> TC
    PW --> SETUP
    SETUP --> AUTH
    FIX --> SVC
    SVC --> PAGE
    PAGE --> MOCK
    PAGE --> SH_CMP
    SVC --> SH_FM
    SVC --> SH_DB
    SVC --> SH_NET
    PW --> SCR --> RPT
```

## 2. 目录结构

```text
apps/ui/
├─ playwright.config.ts      # projects、webServer、reporter、超时与 trace 策略
├─ package.json              # 脚本与 devDependencies
├─ tsconfig.json
├─ mock-app/                 # 本地演示站（webServer 自动启动，127.0.0.1:4173）
├─ scripts/
│  ├─ playwright-run-dir.mjs # 跑次目录布局
│  ├─ summarize-playwright-run.mjs # 跑后摘要与 run-details.md
│  └─ show-latest-report.mjs # 打开最近一次报告
├─ docs/
│  ├─ playwright-layer-boundaries-guide.md
│  └─ antd-locator-conventions.md
└─ tests/
   ├─ shared/
   │  ├─ auth/               # storageState 等认证辅助
   │  ├─ components/         # 表格 / 弹框 / 筛选表单 / 编辑器组件
   │  ├─ config/             # 环境解析与仓库根定位
   │  ├─ database-smoke/     # 数据库冒烟共享套件（models / pages / services / assertions）
   │  ├─ filter-matrix/      # 筛选项矩阵引擎：catalog、widgets、runner、service
   │  └─ network/            # 接口失败捕获
   └─ biz/<biz>/             # 业务资产（Demo 为 demo）
      ├─ config/environments.ts
      ├─ data/ · models/ · assertions/ · utils/
      ├─ pages/ · components/   # 业务页面对象与私有组件
      ├─ services/ · fixtures/  # 业务编排与 fixture 注入
      ├─ setup/                 # 登录态前置
      └─ testcases/             # *.spec.ts（与 services 镜像）
```

## 3. Playwright project 与运行流程

```mermaid
flowchart LR
    START["npx playwright test"] --> ENV["解析 TEST_ENV<br/>（默认 local）"]
    ENV --> PROJECT{"匹配 project"}
    PROJECT -->|demo-setup| S1["setup/*.setup.ts<br/>登录并写 storageState"]
    S1 --> AUTH["playwright/.auth/"]
    AUTH --> S2["demo-chromium<br/>受保护页面用例"]
    PROJECT -->|demo-login| S3["demo-login<br/>匿名登录用例"]
    PROJECT -->|demo-chromium| S2
    S2 --> REPORT["HTML report<br/>results.json · trace / video"]
    S3 --> REPORT
    REPORT --> SUM["npm run summarize:e2e<br/>摘要 + run-details.md"]
```

- `playwright.config.ts` 定义 `demo-setup`、`demo-chromium`、`demo-login` 三个 project；`demo-chromium` 依赖 `demo-setup` 的登录态。
- `webServer` 自动启动 `mock-app/server.mjs`（健康检查 `/health`）；本地已有实例时复用。
- 默认 `workers: 1` 串行、默认 `TEST_ENV=local`；CI 下自动 headless、`retries: 2`、启用 `github` reporter。
- 产物统一写入 `.artifacts/ui/playwright-runs/<时间戳>/`，由 `scripts/playwright-run-dir.mjs` 统一布局。

## 4. 用例执行时序

```mermaid
sequenceDiagram
    participant PW as Playwright
    participant SET as demo-setup
    participant SPEC as *.spec.ts
    participant FIX as fixtures
    participant SVC as services
    participant PAGE as pages / components
    participant WEB as mock-app

    PW->>SET: 执行登录 setup
    SET->>WEB: 登录
    WEB-->>SET: 会话 Cookie
    SET->>SET: 写入 playwright/.auth/
    PW->>SPEC: 执行用例（复用 storageState）
    SPEC->>FIX: 注入 service
    FIX->>SVC: 业务方法
    SVC->>PAGE: 页面操作
    PAGE->>WEB: 浏览器交互
    WEB-->>PAGE: 页面状态
    PAGE-->>SVC: 页面对象结果
    SVC-->>SPEC: 断言结果
    SPEC->>PW: 报告 / trace / 截图
```

## 5. 依赖规则

| 允许 | 禁止 |
| --- | --- |
| `testcases → services`（经 fixture 注入） | 用例 import `pages/*` / `components/*` |
| `services → pages / components → locator` | 用例直连 `page.locator / click / fill / goto` 或 `new XxxPage(` |
| `setup → page`（登录前置） | `services` 中注册 `test()` / `describe()` |
| 收集期 import profile / 字段表 | 在 spec 内拼 locator 或新增按库复制的 runner |
| 复用 `tests/shared/` 引擎与组件 | 把真实账号、Cookie、token 提交进仓库 |

## 6. 共享能力

| 模块 | 作用 |
| --- | --- |
| `tests/shared/filter-matrix/` | 以 `catalog/<lib>/library.json` + `filters.json` 与 profile 驱动的筛选项 / 同页 / 导出矩阵引擎；`tools/check_filter_catalog.py` 做 catalog 守卫 |
| `tests/shared/database-smoke/` | 数据库公共功能的页面对象、服务、断言与套件模型 |
| `tests/shared/components/` | 跨业务复用控件：表格、弹框、筛选表单、编辑器 |
| `tests/shared/auth/` | 登录态存储与校验辅助 |
| `tests/shared/network/` | 失败接口捕获（配合跑后摘要） |
| `tests/shared/config/` | `TEST_ENV` 解析与 monorepo 根路径定位 |
| `scripts/summarize-playwright-run.mjs` | 汇总当次跑次结果并写 `run-details.md`，对话只输出摘要 |

## 7. Demo 业务线

`apps/ui/tests/biz/demo/` 是唯一的 Demo 业务线：

- 使用本地演示站 `mock-app/server.mjs`，不访问外网；账号与数据均为合成值。
- 展示三种入口：`demo-setup` 登录态准备、`demo-chromium` 受保护页面用例、`demo-login` 匿名登录用例。
- 分层示例遵循 `testcases → services → pages/components`，种子数据与断言集中管理。
