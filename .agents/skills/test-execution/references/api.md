# API 测试用例执行与 Allure 报告

由入口技能 `test-execution` 路由进入后执行本节，不要改读 UI 细则。命令在 `apps/api` 执行。

## 目标

在用户指定的 pytest 用例上**实际执行测试** → 落报告产物（生成 Allure 结果 / HTML，**不自动打开**）→ 用**表格**返回执行摘要。
**若有任一非通过项（failed / error / xfailed / skipped）**：默认只按 `warehouse --json failures --latest` **逐条列出**；仅当有 failed / error 时才问用户要不要深入。未获明确要求前**禁止**读业务实现或定根因。由 `test-case-reviewer` 代跑时：摘要仍听本节，**不要问是否深入、不要走 Step 5**；有界分类听审查子代理提示词。

## 硬性约束

1. **默认不改代码**：执行、开报告、只读排查时，**不得擅自修改**任何源码、测试、配置或脚本。
2. **排查写代码须先征得同意**：若只读证据不足以定因，**必须**先向用户说明要改什么、为什么、是否临时 debug，**征求同意后再写**；未获明确同意前禁止落盘改动。
3. **修 bug / 改产品逻辑不在默许范围**：即使用户同意「加 debug」，也不等于同意正式修复；正式修复须用户另行明确授权。
4. **必须实际运行 pytest**：不能仅凭阅读用例源码「推测」结果。
5. **非通过先摘要、深入须授权**（仅用户点名跑测）：不能只写「有失败」四个字；默认跑 `python -m warehouse --json failures --latest`，按 `items[].outcome` 分列每一条 nodeid 与 `message` 首行。**禁止去重、禁止按字段合并、禁止一两句概括。** 禁止为定因去读业务实现、配置或数据源。用户明确说「排查根因 / 深入排查」后再走 Step 5（仅针对 failed / error）。`test-case-reviewer` 代跑时不受本条「禁止读 Service / 数据」限制，分类范围听该提示词；仍禁止读产品仓、禁止走 Step 5。
6. **中文输出**：回复正文使用中文，专有名词（pytest、Allure、API 类名等）可保留英文。

## 执行前准备

1. 确认 API 应用根目录为 `apps/api`（含 `pytest.ini`、`.venv/`）。
2. **解析执行目标**：收集本次要跑的 pytest 目标（可组合多个）：
   - 用户点名：单个文件 `test_xxx.py`、nodeid、多个文件、目录、`-k "keyword"`
   - `test-case-reviewer` 子代理按 `test-case-writing` 调度执行：只收本轮新增或修改的 `test_*.py`；只改了 Service / checks / request 则按改动点各选 1 条能覆盖该路径的已有 `test_*.py`（或本轮关注的用例），不按 import 关系扩到全部调用方。文件级，不要改成目录或全量
3. 若用户指定环境，追加 `--env=local|test|...`；未指定则沿用 `pytest.ini` 默认（Demo 为 `--env=local`）。

## 执行流程

### Step 1：运行 pytest

#### 1A. 串行模式（默认，任何目标都走这里：单文件 / 多文件 / 目录 / nodeid）

**PowerShell：**

```powershell
cd apps/api
uv run pytest <目标1> <目标2> ... -v --tb=short
```

（已激活 `.venv` 时可直接 `python -m pytest ...`。）

pytest 执行完成后，框架会自动写入 Allure 原始结果到 `.artifacts/api/report/allure/allure-results/`。

**环境预检（自动，无需额外命令）**：收集完成后、执行前，`lib/preflight/` 会按本次命中的 biz 检查配置 / HTTP / ES / MySQL。预检不通过时 pytest 退出码为 **2**、用例一条都不执行、跑次仓无记录。此时：

