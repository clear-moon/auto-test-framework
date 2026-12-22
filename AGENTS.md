# AUTO_TEST 仓规则（L0）

本仓同时包含 API 与 UI 两套自动化测试栈。进入具体栈前，先读该栈 L1 规则：

- API：`apps/api/docs/PROJECT_ARCHITECTURE.md`
- UI：`apps/ui/AGENTS.md`

架构说明见 [docs/architecture/README.md](docs/architecture/README.md)；各栈命令见 [README.md](README.md) 与各栈文档。

**开始任何非答疑类任务前，先定位该打开哪一份文档；按需打开，禁止跳层通读。**

## 目录与边界

| 路径 | 职责 |
| --- | --- |
| `apps/api/lib/` | API 基建层：配置、数据库 / ES 封装、HTTP 传输、预检、报告、跑次仓、日志与路径 |
| `apps/api/runner/` | 文件级分片并行运行器 |
| `apps/api/maker/` | OpenAPI 清洗与代码生成工具链 |
| `apps/api/warehouse/` | 跑次仓查询 CLI（实现位于 `lib/run_warehouse/`） |
| `apps/api/tests/biz/<biz>/` | 业务测试资产：配置、接口接入、服务层、用例 |
| `apps/api/tests/shared/` | 共享配置与共享 ES 数据源 |
| `apps/ui/tests/biz/<biz>/` | UI 业务测试资产：配置、页面对象、服务、fixture、用例 |
| `apps/ui/tests/shared/` | 共享组件、认证、筛选项矩阵、数据库冒烟与网络捕获能力 |
| `apps/ui/scripts/` | 跑次目录、报告摘要与报告打开脚本 |
| `apps/perf/` | Locust 性能测试演示（自带本地靶机） |
| `.agents/skills/` | Agent 技能唯一可编辑源（`.claude/skills/` 为生成镜像） |
| `tools/` | 跨栈工具脚本 |
| `docs/` | 跨栈文档与架构说明 |

强约束：

- 业务逻辑与业务用例只放在对应栈的 `tests/biz/`；`lib/` 等基建层不写业务代码。
- API 与 UI 不共享用例代码；共享的是仓库工具、技能与文档规范。
- 运行产物统一落到仓库根 `.artifacts/`，禁止散落。
- 禁止提交真实凭据、Cookie、Token、内网地址与个人敏感信息；示例数据一律使用合成值。

## 测试范围

- 默认只跑用户指定的用例；不要自行跑全量。
- 改完用例只重跑改动文件；改了共享方法 / 校验 / 服务层也不自动扩到全部调用方。
- 跑测流程见 `.agents/skills/test-execution/`。

## 写用例（强制）

**生成或修改任何用例（`test_*.py` / `*.spec.ts`）必须先走 [test-case-writing](.agents/skills/test-case-writing/SKILL.md) 技能**，由它路由到对应栈细则，再落笔。

- 本规则优先于一切「我已经知道怎么写」的判断；不因熟悉、改动小或只加一个文件而跳过。
- 禁止绕过技能直接照临近用例或参考文档手写；技能承载必读顺序、缺料停法、覆盖清单确认与门禁。
- 技能要求先出覆盖清单 / 复用分析表等确认的，照做；用户已明确授权本次范围时也要出。
- 写完必须调度 `test-case-reviewer` 子代理做分层合规检查、运行本轮改动文件并做有界分类，由它给出 PASS / REJECT；主 Agent 不得写完自己跑、自己宣称通过。

## 用例文件头

用例必须包含「测试目标」「测试步骤」，禁止写「测试场景」；有补充写「测试备注」，无则不写。

- API 写法见 `apps/api/docs/PROJECT_ARCHITECTURE.md` 与 `.agents/skills/test-case-writing/references/api.md`。
- UI 写法见 `.agents/skills/test-case-writing/references/ui.md`「文件头」。

## 运行目录与产物

- API 命令在 `apps/api` 下用其 `.venv` 执行；UI 命令在 `apps/ui` 下用其 `node_modules` 执行；根目录不是 workspace。
- 报告、日志、临时产物只落仓库根 `.artifacts/`；证据路径只给绝对路径或仓内相对路径，不整包读入上下文。

## 技能源

`.agents/skills/` 是唯一可编辑源，`.claude/skills/` 是生成镜像。改源后同步并校验：

```powershell
python tools/sync_skills.py --write
python tools/sync_skills.py --check
```

文档链接与知识校验：

```powershell
python tools/check_knowledge.py
```
