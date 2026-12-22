import { fieldRowExists, locateFieldRow } from './locate-row.js';
import { fillNumericRange } from './helpers.js';
import type { FilterWidgetApply } from './types.js';

/** 百分比区间。用 0–100，避免套用大区间。 */
export const applyRateRange: FilterWidgetApply = async ({ page, field }) => {
  const row = locateFieldRow(page, field);
  if (!(await fieldRowExists(row))) {
    return { applied: false, error: `未找到筛选项：${field.label}` };
  }
  const applied = await fillNumericRange(row, '0', '100');
  return applied
    ? { applied: true }
    : { applied: false, error: `未能填写百分比区间：${field.label}` };
};
