import { applyEnum } from './enum.js';
import { applyTree } from './tree.js';
import type { FilterWidgetProcedure } from './types.js';

/** 枚举 + 层级：两次独立检索——先点枚举并搜索，再勾层级节点并搜索。 */
export const runEnumAndTree: FilterWidgetProcedure = async (session) => {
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