- 直接按预检报告的类别码（`CONFIG_MISSING` / `HTTP_UNREACHABLE` / `ES_UNREACHABLE` / `MYSQL_UNREACHABLE`）给用户结论，**不要**当成用例失败去查 `warehouse --json failures`（不会有记录）。
- 不进 Step 5；这类不是产品缺陷。
- 只有用户明确说「环境没问题，跳过预检再跑」时才加 `--skip-preflight`；未获指示不得自行加上跳过。

#### 1B. 并行模式（仅用户明确要求并行时使用）

**触发条件**：用户明确说「并行 / 多进程 / 用 runner 跑 / 提高并发」。**目录大、文件多、耗时长都不是并行理由**，默认一律走 1A。

使用项目内置的 `runner` 模块（文件级分片，不依赖 pytest-xdist）：

```powershell
cd apps/api
uv run python -m runner --path <目录路径> [-n 4] [-- <pytest args>]
```

- `-n` 默认值为 **4**（4 分片），可省略让 runner 使用默认值；**不要**擅自改为其他数值。用户明确指定时，`-n` 即实际进程数。
- runner 会自动：发现目录下全部 `test_*.py` → 按并行用例数 LPT 分片（`serial` 标记用例不进分片）→ 多进程执行 → 串行尾段 → 汇总退出码 → 生成 Allure 报告。
- **两阶段**：`serial` 标记用例（登录/注销、写操作等）在并行段结束后单进程串行执行，复用同一份预登录与跑次仓 run，结果自动并入报告 / 跑次仓；目标不含 serial 用例时尾段自动跳过。
- runner 主进程在分片前先做环境预检（同 1A 口径），不通过直接 `exit 2`，一条用例都不跑；分片命令自动带 `--skip-preflight`，不会重复探活。
- 各分片 Allure 结果：`.artifacts/api/report/allure/parallel-results/gw*/`；串行尾段：`.../parallel-results/serial/`
- 各分片控制台日志：`.artifacts/api/logs/parallel/gw*.console.log`；串行尾段：`.../parallel/serial.console.log`
- runner 已内置 `allure generate` 与 `allure agent inspect`，无需再手动调用。
- **不自动打开报告**：并行跑完也不执行任何「打开报告」命令；只有用户当次明确要求时才用 `powershell.exe -Command "Start-Process '<报告路径>'"`。

### Step 2：落报告产物（不打开）

pytest 执行完成后**必须先清理输出目录**（`allure generate` 不会删除旧产物；残留的多文件报告会导致 `index.html` 仍是壳页面，`file://` 打开时出现 CORS 白屏），再执行 `allure generate` 生成报告产物，随后对同一份结果做 `allure agent inspect`（`--report off`，不要覆盖人看的 HTML）。**禁止**改成 `allure agent -- pytest ...`。若 `allure/` 下看到其他 `*-results` 目录，那是历史产物，不要据此推断有并发跑次，也不要另建新结果目录或删除它们，按本细则路径执行即可。

**不要执行 `Invoke-Item` / `Start-Process` 打开 HTML**：报告产在 `.artifacts/api/report/`，用户自行查看；只有用户当次明确说「打开报告 / 打开 Allure」时才额外打开。

并行 runner 已内置 generate + inspect，仅走 1B 时本步不需要再执行命令。

**PowerShell（默认串行）：**

```powershell
Remove-Item -Recurse -Force ..\..\.artifacts\api\report\allure\allure-report -ErrorAction SilentlyContinue
allure generate ../../.artifacts/api/report/allure/allure-results --config ./allurerc.json
allure agent inspect ../../.artifacts/api/report/allure/allure-results --output ../../.artifacts/api/report/allure/agent-output --report off
```

### Step 3：非通过项摘要（存在任一非通过结果即触发）

pytest / runner 退出后**必须**查跑次仓（与是否生成 HTML 报告无关）：

```powershell
uv run python -m warehouse --json failures --latest
```

这份 stdout 是非通过摘要的**唯一主证据**（对齐 UI 的 `summarize:e2e`）。不要解析 pytest 终端 ANSI，不要点 Allure HTML，不要读 `allure-results` 下的 `*-result.json`。

