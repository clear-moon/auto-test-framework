# ADR-0001: Demo 业务线的服务层与接口层形态

## 状态

已接受（2026-12-22）。

## 背景

测试项目在业务线增多后容易出现两类问题：

- **服务层**：每个库/模块各自实现一套请求组包与断言，公共层不断长出「取数对象」「基类栈」，
  调用链变长、职责不清。
- **接口层**：客户端薄封装散落各处，登录、Token 解析、错误信封处理无法复用。

Demo 业务线用最小可运行代码展示推荐的形态，作为新业务线接入时的模板。

## 决策

### 一、服务层：自包含、只做编排

1. **服务层按业务模块自包含**：`services/<module>/` 内放该模块的请求组包、断言与业务流程，
   允许少量同构复制，不强行抽象公共基类。
2. **Service 是普通类**：`check_*` 方法只做转发/编排，不持有全局状态。
3. **取数依赖按名导入**：`api/clients` 与 `api/transport` 在模块级构造，服务层直接 import。
4. **共享层只收纯函数原语**：`lib/` 只提供与业务无关的基建（配置、HTTP transport、证据、日志、报告）。

调用链：`testcases → Service → services/<module>/checks → api/clients → api/transport → mock/真实服务`。

### 二、接口层：统一 `HttpTransport`

1. **所有客户端走 `lib.http_transport.HttpTransport`**：统一超时、日志、Allure 附件与 `ApiHttpResponse` 返回结构。
2. **响应统一为 `ApiHttpResponse`**：`status_code` / `elapsed` / `body` / `raw_text`；业务信封由服务层
   或统一 helper 解析（`code == 0` 视为成功）。
3. **鉴权通过参数注入**：`access_token` 由登录 fixture 传入，不在客户端内读取全局变量。

## 约束（红线）

- 禁止在 `lib/` 写业务逻辑或业务线名称。
- 禁止用例层直接发 HTTP 请求（必须经过 `services → api`）。
- 禁止在代码或配置里硬编码真实域名 / 账号 / 密码 / token；示例统一使用 `demo` 与 `example.com`。
- 禁止在客户端子类里维护按 operation 的路由映射表；新增端点直接新增方法。

## 后果

- Demo 业务线可以用 4 个用例展示「接口层 / 服务层 / 断言层 / 数据驱动」的完整分层；
- 新业务线接入只需复制 `tests/biz/demo/` 目录并替换 `conf/env_settings.yaml` 与 `api/transport.py`。

## 相关

- [PROJECT_ARCHITECTURE.md](../PROJECT_ARCHITECTURE.md)
- [lib/http_transport.py](../../lib/http_transport.py)
