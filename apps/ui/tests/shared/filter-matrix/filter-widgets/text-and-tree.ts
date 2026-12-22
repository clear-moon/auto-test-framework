import { applyText } from './text.js';
import { applyTree } from './tree.js';
import type { FilterWidgetProcedure } from './types.js';

/** 文本 + 层级：两次独立检索——先填文本并搜索，再勾层级节点并搜索。 */
export const runTextAndTree: FilterWidgetProcedure = async (session) => {
  const { page, field, profile, sample } = session;

  await session.reset();
  await session.runStep(`逐项检索-${field.label}-文本`, async () => {
    const applied = await applyText({ page, field, profile, sample });
    if (!applied.applied) {
      return {
        error: applied.error ?? `未能填写文本筛选项：${field.label}`,
        kind: 'ui'
      };
    }
    return session.search();
  });

  await session.reset();
  await session.runStep(`逐项检索-${field.label}-层级`, async () => {
    const applied = await applyTree({ page, field, profile, sample });
    if (!applied.applied) {
      return {
        error: applied.error ?? `未能勾选层级节点：${field.label}`,
        kind: 'ui'
      };
    }
    return session.search();
  });
};