`summary` 给出 `tests` / `passed` / `failed` / `error` / `xfailed` / `skipped`；`items[]` 是全部非通过项（`failed` / `error` / `xfailed` / `skipped`）。`items` 为空才算全通过，此时本步只取计数，不列清单。

有任一 `items[]` 时按 `outcome` 分列，**逐条**写成表格行：每个 outcome 一张表，列为 `用例 | 参数档 | 失败原因（message 首行）`。

- `failed` / `error`：原因取 `message` 第一行（通常是 `AssertionError: ...`）。
- `xfailed`：用例名 + 预期失败原因，不判断是否「本该通过」。
- `skipped`：用例名 + skip reason 首行。

表格列口径：

| 列 | 取法 |
| --- | --- |
| 用例 | `nodeid` 去掉 `tests/biz/<biz>/testcases/` 前缀与 `::Test...` 类名，保留 `文件名::方法名`；参数化用例不留 `[...]` |
| 参数档 | `nodeid` 末尾 `[...]` 的中文参数（Unicode 转义先还原成中文）；无参数写 `-` |
| 失败原因 | `message` 首行的断言 / 异常首句，压成一行，超长截断在 120 字内 |

硬规则：

1. `items[]` 有几条就列几行，禁止按字段 / 断言类型去重合并。即使多行「失败原因」完全相同，也要各自完整写出，禁止用「同上」「略」「同前」代替。
2. 行序保持 `items[]` 原序，不重排、不按原因聚类。
3. 不要再写「错在哪一类断言」这种概括句；不要写「用例过期 / 产品 bug / Service 映射错」这类根因定论。
4. `xfailed` / `skipped` 只做事实陈述，不追问、不推断是缺陷。
5. 表格单元格内换行用 `<br>`，内容中的 `|` 转义为 `\|`。
6. 命令失败（无跑次、退出码 2）时才允许回退到本次 pytest 终端的 `FAILED` / `XFAIL` / `SKIPPED` 行，并在摘要里说明「跑次仓无记录，改从终端摘」。

本步**禁止**：

- 读业务实现或产品仓
- 读 Service、枚举、需求文档做对照
- 查外部数据源
- 为定因定向翻失败用例源码
- 加 debug 或改任何文件
- 把 Allure HTML / `allure-results` 整包读进上下文

**注意**：本步触发范围比 Step 5 宽。`xfailed` / `skipped` 触发本步摘要，但**不**触发 Step 5 深入根因排查，也不进入「是否深入」询问。

### Step 4：返回结果

向用户输出**执行摘要（表格）**；存在任一非通过项时追加**非通过项表格**。仅当有 `failed` / `error` 且是用户点名跑测时，才追加「是否深入排查」询问。`test-case-reviewer` 代跑不问。本轮**不要**输出「根因排查」块。

1. **执行结果表**：一行或两行小表，含环境、范围（文件 / 用例数）、通过 / 失败 / 错误 / 预期失败 / 跳过、耗时：

```markdown
| 环境 | 范围 | 通过 | 失败 | 错误 | 预期失败 | 跳过 | 耗时 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| local | demo/登录 1 文件 | 4 | 0 | 0 | 0 | 0 | 1.8s |
```

2. **非通过项表**（`items` 非空时）：按 `failed` / `error` / `xfailed` / `skipped` 分表，列固定 `用例 | 参数档 | 失败原因`，逐条填，禁止合并。全通过时本块写「无」。
3. **是否深入**：仅当有 `failed` / `error` 且本次是用户点名跑测时用一句话询问；`test-case-reviewer` 代跑不问，转其有界分类。只有 xfailed / skipped 时不问，直接给产物路径收尾；未获明确同意前停在这里。
4. **产物路径**（全部写绝对路径，不打开）：
   - 报告归档（若启用）：`.artifacts/api/report/history/<时间戳>_<run_id前8位>/`
   - Allure 结果目录：`.artifacts/api/report/allure/allure-results/`
   - Allure HTML：`.artifacts/api/report/allure/allure-report/index.html`
   - Agent Mode 产物：`.artifacts/api/report/allure/agent-output/`
   - 其他产物：`.artifacts/api/logs/debug.log`

