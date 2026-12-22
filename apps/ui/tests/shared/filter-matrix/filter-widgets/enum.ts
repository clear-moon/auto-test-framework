import { fieldRowExists, locateFieldRow } from './locate-row.js';
import { clickEnumChip } from './helpers.js';
import type { FilterWidgetApply } from './types.js';

/** 枚举芯片，含 mode=single。 */
export const applyEnum: FilterWidgetApply = async ({ page, field }) => {
  const row = locateFieldRow(page, field);
  if (!(await fieldRowExists(row))) {
    return { applied: false, error: `未找到筛选项：${field.label}` };
  }
  const applied = await clickEnumChip(row);
  return applied
    ? { applied: true }
    : { applied: false, error: `未能点选枚举项：${field.label}` };
};
