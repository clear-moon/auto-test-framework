import { runAssistSearch } from './assist-search.js';
import { applyTreeTag } from './tree-tag.js';
import type { FilterWidgetProcedure } from './types.js';

/** 标签树 + 辅助检索：先勾标签树并搜索，再跑辅助检索弹框 7 步。 */
export const runTreeTagAndAssist: FilterWidgetProcedure = async (session) => {
  const { page, field, profile, sample } = session;

  await session.reset();
  await session.runStep(`逐项检索-${field.label}-标签树`, async () => {
    const applied = await applyTreeTag({ page, field, profile, sample });
    if (!applied.applied) {
      return {
        error: applied.error ?? `未能勾选标签树节点：${field.label}`,
        kind: 'ui'
      };
    }
    return session.search();
  });

  await session.reset();
  await runAssistSearch(session);
};
