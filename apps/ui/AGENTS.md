# UI 栈规则（L1）

进 `apps/ui` 才读本页。仓规则见根 [AGENTS.md](../../AGENTS.md)。
分层详单见 [playwright-layer-boundaries-guide.md](docs/playwright-layer-boundaries-guide.md)；
定位约定见 [antd-locator-conventions.md](docs/antd-locator-conventions.md)；跑测脚本见 [package.json](package.json)。

## 调用链

```text
testcases/   → 只调 services（经 fixture）；禁止 pages / components / locator
services/    → 业务编排
pages/       → Page Object，只被 services / setup 调用
components/  → 跨业务放 tests/shared/components/
fixtures/    → 注入 service
setup/       → 登录态前置，允许直连 page
```

调用链：`testcases → services → pages/components`。

用例 `*.spec.ts`，setup `*.setup.ts`。

## 环境与依赖

- `TEST_ENV`：`local` / `test` / `prod`，默认 `local`；配置在各 biz `config/environments.ts`。
  Demo 线 `local` 走本地 mock 服务（`127.0.0.1:4173`），`test` / `prod` 为占位示例。
- 登录态：`npm run auth:demo` → `playwright/.auth/demo.json`（已忽略，仅合成假账号）。
- 跑测：`npx playwright test tests/biz/demo`（默认无头 chromium；`npm run test:e2e:headed` 可观察）；
  收尾 `npm run summarize:e2e`、`npm run report:e2e`。
- 使用 npm，加依赖 `npm install <package>`；`package-lock.json` 必须提交。

## 易错点

- **用例位置**：只放 `tests/biz/<biz>/testcases/`；登录态放 `setup/`。
- **分层**：执行期只经 fixture 调 service；services 禁止注册 `test()` / `describe()`。
- **字段清单**：只放在 `tests/shared/filter-matrix/catalog/`。
- **本地演示站**：`mock-app/server.mjs` 由 playwright `webServer` 自动启动，端口 `127.0.0.1:4173`；
  合成账号见 `tests/biz/demo/data/accounts.ts`（非真实账号）。
- **真实项目接入**：在 `tests/biz/<biz>/config/environments.ts` 配置各环境 `baseURL` 与账号，
  禁止把真实凭据提交进仓库（`playwright/.auth/` 已忽略）。
