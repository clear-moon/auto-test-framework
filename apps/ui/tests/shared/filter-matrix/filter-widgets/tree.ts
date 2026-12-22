import { fieldRowExists, locateFieldRow } from './locate-row.js';
import { confirmFirstTreeNode, openHierarchyModal } from './helpers.js';
import type { FilterWidgetApply, FilterWidgetProcedure } from './types.js';

/** 纯树形筛选项：打开弹框勾选首个节点并确认。 */
export const applyTree: FilterWidgetApply = async ({ page, field }) => {
  const row = locateFieldRow(page, field);
  if (!(await fieldRowExists(row))) {
    return { applied: false, error: `未找到筛选项：${field.label}` };
  }
  if (!(await openHierarchyModal(page, row))) {
    return { applied: false, error: `未能打开层级弹框：${field.label}` };
  }
  const applied = await confirmFirstTreeNode(page);
  return applied
    ? { applied: true }
    : { applied: false, error: `未能勾选层级节点：${field.label}` };
};

/** 纯树形筛选项剧本：重置 → 打开弹框勾选首个节点并确认 → 搜索。 */
export const runTree: FilterWidgetProcedure = async (session) => {
  const { page, field, profile, sample } = session;
  await session.reset();
  await session.runStep(`逐项检索-${field.label}`, async () => {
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
