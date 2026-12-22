---
name: test-case-writing
description: >-
  编写或修改 AUTO_TEST 的 API（pytest / test_*.py）与 UI（Playwright / *.spec.ts）自动化用例。
  用户提出写用例、补 spec、改测试、修订既有用例时必须走本技能；先按目标路由到 API 或 UI 细则再落笔。
  脑图用 testcase-mindmap-writing；只跑测用 test-execution。
---

# 自动化用例编写（API / UI）

本仓写 / 改自动化用例的入口。本页只负责**强制触发、栈路由、复用批准、交付审查**；写作用流、读材料顺序、覆盖清单与落笔写法听对应栈细则。目录形态听 `apps/api/docs/PROJECT_ARCHITECTURE.md` 与 `apps/ui/AGENTS.md`。API 的场景设计只服务 pytest；UI 测什么听脑图或需求资料，不要另写「基于脑图的用例规则」。本页不复述。

判定栈之后按其细则执行，不要在本页另走一套步骤。

## Quick Start

```
- [ ] 判定栈，只打开对应细则
- [ ] 按该栈阅读规则读材料（缺料即停）
- [ ] 覆盖清单（该栈要求时）→ 复用分析表 → 等确认
- [ ] 落笔
- [ ] 调度 test-case-reviewer；主 Agent 不得自跑自判
```

不适用：脑图 → `testcase-mindmap-writing`；只跑 / 看报告 → `test-execution`。

## Instructions

### 强制

| 要求 | 具体 |
| --- | --- |
| 必须经本技能 | 生成或修改任何 `test_*.py` / `*.spec.ts`，先由本页路由到对应栈细则，再落笔 |
| 禁止绕过 | 不得直接照参考文档、场景设计或临近用例手写；也不得以「改动小 / 只有一个文件 / 已经很熟」为由跳过 |
| 只读一栈 | 判定栈后**只打开对应细则**；禁止把另一栈的命令、分层或用例参考套过来 |
| 写完必审 | 必须调度 `test-case-reviewer` 子代理审查（分层 + 跑测 + 有界分类）；**主 Agent 不得自跑自判**；跑红后按「交付审查」自动修测试侧 / 数据侧，产品疑似停手 |

本技能承载路由、缺料停法、复用分析表与审查门禁；读材料顺序、覆盖清单与落笔写法听对应细则。绕过必然漏步。仓级规则见根 `AGENTS.md`「写用例（强制）」。

### 路由（必须先做）

按用户点名的文件、目录或口令判断。缺 `biz_key` 就问，不脑补业务线。

| 判定 | 读哪份细则 |
| --- | --- |
| `test_*.py`、`apps/api`、pytest、Service / `check_*`、generated | [references/api.md](references/api.md) |
| `*.spec.ts`、`apps/ui`、Playwright、Page Object、共享引擎 | [references/ui.md](references/ui.md)（测什么听脑图/需求，不套 API 场景设计） |
| 同时点到两栈 | 按文件拆开，分别读对应细则，不要合成一套实现 |

读完细则之后：按其写作用流读材料、出覆盖清单（若该栈要求）、落笔。落笔前的复用分析表听「复用分析表」；写完审查听「交付审查」。

### 复用分析表（落笔前必出）

把场景拆成有序原子步骤，逐条判定复用。**先把表发给用户确认，再写代码**；表只写计划，不写代码。各栈填「已有实现」时用该栈对象（API 的 `check_*` / Service，UI 的 page / 共享引擎），本表不枚举。

| 步骤 | 复用判断 | 已有实现 | 决策 |
| --- | --- | --- | --- |
| {业务动作} | 复用 / 扩展 / 新建 / ⚠️ 修改 | {栈内已有方法或对象；无则写「无」} | {复用 / 新增方法 / 留用例内 / 待批准} |

#### 标记含义

| 标记 | 含义 | 处理 |
| --- | --- | --- |
| 复用 | 现有实现完全覆盖 | 直接调 |
| 扩展 | 在现有文件新增方法，不改已有方法 | 直接写 |
| 新建 | 需要新文件或新 Service | 直接写 |
| ⚠️ 修改 | 需要改已有方法签名或行为 | **必须逐项批准**；批准记 `approved_modifications`，拒绝记 `rejected_modifications` |

#### 硬性约束

- `rejected_modifications` 与两份清单都没有的已有方法，**一律禁止修改**；只能新增带后缀的方法、新增独立方法或新建测试文件替代。
- 复用分析表与覆盖清单**都要出**（该栈要求覆盖清单时）；分工不同：覆盖清单回答「测哪些文件」，复用表回答「每一步调谁、改不改已有方法」。

### 交付审查

#### 审查范围

只含**本轮改动的用例文件**：新增或修改的 `test_*.py` / `*.spec.ts`。只改了 Service / page / check 时，按改动点各选 1 条能覆盖该路径的已有用例。**禁止扩成整目录或全量。**

用户明确说不跑 → 只跳过运行，静态检查仍做。改了共享配置或登记文件时，先跑对应校验命令。

#### 调度

