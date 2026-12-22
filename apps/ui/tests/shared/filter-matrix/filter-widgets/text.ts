import { fieldRowExists, locateFieldRow } from './locate-row.js';
import { fillTextInput } from './helpers.js';
import type { FilterWidgetApply } from './types.js';

/** 文本输入 / 自动完成框。 */
export const applyText: FilterWidgetApply = async ({ page, field, sample }) => {
  const row = locateFieldRow(page, field);
  if (!(await fieldRowExists(row))) {
    return { applied: false, error: `未找到筛选项：${field.label}` };
  }
  const applied = await fillTextInput(row, sample);
  return applied
    ? { applied: true }
    : { applied: false, error: `未能填写文本筛选项：${field.label}` };
};
