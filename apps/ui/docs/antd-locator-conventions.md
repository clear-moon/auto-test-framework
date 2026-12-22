# antd 组件定位约定（Demo 页面验证）

来源：常见 antd 表格 / 表单实操沉淀，编写 UI 自动化或驱动浏览器排查时直接套用。

## 1. 表格 measurement 隐藏行

- antd Table（固定列/scroll 场景）`tbody` **首行是 aria-hidden 的 measurement 行**，`innerText` 为空、`cells` 无内容。
- 约定：按行断言前先过滤空行（`.filter(r => r.innerText.trim())`）或固定从 `rows[1]` 起算；「行数=20」这类断言要按过滤后计数，否则恒差 1。
- 页面可能存在多个 `<table>`（表头表与主体表分离），用「`tbody tr` 数 > 1 的那个」定位主体表更稳。

## 2. 列排序 caret 被容器拦截

- 直接点 `.anticon-caret-up/down` 会报 `<div class="ant-table-column-sorters">… intercepts pointer events` 超时。
- 约定：二选一——点 `.ant-table-column-sorters` 容器（默认循环：升 → 降 → 取消，要降序点两下）；或 caret 图标 `click({ force: true })`。
- 排序是否生效优先用**网络层断言**：列表接口 `.../list/records` POST body 携带 `sort: { field, asc: true|false }`；再用首列/目标列数值单调性复核。

## 3. 关键词输入框是 ant-select combobox

- 关键词/筛选项输入框常**没有 placeholder 属性**（快照里的提示文字是兄弟节点），`getByPlaceholder` 定位不到。
- 约定：用 `.ant-select-selection-search-input` 按页面字段顺序 `nth(i)` 定位（如 0=关键词、1=分类、2=状态、3=负责人），或先点 label 再取 `.ant-select-focused input`。
- **提交时机**：`fill()` 后文本处于待提交态，必须**点击他处触发 blur**（如直接点「搜索」按钮）才会生成检索条件；按 `Escape` 会清空输入导致条件未生效。

## 4. 计数读取

- 页面计数（头部「N 条」、Tab「查询结果 (N)」）在 `document.body.innerText` 用正则提取最稳，locator 文本匹配易因全角逗号/换行失败。

## 5. 已知非缺陷噪音

- 接入真实站点时，首屏可能固定出现与功能无关的 console error；冒烟断言「无 console error」前先确认并排除已知噪音。Demo 本地站点不应有固定噪音。