**输出示例（环境预检未通过，用例未执行）：**

```markdown
| 环境 | 预检 | 中止用例 | 失败类别 |
| --- | --- | ---: | --- |
| test | 未通过 | 12 | HTTP_UNREACHABLE |

| 项目 | 层 | 目标 | 结论 |
| --- | --- | --- | --- |
| demo | HTTP | `api_base_url` | ConnectionRefused |

以上为环境预检结论，用例未执行、跑次仓无记录。处置：检查实际前置服务地址与连通性。需要继续查环境吗？
```

**输出示例（全通过）：**

```markdown
| 环境 | 范围 | 通过 | 失败 | 错误 | 预期失败 | 跳过 | 耗时 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| local | demo/登录 1 文件 | 4 | 0 | 0 | 0 | 0 | 1.8s |

非通过项：无
```

> - Allure 结果目录：`.artifacts/api/report/allure/allure-results/`
> - Allure HTML：`.artifacts/api/report/allure/allure-report/index.html`
> - 详细日志：`.artifacts/api/logs/debug.log`

**输出示例（有失败，默认停在摘要）：**

```markdown
| 环境 | 范围 | 通过 | 失败 | 错误 | 预期失败 | 跳过 | 耗时 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| local | demo/条目 1 文件 | 2 | 1 | 0 | 0 | 0 | 2.4s |

失败：

| 用例 | 参数档 | 失败原因 |
| --- | --- | --- |
| `test_list_filter.py::test_filter_by_status` | `active` | AssertionError: 期望 total=2，实际=1 |
```

> 以上逐条抄自跑次仓，尚未对业务实现或测试资产做根因排查。需要我继续深入排查吗？
>
> - Allure 结果目录：`.artifacts/api/report/allure/allure-results/`
> - Allure HTML：`.artifacts/api/report/allure/allure-report/index.html`
> - 详细日志：`.artifacts/api/logs/debug.log`

**输出示例（只有 xfailed / skipped，不给深入询问）：**

```markdown
| 环境 | 范围 | 通过 | 失败 | 错误 | 预期失败 | 跳过 | 耗时 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| local | demo/条目 2 文件 | 3 | 0 | 0 | 1 | 1 | 3.1s |

预期失败（xfailed）：

| 用例 | 参数档 | 失败原因 |
| --- | --- | --- |
| `test_list_filter.py::test_filter_by_status` | `archived` | xfail: 示例预期失败 |

跳过：

| 用例 | 参数档 | 失败原因 |
| --- | --- | --- |
| `test_export_parametrize.py::test_export_unsupported` | `xml` | skipped: 不支持该导出格式 |
```

### Step 5：深入根因排查（仅当用户明确要求）

触发语须明确，例如「排查根因」「深入排查」「继续查」。只说「看一下报告 / 知道了」不算授权。本步只针对 `failed` / `error`；`xfailed` / `skipped` 已有 Step 3 摘要，仍不排查。

#### 5.1 收集失败证据（默认只读）

1. 先用 Step 3 的 `items[]`（`message` 最多约 2000 字）锁定 failed/error 条目。
2. `message` 不够时，先查 Agent Mode（不要点 HTML、不要整包读 `index.md` / `allure-results`）：
   ```powershell
   allure agent query --from ../../.artifacts/api/report/allure/agent-output tests --status failed --status broken
   ```
   需要某条的步骤 / 附件时，再按 query 给出的路径读对应小文件。
