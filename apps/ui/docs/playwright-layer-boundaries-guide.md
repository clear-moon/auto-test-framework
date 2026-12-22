# Playwright 分层边界落地指南

## 目的

本指南约束 UI 自动化用例的职责边界，确保用例只表达业务场景，页面操作和业务编排分别停留在正确层级。

## 强制调用链

```text
testcases -> services -> pages/components -> locator
```

业务资产根目录为 `tests/biz/<biz>/`（`assertions/ components/ config/ data/ fixtures/ models/ pages/ services/ setup/ testcases/ utils/`），共享组件和配置位于 `tests/shared/`。

## 分层职责

### testcases

用例层只描述要验证的业务目标和最终断言。

允许：

- 通过 fixture 获取 service。
- import `models`、`assertions` 和 `data`。
- 组织测试名称、标签、分组和用例输入。

禁止：

- import `pages` 或 `components`。
- 直接接收 `Page`、`Locator` 或实例化 Page Object。
- 绕过 service 操作页面。

### services

service 是用例层的唯一业务入口，负责业务编排、结果聚合和跨页面流程。

应该：

- 使用业务语义命名。
- 在关键流程中使用 `test.step()`。
- 向用例暴露业务结果，不暴露 `Page` 或 `Locator`。
- 与 `testcases/` 的业务域保持镜像对齐。

不应该：

- 管理登录态、数据清理等资源生命周期。
- 直接承载大量 locator 细节。

### pages

Page Object 封装单页面导航、locator、用户动作和页面级断言。

应该：

- 只被 `services/` 或 `setup/` 调用。
- 隐藏 locator 和页面交互细节。
- 使用用户语义描述方法。

不应该：

- 反向 import `services/` 或 `testcases/`。
- 管理测试数据生命周期。
- 实现跨多个页面的大业务流程。

### components

component 封装可复用控件，例如表格、弹框、筛选器、树选择器、日期选择器和编辑器。

跨业务复用控件放在 `tests/shared/components/`，业务私有控件放在 `tests/biz/<biz>/components/`。

### fixtures

fixture 负责资源生命周期和 service 注入，包括登录态依赖、数据准备与清理、API client 和测试账号资源。

fixture 可以创建并注入 service，但业务编排仍留在 service。

### models、data、assertions

- `models/`：业务输入输出类型。
- `data/`：结构化用例数据。
- `assertions/`：可复用的业务断言辅助。

## 其他边界

- `setup/` 用于登录态等前置项目，允许直接操作 page。
- `utils/` 只放无业务状态、无页面交互的通用辅助逻辑。
- `config/` 只维护环境入口、账号和存储态路径。
- 用例文件使用 `*.spec.ts`，setup 使用 `*.setup.ts`。

提交前核对清单见 [AGENTS.md](../AGENTS.md)「易错点」。
