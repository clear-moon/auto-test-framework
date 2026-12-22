# UI 测试用例执行与报告

入口路由后执行本节，不要改读 API 细则。命令在 `apps/ui`。共享约束听入口；对话听 [output-format.md](output-format.md)。代跑不问深入、不走深入排查。

### Step 1：运行

- 无对应 spec / 新产品交互：停（入口）。
- 顺序不得颠倒：`playwright test` → summarize。**不要执行 `npm run report:e2e`**（那是打开报告，本技能不自动打开；用户当次明确要求「打开报告」时才跑）。

```powershell
cd apps/ui
$timer = [System.Diagnostics.Stopwatch]::StartNew()
npx playwright test "<target>" --project=<biz>-chromium --workers=1 --headed
$exitCode = $LASTEXITCODE
$timer.Stop()
node scripts/summarize-playwright-run.mjs --elapsed-ms $timer.ElapsedMilliseconds --exit-code $exitCode
```

- `<target>`：spec / 目录；或省略改 `--grep`。
- 只给库名或 profile id 时读 `tests/biz/<biz>/data/profiles/` 或 `tests/shared/filter-matrix/catalog/`，再用路径或 `--grep "@db-<id>"`。
- 不要改 UA / viewport / `--trace` / `playwright.config.ts`。
- 默认加 `--headed`（覆盖 CI=true 时 config 的 headless）。仅用户明确要求无头时改 `--headless`；`--retries N`、`$env:TEST_ENV='<env>';` 仅用户指定时加；未指定环境=`local`（以 `playwright.config.ts` 默认值为准）。
- 墙钟只用 Stopwatch。
- **1B 并行**：仅用户说「并行 / 提高并发」时去掉 `--workers=1`（走配置 `workers`）。
- **1C 只看历史**：不跑 test。`node scripts/summarize-playwright-run.mjs [--run-dir "<跑次>"]`；省略 `--run-dir` 读 `latest.txt`；没有最近跑次就停。

### Step 2：报告

- 只读 summarize stdout。
- 禁止读 `results.json`、`run-details.md` 正文、`trace.zip`、HTML。
- **不执行 `npm run report:e2e`**；报告目录与 `index.html` 绝对路径在产物块给出，用户自行打开。用户当次明确要求打开时，才用 `Start-Process` 或 `npm run report:e2e`。
- 不要手写 `run-details.md`。
- 收尾失败 ≠ 用例失败。
- 单独开 trace：`Start-Process npx -ArgumentList @('playwright','show-trace',"<zip>")`，禁止等退出。
- flaky 单独计数，不并入 passed。

### Step 3：摘要

- 主证据：summarize stdout。
- `stats` 取计数。
- `failures[]` 取 failed/flaky 的 `error` 首行、`apiFailures`、`issues`、附件。
- `cases[]` 补 skip/xfail。
- 全通过：`failures` 空且 skipped=0 且无 xfail，只报计数。
- failed/error 进问题表（抄 stdout；分类 `待确认`；根因尚未定因）。
- flaky/skip/xfail 列标题+原因首行，不问深入、不定缺陷。
- 按库可合并，不同 `error` 首行必须分开。
- 汇总脚本挂了才回退终端，并注明。
- 本步不读业务仓、不翻截图定因。

### Step 4：输出

- 按 output-format 三块输出；不要「根因排查」块。
- 全通过：问题写「无」。
- 有 failed/error：七列表，表后问是否深入（代跑不问）。
- 只有 skip/xfail/flaky：条目列出，不画表、不问。
- 产物绝对路径必含 `run-details.md`；明细不粘贴正文。

### Step 5：深入（须明确要求）

- 仅 failed/error。
- 证据顺序：`failures[]` → 终端 → stdout 给出的失败截图。
- 报告 / trace / video 只给路径。
- 不够写「证据不足」。禁止 Read `results.json`。
- 只读可定因则改问题表分类与根因（词听 output-format）。
- 改文件先问；同意 debug ≠ 同意修复。