3. 仍不够再从本次 pytest 终端补完整 `AssertionError` 正文（含期望/实际、缺失/多余、对拍表）。
4. 必要时定向读失败用例、对应 Service、枚举/字段映射、断言辅助、日志与 Allure 附件。

#### 5.2 对照排查（按失败类型选读）

| 失败表象 | 优先核对 |
|----------|----------|
| 选项 / 枚举完整性（期望≠实际） | 用例期望来源（枚举 / 需求规范 / 动态数据桶）vs 接口实际返回 |
| 选项排序 | 固定顺序 vs count 降序 / 固定末尾等排序约定是否与服务端一致 |
| API ↔ 数据源 count 对拍 | 字段 path、筛选是否生效、查询键是否与响应字段同名、同字段筛选后 count 语义 |
| HTTP / 信封 / 超时 | 环境、登录态、接口 path、响应 `code` / `message` |
| 脏值 / 测试数据问题 | 数据源测试数据质量；服务端是否透传未知桶 |

常见根因归类（输出时用，可多选）：

1. **用例期望过期**：枚举 / 需求规范与线上服务端常量或实际文案不一致
2. **测试资产 bug**：查询键映射错误、数据路径错误、筛选未真正打到请求
3. **环境 / 数据问题**：脏数据、索引未就绪、环境配置偏差
4. **产品 / 接口行为**：实现与需求文档不一致，或未知值透传等设计行为
5. **证据不足**：标明缺什么（如无 live mapping），不臆断

#### 5.3 需要写代码时的同意流程

优先只读定因。若必须加 debug 打印、临时断言、探测脚本、或任何文件改动才能继续：

1. **先停手**，向用户反馈：
   - 当前已确认的现象与卡点
   - 计划改动的文件/范围（尽量小）
   - 目的（例如：打印实际请求体、临时探测数据字段）
   - 是否为临时 debug（排查完是否建议还原）
2. **等待用户明确同意**（如「可以」「同意加 debug」）；含糊默认话术不算同意。
3. 获准后仅做**约定范围内**的改动；排查结束后在结果中说明改了什么；若为临时 debug，提醒用户是否还原（还原也须用户同意或用户自行处理）。
4. **正式修复**（改枚举、改 Service 逻辑、改用例期望等）不因「同意 debug」自动授权，须用户另行明确说修。

#### 5.4 排查边界

- 默认可读：日志、Allure HTML、Agent Mode query 产物、用例与 Service、需求文档、（若工作区有）服务端常量。禁止整包读 `agent-output/index.md` 或 `allure-results`。
- 默认可跑：只读命令、已有脚本；**不**擅自清数据、改索引、改环境配置。
- 无同意时：给出当前结论与「若继续排查需要何种改动」的请求，而不是偷偷改。

**输出示例（用户已要求深入，只读已定因）：**

> 根因排查：
> - **字段 A**：期望枚举与服务端常量不一致（用例/需求规范过期）→ 建议对齐后再跑
> - **字段 B**：查询请求键与响应字段不同名，筛选未生效 → 建议在 Service 增加映射（正式修复需另行授权）

**输出示例（用户已要求深入，需写代码才能继续）：**

> 根因排查（未完）：只读证据指向筛选可能未进请求，但现有日志看不到实际请求体。
>
> 继续排查需临时改动（征求同意）：
> - 文件：`apps/api/tests/biz/demo/services/item_service.py`
> - 改动：在组包后打一条 debug 日志打印请求参数
> - 性质：临时 debug，定因后可还原
>
> 是否同意加上这段 debug？定因后可还原。

## 常见场景

### 写完跑改动文件

由 `test-case-reviewer` 子代理按 `test-case-writing` 调度执行，或用户说「按改动文件跑」。

→ 只 pytest 本轮新增/修改的 `test_*.py`；只改 Service 时按改动点各选 1 条代表用例 → 落报告产物 →（有非通过项则表格摘要并询问）。不要改成目录或全量。

### 日常跑用例

