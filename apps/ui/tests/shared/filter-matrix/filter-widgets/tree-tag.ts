import { fieldRowExists, locateFieldRow } from './locate-row.js';
import { clickFirstTreeTag } from './helpers.js';
import type { FilterWidgetApply } from './types.js';

/** 标签树：跳过不限，点第一个可选一级节点，有子级则再点第一项。 */
export const applyTreeTag: FilterWidgetApply = async ({ page, field }) => {
  const row = locateFieldRow(page, field);
  if (!(await fieldRowExists(row))) {
    return { applied: false, error: `未找到筛选项：${field.label}` };
  }
  const applied = await clickFirstTreeTag(page, row);
  return applied
    ? { applied: true }
    : { applied: false, error: `未能勾选标签树节点：${field.label}` };
};
