import type { Locator, Page } from '@playwright/test';
import { fieldRowExists, locateFieldRow } from './locate-row.js';
import { waitForBusyGone } from '../../database-smoke/components/database/database-interactions.component.js';
import type { FilterWidgetApply } from './types.js';

/** antd 空态占位，不算数据边界默认值。 */
const GENERIC_PLACEHOLDERS = [
  '请选择日期',
  '请选择',
  '开始日期',
  '结束日期',
  'Start date',
  'End date',
  'Select date'
];

/** 日期面板上的快捷区间，排除自定义 / 不限。 */
const PRESET_PATTERN = /近|最近|本(周|月|年|季)/;
const SKIP_PRESET_PATTERN = /自定义|不限/;

/** DateRang 用 getPopupContainer 挂到行内，优先在行内找下拉。 */
const DROPDOWN_SELECTOR =
  '.ant-picker-dropdown:not(.ant-picker-dropdown-hidden), .el-picker-panel:visible, .el-popper:visible .el-picker-panel';

/**
 * 读取输入当前值和 placeholder，空态文案视为无值。
 */
async function readBound(input: Locator): Promise<string> {
  const value = ((await input.inputValue().catch(() => '')) ?? '').trim();
  if (isDataBound(value)) {
    return value;
  }
  const placeholder = ((await input.getAttribute('placeholder')) ?? '').trim();
  return isDataBound(placeholder) ? placeholder : '';
}

/**
 * 判断文本是否为数据边界（年份 / 日期），而不是空态占位。
 */
function isDataBound(text: string): boolean {
  if (!text || GENERIC_PLACEHOLDERS.includes(text)) {
    return false;
  }
  return /\d/.test(text);
}

/**
 * 打开指定日期选择器的下拉面板。点 input，并在行内查找挂载的 dropdown。
 */
async function openPickerDropdown(
  page: Page,
  picker: Locator,
  root?: Locator
): Promise<Locator | null> {
  await page.keyboard.press('Escape').catch(() => undefined);
  await picker.scrollIntoViewIfNeeded().catch(() => undefined);
  const input = picker.locator('input').first();
  if ((await input.count()) > 0) {
    await input.click({ timeout: 5_000 });
  } else {
    await picker.click({ timeout: 5_000 });
  }

  const scopes = root ? [root, page] : [page];
  for (const scope of scopes) {
    const dropdown = scope.locator(DROPDOWN_SELECTOR).last();
    const visible = await dropdown
      .waitFor({ state: 'visible', timeout: 3_000 })
      .then(() => true)
      .catch(() => false);
    if (visible) {
      return dropdown;
    }
  }
  return null;
}

/**
 * 面板保持打开时逐字输入边界日期，等日历跳到该日后再 Enter 提交。
 * fill 会整段塞入且关面板后会被受控 v-model 打回空，不能用。
 */
async function typeBoundAndEnter(
  input: Locator,
  dropdown: Locator,
  bound: string
): Promise<boolean> {
  await input.click({ timeout: 3_000 });
  await input.press('Control+A').catch(() => undefined);
  await input.pressSequentially(bound, { delay: 40 });
  const highlighted = dropdown.locator(
    `.ant-picker-cell-in-view[title="${bound}"], .ant-picker-cell-selected, .ant-picker-cell-focused`
  ).first();
  await highlighted.waitFor({ state: 'visible', timeout: 3_000 }).catch(() => undefined);
  await input.press('Enter');
  await dropdown.waitFor({ state: 'hidden', timeout: 2_000 }).catch(() => undefined);
  if (isDataBound(((await input.inputValue().catch(() => '')) ?? '').trim())) {
    return true;
  }
  const inner = highlighted.locator('.ant-picker-cell-inner').first();
  const target = (await inner.count()) > 0 ? inner : highlighted;
  const clicked = await target
    .click({ timeout: 3_000 })
    .then(() => true)
    .catch(() => false);
  if (clicked) {
    await dropdown.waitFor({ state: 'hidden', timeout: 2_000 }).catch(() => undefined);
  }
  return isDataBound(((await input.inputValue().catch(() => '')) ?? '').trim());
}

/**
 * 点选面板上最近一个非自定义预设区间。
 */
async function clickLatestPreset(dropdown: Locator): Promise<boolean> {
  const candidates = dropdown.locator(
    '.ant-picker-presets li, .ant-picker-ranges .ant-tag, .ant-picker-footer .ant-tag, .el-picker-panel__shortcut'
  );
  const count = await candidates.count();
  for (let index = count - 1; index >= 0; index -= 1) {
    const item = candidates.nth(index);
    if (!(await item.isVisible().catch(() => false))) {
      continue;
    }
    const text = ((await item.innerText()) ?? '').replace(/\s+/g, ' ').trim();
    if (!text || SKIP_PRESET_PATTERN.test(text) || !PRESET_PATTERN.test(text)) {
      continue;
    }
    await item.click({ timeout: 3_000 });
    return true;
  }
  return false;
}

/**
 * 最小、最大两个选择器都输入同一默认最小日并 Enter 提交；面板必须一直开着。
 */
async function applyBoundByTyping(
  page: Page,
  row: Locator,
  pickers: Locator,
  bound: string
): Promise<boolean> {
  const count = await pickers.count();
  const used = Math.min(count, 2);
  for (let index = 0; index < used; index += 1) {
    const picker = pickers.nth(index);
    const input = picker.locator('input').first();
    if (((await input.inputValue().catch(() => '')) ?? '').trim() === bound) {
      continue;
    }
    const dropdown = await openPickerDropdown(page, picker, row);
    if (!dropdown) {
      return false;
    }
    if (!(await typeBoundAndEnter(input, dropdown, bound))) {
      await page.keyboard.press('Escape').catch(() => undefined);
      return false;
    }
    const selected = ((await input.inputValue().catch(() => '')) ?? '').trim();
    if (selected !== bound) {
      await page.keyboard.press('Escape').catch(() => undefined);
      return false;
    }
  }
  return true;
}

/**
 * 日期区间：有数据边界时打开面板、逐字输入默认最小日再 Enter；没有则点最近预设。
 */
export const applyDateRange: FilterWidgetApply = async ({ page, field }) => {
  const row = locateFieldRow(page, field);
  if (!(await fieldRowExists(row))) {
    return { applied: false, error: `未找到筛选项：${field.label}` };
  }

  const pickers = row
    .locator('.ant-picker, .el-date-editor')
    .filter({ visible: true });
  if ((await pickers.count()) === 0) {
    return { applied: false, error: `未找到日期控件：${field.label}` };
  }

  const minInput = pickers.first().locator('input').first();
  const bound = await readBound(minInput);
  if (bound) {
    const applied = await applyBoundByTyping(page, row, pickers, bound);
    await waitForBusyGone(page, 1_000);
    return applied
      ? { applied: true }
      : {
          applied: false,
          error: `未能输入默认最小日期 ${bound}：${field.label}`
        };
  }

  const dropdown = await openPickerDropdown(page, pickers.first(), row);
  if (!dropdown) {
    return { applied: false, error: `未能打开日期面板：${field.label}` };
  }
  const applied = await clickLatestPreset(dropdown);
  await dropdown.waitFor({ state: 'hidden', timeout: 2_000 }).catch(() => undefined);
  await waitForBusyGone(page, 1_000);
  return applied
    ? { applied: true }
    : {
        applied: false,
        error: `未找到日期预设区间：${field.label}`
      };
};
