import { fieldRowExists, locateFieldRow } from './locate-row.js';
import { fillNumericRange, selectRangeUnit } from './helpers.js';
import type { FilterWidgetApply } from './types.js';

/** 带单位的数值区间（支持单位下拉）。 */
export const applyUnitRange: FilterWidgetApply = async ({ page, field, profile }) => {
  const row = locateFieldRow(page, field);
  if (!(await fieldRowExists(row))) {
    return { applied: false, error: `未找到筛选项：${field.label}` };
  }
  if (!(await selectRangeUnit(page, row))) {
    return { applied: false, error: `未能选择区间单位：${field.label}` };
  }
  const applied = await fillNumericRange(
    row,
    profile.sampleValues.range.min,
    profile.sampleValues.range.max
  );
  return applied
    ? { applied: true }
    : { applied: false, error: `未能填写数值区间：${field.label}` };
};
