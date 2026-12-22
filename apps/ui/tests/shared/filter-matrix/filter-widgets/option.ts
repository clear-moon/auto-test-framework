import { fieldRowExists, locateFieldRow } from './locate-row.js';
import { clickSelectOptionAt } from './helpers.js';
import type { FilterWidgetApply } from './types.js';

/** 下拉多选 / 单选：固定选第二个选项。 */
export const applyOption: FilterWidgetApply = async ({ page, field }) => {
  const row = locateFieldRow(page, field);
  if (!(await fieldRowExists(row))) {
    return { applied: false, error: `未找到筛选项：${field.label}` };
  }
  const applied = await clickSelectOptionAt(page, row, 1);
  return applied
    ? { applied: true }
    : { applied: false, error: `未能点选下拉第二项：${field.label}` };
};