```text
Task:
  subagent_type: generalPurpose
  先读 .agents/skills/test-case-writing/agents/test-case-reviewer.md
  prompt 必须带：
    - 栈：API / UI
    - 目标文件：本轮新增或修改的完整路径
    - 轮次：第 N 次；是否首轮
    - 改动面：只改用例 / 也改了 Service
    - approved_modifications / rejected_modifications
  子代理必须按 agents/test-case-reviewer.md 做有界分类，不要问是否深入、不要走 test-execution 深入排查
```

#### 收到报告之后

按审查报告的**有界分类**处置，不要把所有运行失败都当成「再改一版用例」。各栈允许改哪些测试侧字段，听对应细则「审查返修口径」。

| 结论 | 主 Agent 动作 |
| --- | --- |
| PASS | 报告成功（文件、通过数、耗时），结束 |
| REJECT 分层违规 | 按整改清单改 → 立刻再调度，**不计入** 3 轮 |
| REJECT 测试预期 | **自动修**测试侧实现（只按清单改）；禁止把期望改成实际值。retry += 1；≤ 3 轮再调度 |
| REJECT 数据预期 | **自动改成 skip 或换 live seed**；禁止改断言迁就空结果。retry += 1；≤ 3 轮再调度 |
| REJECT 产品疑似 | **停手**，把证据交给用户，问要不要走 `test-execution` 深入排查。禁止改期望、禁止再进返修 |
| 混有多档 | 只修测试预期与数据预期再调度；清单里的产品疑似条目不动。再审若只剩产品疑似 → 转停手 |
| 证据不足 | 按该栈细则补证后**再调度**（prompt 带上查询结果），**不计入** 3 轮；不要猜成产品或 skip |

#### 硬性约束

| 约束 | 说明 |
| --- | --- |
| 禁止自跑自判 | 写完不得自己跑、自己宣称通过；跑测命令、报告路径、摘要格式仍听 `test-execution`，本技能不复述 |
| 禁止重复策略 | 第 2 轮起必须先读报告「失败历史」；分类驱动换策略，不得同一 path 改两轮 |
| 3 轮上限 | 只计测试预期 / 数据预期。仍未过就停，向用户交：最终报告、三轮各改了什么、各轮类别。产品疑似不消耗这 3 轮 |
| 禁止假绿修法 | 不得把期望改成实际值；不得未核查询就把失败改 skip；该栈细则标明的必测负面不得 skip |
| ⚠️ 仍要批准 | 自动修若要改已有方法签名或行为，只能动 `approved_modifications` 里的项；否则新增带后缀方法 |
| 只跑不写 | 用户只是让「跑一下 / 重跑 / 看报告」→ 走 `test-execution`，不进本技能的返修环，也不做有界分类自动修 |
| 报告落盘 | `.artifacts/review/current-review.md`（每轮覆盖写）；`.artifacts/` 已整体 gitignore |

#### 没有 Task 工具时

**不许假装已审查。** 明确告诉用户「无法调度审查子代理」，再按 `agents/test-case-reviewer.md` 的 Phase A 清单逐条自检、把结果贴出来，并注明这是降级自检而非独立审查。

### 两栈公共

| # | 规则 |
| --- | --- |
| 1 | 业务事实以仓库内 / 用户提供的业务资料为准，不要在技能或 `apps/api` / `apps/ui` 再抄一份 |
| 2 | 分层与调用链 API 听 `apps/api/docs/PROJECT_ARCHITECTURE.md`，UI 听 `apps/ui/AGENTS.md`。本页不复述禁令 |
| 3 | 文件头听根 `AGENTS.md`「用例文件头」；格式听对应栈细则。本页不复述必须 / 禁止项 |
| 4 | 结构、命名、厚薄：优先同目录临近用例；无临近则同模块已有用例或用户指定参照 |
| 5 | 不同业务线的目录、配置、URL 与数据不得混用 |
| 6 | API 与 UI 不共享用例代码。共享的是资料和本入口，不是同一套实现 |

审查 PASS 后不再重跑；用户之后再要求跑测，走 `test-execution`。

## Examples

**输入**：给 Demo 业务线条目列表补筛选用例 pytest。

**动作**：判定 API → 只读 [references/api.md](references/api.md) → 出覆盖清单 + 复用分析表 → 确认后落笔 `test_*.py` → 调度 `test-case-reviewer`。

**输入**：给 Demo 演示站首页写顶栏 spec。

**动作**：判定 UI → 只读 [references/ui.md](references/ui.md) → 确认脑图或需求 → 出覆盖清单（从脑图过滤）+ 复用分析表 → 确认后落笔 `*.spec.ts` → 调度 `test-case-reviewer`。不另写规则稿。

**输入**：同时改一个 `test_*.py` 和一个 `*.spec.ts`。

**动作**：拆成两次，分别读对应细则，不要合成一套实现。

## Additional Resources

- API 写作用流：[references/api.md](references/api.md)
- UI 写作用流：[references/ui.md](references/ui.md)
- 审查子代理提示词：[agents/test-case-reviewer.md](agents/test-case-reviewer.md)
