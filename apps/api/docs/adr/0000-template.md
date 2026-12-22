# ADR 模板与编号规则

新决策记录复制文末模板，文件名 `NNNN-<slug>.md`（NNNN 递增，`0000` 被本模板占用）。
范本：[0001-demo-service-layer.md](./0001-demo-service-layer.md)。

规则：

- 只记**现行有效**的决策；历史方案一句话带过并指向 git 历史。
- 决策变了：改原 ADR 并在「状态」更新日期，或新开 ADR 让旧 ADR 指向它；禁止同一决策两处并存。
- ADR 是形态与红线的 SSOT；AGENTS / PROJECT_ARCHITECTURE 只留摘要 + 链回本页族。

---

## ADR-NNNN: <标题>

## 状态

<已接受（YYYY-MM-DD）／已并入 ADR-XXXX／已废弃，替代者 ADR-XXXX>

## 背景

<遇到什么问题，为什么现有方案不行>

## 决策

<现行方案；子决策多时用小节拆分>

## 约束（红线）

<禁止事项写全——AGENTS 易错点的摘要源头>

## 后果

<正面 / 负面>

## 相关

<相关 ADR 与文档链接>
