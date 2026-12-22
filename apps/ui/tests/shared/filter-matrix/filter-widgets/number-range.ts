import { fieldRowExists, locateFieldRow } from './locate-row.js';
import { fillNumericRangeFromPlaceholder } from './helpers.js';
import type { FilterWidgetApply } from './types.js';

/** 数字区间：有 placeholder 则两端都用最小默认值，否则填 1 和 10。 */
export const applyNumberRange: FilterWidgetApply = async ({ page, field }) => {
  const row = locateFieldRow(page, field);
  if (!(await fieldRowExists(row))) {
    return { applied: false, error: `未找到筛选项：${field.label}` };
  }
  const applied = await fillNumericRangeFromPlaceholder(row);
  return applied
    ? { applied: true }
    : { applied: false, error: `未能填写数字区间：${field.label}` };
};
