import { applyEnum } from './enum.js';
import { applyNumberRange } from './number-range.js';
import { clickSelectOptionAt } from './helpers.js';
import { fieldRowExists, locateFieldRow } from './locate-row.js';
import type { FilterWidgetProcedure } from './types.js';

/**
 * 枚举切换 + 预设枚举 + 自定义数字：三次独立检索。
 * 第二步左侧下拉固定选第二项，不写死具体选项文案。
 */
export const runEnumAndEnumCustomNumber: FilterWidgetProcedure = async (
  session
) => {
  const { page, field, profile, sample } = session;

  await session.reset();
  await session.runStep(`逐项检索-${field.label}-预设枚举`, async () => {
    const applied = await applyEnum({ page, field, profile, sample });
    if (!applied.applied) {
      return {
        error: applied.error ?? `未能点选预设枚举：${field.label}`,
        kind: 'ui'
      };
    }
    return session.search();
  });

  await session.reset();
  await session.runStep(`逐项检索-${field.label}-切换维度`, async () => {
    const row = locateFieldRow(page, field);
    if (!(await fieldRowExists(row))) {
      return { error: `未找到筛选项：${field.label}`, kind: 'ui' };
    }
    if (!(await clickSelectOptionAt(page, row, 1))) {
      return { error: `未能切换维度下拉第二项：${field.label}`, kind: 'ui' };
    }
    const applied = await applyEnum({ page, field, profile, sample });
    if (!applied.applied) {
      return {
        error: applied.error ?? `未能点选切换后的预设枚举：${field.label}`,
        kind: 'ui'
      };
    }
    return session.search();
  });

  await session.reset();
  await session.runStep(`逐项检索-${field.label}-自定义数字`, async () => {
    const applied = await applyNumberRange({ page, field, profile, sample });
    if (!applied.applied) {
      return {
        error: applied.error ?? `未能填写自定义数字：${field.label}`,
        kind: 'ui'
      };
    }
    return session.search();
  });
};
