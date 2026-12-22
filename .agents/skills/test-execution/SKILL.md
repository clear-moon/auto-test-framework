---
name: test-execution
description: 执行 AUTO_TEST 的 API pytest 或 UI Playwright 用例，生成报告产物并按表格给出非通过项摘要（不自动打开报告）。非通过项（API 含 xfailed / skipped）默认只按跑次仓做表格摘要，深入根因须用户明确要求且仅限 failed / error。默认不改代码；排查确需 debug 时先征得同意。用户要求运行/执行/重跑用例、查看执行结果、有头观察，或 @ 引用 test_*.py / *.spec.ts 并要求执行时必须使用本技能；用户说「帮我测一下 / 验证一下 / 跑一遍」某个功能，即使没点名文件，或目标还没有对应 spec 时，也用本技能判定能不能跑、该不该停；test-case-writing 写完后的本轮改动文件也由本技能细则执行（经 test-case-reviewer 子代理）。先按目标路由到 API（Allure）或 UI（HTML 报告、耗时）细则。
---

# 测试用例执行与报告（API / UI）

实际执行指定的用例 → 落报告产物 → 用表格返回执行摘要。**非通过项**（API 为 failed / error / xfailed / skipped）都默认只按跑次仓做表格摘要；用户点名跑测时只有 **failed / error** 才询问是否深入。未获明确要求前禁止读源码仓库排查根因。`test-case-reviewer` 代跑不问是否深入，有界分类听该子代理。

报告不由本技能打开：API 报告落 `.artifacts/api/report/`，UI 报告落 `.artifacts/ui/playwright-runs/`，用户自行查看。本技能只保证产物落盘 + 给出绝对路径。

目标来源：

- 用户点名的文件 / nodeid / 目录 / `--grep`
- **`test-case-writing` 写完由其子代理 `test-case-reviewer` 代为执行**：仅本轮新增或修改的 `test_*.py` / `*.spec.ts`。只改了 Service / checks / pages 而用例文件未动时，按改动点各选 1 条代表用例（或本轮任务关注的用例）验证，不按 import 关系扩到全部调用方；用户明确要求验证回归面时才扩跑。禁止扩成整目录或全量。**代跑时命令 / 产物 / 摘要仍听本技能，但不要问「是否深入」、不要走深入排查**；有界分类（测试预期 / 数据预期 / 产品疑似）由审查子代理按其提示词完成，不在本技能展开。
- 写作用例的主 Agent 在写完后**不得自行充当执行方**；本技能的执行与报告仍由它委托的子代理按其细则完成。

先判定栈，**只读对应细则**，禁止混用另一栈的命令、产物路径或输出格式。

## 路由（必须先做）

| 判定 | 工作目录 | 读哪份细则 |
|------|----------|------------|
| `test_*.py`、pytest nodeid、`apps/api`、Allure | `apps/api`（其 `.venv`） | [references/api.md](references/api.md) |
| `*.spec.ts`、Playwright project、`--grep`、有头 | `apps/ui`（其 `node_modules`） | [references/ui.md](references/ui.md) |
| 只看最近一次 UI 报告、不重跑 | `apps/ui` | [references/ui.md](references/ui.md) |
| 同时点到两栈 | 拆成两次执行，分别出报告 | 各自细则 |

UI 只有一条执行路径：`npx playwright test`（或对应 npm script）按 spec 路径或 `--grep` 选目标，库能力用例与普通用例同一条命令。

用户要跑 UI 时，先看有没有对应 `*.spec.ts`（路径或 `--grep` 能选到）：

| 判定 | 做什么 |
|------|--------|
| 已有 spec | 读 [references/ui.md](references/ui.md)，实际执行 |
| 新功能 / 没有对应 spec | **停，不要硬跑**。告知改走只读探路（如 `playwright-cli`）或先走 `test-case-writing`；未获写用例指示前不得生成 `*.spec.ts` |
| 已有 spec，但用户要的是未覆盖的新产品交互 | 同样停，走探路，不要把现有相近 spec 当覆盖 |

不要一上来开浏览器探路代替跑现有用例。已有 spec 点不动时：先按本技能跑出报告；用户再要求探路时，才只探卡住的那一个控件。

目标无法判断时先问，不要默认 pytest 或默认 Playwright。

## 共享硬约束

1. **必须实际运行**（仅查看历史 UI 结果、或判定为无对应 spec / 新产品交互除外），不能只读源码推测。无 spec 时停，不要硬跑空目录。
2. **默认不改代码**：执行、开报告、只读排查时不得擅自改源码、测试、配置或脚本。
3. **排查写代码须先征得同意**：说明改什么、为什么、是否临时 debug；未获明确同意前禁止落盘。
4. **正式修复不在默许范围**：「同意 debug」≠「同意修复」。
5. **非通过先摘要、深入须授权**（仅用户点名跑测）：xfailed / skipped 都不触发深入排查。两栈默认**用表格**列出非通过项（API 逐条禁止合并；UI 可按库合并，不同现象不得收成一句）；**只有 failed / error 才问用户要不要深入**。未获「排查根因 / 深入排查」等明确要求前，禁止读业务实现、配置、数据源。`test-case-reviewer` 代跑不走本条「是否深入」：有界分类听审查子代理，允许它按提示词读 Service / 数据口径 / 抽样；产品仓与产品 bug 定论仍禁止。
   - **API**：有任一非通过项（failed / error / xfailed / skipped）就出摘要。主证据是 `python -m warehouse --json failures --latest` 的 stdout，摘要按固定表列：`用例 | 参数档 | 失败原因（message 首行）`，按 outcome 分表；每行一条，**禁止去重合并、禁止概括、禁止「同上」**。细则见 [references/api.md](references/api.md) Step 3。
   - **UI**：有任一非通过项（failed / error / skipped / xfail / flaky）就出摘要。主证据是 `summarize:e2e` stdout（及终端错误首行），按 output-format 的七列表。问题表「根因与建议」写尚未定因，不要自行归类产品 bug。细则见 [references/ui.md](references/ui.md) Step 3。
6. **中文输出**：专有名词（pytest、Allure、Playwright、trace）可保留英文。
7. **默认串行运行**：无论目标是一个文件、多个文件还是整个目录，都默认串行执行。只有用户明确要求「并行 / 多进程 / 提高并发」时才改用并行入口（API 用 `python -m runner`，UI 去掉 `--workers=1`）。禁止因「文件多、目录大、耗时长」自行切换并行。
8. API 命令只在 `apps/api` 执行；UI 命令只在 `apps/ui` 执行。根目录不提供 uv/npm workspace。
9. **UI 排查禁止整包读产物**：不得把 `results.json`、`trace.zip`、HTML 报告 data、video 读进上下文。耗时、失败摘要和 `api-failures.json` 压缩结果只读 `npm run summarize:e2e` 的 stdout，以及失败截图。用户明确要求看报告 / trace 时，才用 `show-report` / `show-trace` **后台**打开，禁止等待这些服务退出。细则见 [references/ui.md](references/ui.md)。
10. **不自动开报告**：API 侧不执行 `Invoke-Item` / `Start-Process` 打开 Allure HTML，UI 侧不执行 `npm run report:e2e`，除非用户当次明确要求「打开报告」。报告由用户自行查看；本技能只报告产物绝对路径。

## 读完细则之后

按该份细则跑命令、落报告产物（不自动打开报告）、做失败处理（两栈都先表格摘要；有 failed / error 再询问是否深入）和输出。不要预读另一栈的细则或输出模板。若 UI 判定为无对应 spec / 新产品交互，到此停，不要执行本节。