用户：`@test_xxx.py 跑一下` / `执行用例` / `查看结果`

→ 运行 pytest → 清理 `allure-report` → `allure generate` + `agent inspect`（不打开）→ `warehouse --json failures --latest` 表格摘要；有 failed/error 再询问是否深入 → 返回结果表 + 产物路径。

### 多文件批量

用户：`@test_a.py @test_b.py 一起跑`

→ 一次 pytest 执行全部目标 → 落报告产物 →（有非通过项则表格摘要并询问）→ 返回结果表。

### 并行运行（目录级，仅用户明确要求并行）

用户：`@<目录> 跑一下，使用并行` / `并行执行 <目录>`

→ 使用 `python -m runner --path <目录>`（默认 4 分片）→ runner 自动生成报告（不打开）→（有非通过项则表格摘要并询问）→ 返回结果表 + 产物路径。

**默认不并行**：用户只说「@<目录> 跑一下 / 跑整个目录」时仍走 1A 串行 `pytest <目录>`，不得因为文件多自行改用 runner。

### 指定环境

→ 命令加 `--env=test`（或用户指定值）；结果摘要中体现环境信息。

### 按历史跑次复跑失败

用户：`把那次失败再跑一遍` / `warehouse rerun` / 指定历史 run_id

→ 先 `python -m warehouse runs --status failed --limit 20` 找 run_id，再 `python -m warehouse rerun <id>`（多个 id 为失败并集）。只复跑上一轮用 `pytest --lf --lfnf=none`。

### 用例失败（默认）

→ `warehouse --json failures --latest` 表格摘要（按 failed / error / xfailed / skipped 分表，列 `用例 | 参数档 | 失败原因`）+ 有 failed/error 时询问是否深入；不读业务实现，不定根因，不改代码。

### 用户明确要求深入排查（只读可定因）

→ 按 Step 5 给出根因结论；默认仍不改代码。

### 用户明确要求深入排查（需 debug / 改代码）

→ 先反馈计划改动并征求同意 → 获准后再改 → 继续排查并汇报；正式修复另议。

### 仅 xfailed / skipped / 全通过

→ 仍做非通过项表格（xfailed、skipped 各自分表）；不询问是否深入，也不做根因排查。全通过时摘要写「无」。

## 检查清单（输出前自检）

- [ ] pytest 已实际运行，非臆测
- [ ] 若预检未通过（退出码 2、跑次仓无记录）：按环境阻断输出结论，未查 `warehouse failures`、未当成产品缺陷
- [ ] 生成前已清理 `.artifacts/api/report/allure/allure-report/`
- [ ] 默认串行执行（`pytest`），未因目录大 / 文件多自行改用 `runner`；仅用户明确要求并行时才走 1B
- [ ] `allure generate` 命令已执行（仅 1B 并行时由 runner 完成）
- [ ] 串行已执行 `allure agent inspect ... --report off`（仅 1B 并行时由 runner 完成）
- [ ] **未自动打开报告**（无 `Invoke-Item` / `Start-Process` / `report:e2e`），仅在用户明确要求时才打开
- [ ] 返回了执行结果表（环境 / 范围 / 各态计数 / 耗时），非模板化长报告
- [ ] 返回了产物绝对路径
- [ ] 已执行 `python -m warehouse --json failures --latest`；非通过项表格逐条抄自 `items[]`，未去重合并、未概括
- [ ] 存在任一非通过项（failed / error / xfailed / skipped）时：已按 outcome 分表给出非通过项表格
- [ ] 仅在有 failed / error 时询问是否深入；未获要求前未读业务实现、未写根因块
- [ ] 仅当用户明确要求深入时，才做 Step 5 根因排查（或说明卡点并给出待同意的改动请求）
- [ ] 未获用户明确同意前，未擅自修改任何源码/测试/配置/脚本
- [ ] 若已改文件：改动在用户同意范围内，且结果中已说明改了什么
