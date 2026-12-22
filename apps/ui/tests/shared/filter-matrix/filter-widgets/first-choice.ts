import { fieldRowExists, locateFieldRow } from './locate-row.js';
import { clickFirstChoice } from './helpers.js';
import type { FilterWidgetApply } from './types.js';

/** 特殊审评等：点第一个非「不限」芯片或下拉项，不填日期。 */
export const applyFirstChoice: FilterWidgetApply = async ({ page, field }) => {
  const row = locateFieldRow(page, field);
  if (!(await fieldRowExists(row))) {
    return { applied: false, error: `未找到筛选项：${field.label}` };
  }
  const applied = await clickFirstChoice(page, row);
  return applied
    ? { applied: true }
    : { applied: false, error: `未能点选筛选项：${field.label}` };
};
