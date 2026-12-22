import { runAssistSearch } from './assist-search.js';
import { applyEnum } from './enum.js';
import type { FilterWidgetProcedure } from './types.js';

/** 枚举 + 辅助检索：先点芯片并搜索，再跑辅助检索弹框 7 步。 */
export const runEnumAndAssist: FilterWidgetProcedure = async (session) => {
  const { page, field, profile, sample } = session;

  await session.reset();
  await session.runStep(`逐项检索-${field.label}-枚举`, async () => {
    const applied = await applyEnum({ page, field, profile, sample });
    if (!applied.applied) {
      return {
        error: applied.error ?? `未能点选枚举项：${field.label}`,
        kind: 'ui'
      };
    }
    return session.search();
  });

  await session.reset();
  await runAssistSearch(session);
};
