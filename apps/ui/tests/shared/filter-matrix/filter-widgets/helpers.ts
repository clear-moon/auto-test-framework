import type { Locator, Page } from '@playwright/test';
import {
  API_OPTIONAL_TIMEOUT_MS,
  waitForBusyGone,
  waitForOverlayHidden,
  waitForOverlayVisible
} from '../../database-smoke/components/database/database-interactions.component.js';

const EMPTY_ENUM_PREFIXES = ['不限', '自定义'];

/**
 * 给文本 / 自动完成框填入样本值。点搜索时再提交 token，这里不按 Escape。
 */
export async function fillTextInput(row: Locator, sample: string): Promise<boolean> {
  const input = row
    .locator('input:not([type="checkbox"]):not([type="radio"])')
    .filter({ visible: true })
    .first();
  if ((await input.count()) === 0) {
    return false;
  }
  await input.click({ timeout: 5_000 });
  await input.fill(sample);
  await input.blur();
  await waitForBusyGone(row.page(), 1_000);
  return true;
}

/**
 * 点选行内一个非空、非自定义的枚举项。
 */
export async function clickEnumChip(row: Locator): Promise<boolean> {
  const chips = row.locator('.f-t-check-item:visible');
  const count = await chips.count();
  for (let index = 0; index < count; index += 1) {
    const chip = chips.nth(index);
    const text = ((await chip.innerText()) ?? '').replace(/\s+/g, ' ').trim();
    if (EMPTY_ENUM_PREFIXES.some((prefix) => text.startsWith(prefix))) {
      continue;
    }
    const className = (await chip.getAttribute('class')) ?? '';
    if (className.includes('f-t-active')) {
      continue;
    }
    await chip.scrollIntoViewIfNeeded();
    await chip.click({ timeout: 5_000 });
    return true;
  }
  return false;
}

/**
 * 定位数值区间的两个输入框。
 */
export function locateNumericRangeInputs(row: Locator): Locator {
  return row.locator(
    '.number-range input:visible, .num-range input:visible, .percent-range-box input:visible'
  );
}

/**
 * 填写数值区间的最小 / 最大值。
 */
export async function fillNumericRange(
  row: Locator,
  min: string,
  max: string
): Promise<boolean> {
  const inputs = locateNumericRangeInputs(row);
  if ((await inputs.count()) < 2) {
    return false;
  }
  await inputs.nth(0).fill(min);
  await inputs.nth(1).fill(max);
  await inputs.nth(1).blur();
  await waitForBusyGone(row.page(), 1_000);
  return true;
}

/**
 * 判断 placeholder 是否为带数字的数据边界。
 */
function isNumericBound(text: string): boolean {
  const trimmed = text.trim();
  return Boolean(trimmed) && /\d/.test(trimmed);
}

/**
 * 有数字 placeholder 时最小、最大都用默认最小值；否则用 fallback。
 */
export async function fillNumericRangeFromPlaceholder(
  row: Locator,
  fallbackMin = '1',
  fallbackMax = '10'
): Promise<boolean> {
  const inputs = locateNumericRangeInputs(row);
  if ((await inputs.count()) < 2) {
    return false;
  }
  const placeholder = (
    (await inputs.nth(0).getAttribute('placeholder')) ?? ''
  ).trim();
  const min = isNumericBound(placeholder) ? placeholder : fallbackMin;
  const max = isNumericBound(placeholder) ? placeholder : fallbackMax;
  return fillNumericRange(row, min, max);
}

/**
 * 打开行内下拉并点第 index 个选项（0 起）。
 */
export async function clickSelectOptionAt(
  page: Page,
  row: Locator,
  index: number
): Promise<boolean> {
  const switchSelect = row.locator('.switch-part .ant-select').first();
  const select =
    (await switchSelect.count()) > 0
      ? switchSelect
      : row.locator('.ant-select, .el-select, .yry-select-option').first();
  if ((await select.count()) === 0) {
    return false;
  }
  await select.click({ timeout: 5_000 });
  const options = page.locator(
    '.ant-select-dropdown:visible .ant-select-item-option:not(.ant-select-item-option-disabled), ' +
      '.el-select-dropdown:visible .el-select-dropdown__item'
  );
  await options
    .first()
    .waitFor({ state: 'visible', timeout: 5_000 })
    .catch(() => undefined);
  if ((await options.count()) <= index) {
    await page.keyboard.press('Escape').catch(() => undefined);
    return false;
  }
  await options.nth(index).click({ timeout: 3_000 });
  await waitForBusyGone(page, 1_000);
  return true;
}

/**
 * 点第一个非「不限」标签树节点；有子级下拉则再点第一项。
 */
export async function clickFirstTreeTag(
  page: Page,
  row: Locator
): Promise<boolean> {
  const tags = row.locator('.tag-item.f-t-check-item:visible');
  const count = await tags.count();
  for (let index = 0; index < count; index += 1) {
    const tag = tags.nth(index);
    const text = ((await tag.innerText()) ?? '').replace(/\s+/g, ' ').trim();
    if (EMPTY_ENUM_PREFIXES.some((prefix) => text.startsWith(prefix))) {
      continue;
    }
    await tag.scrollIntoViewIfNeeded();
    await tag.hover();
    await tag.click({ timeout: 5_000 });
    const child = page
      .locator('.select-tree-dropdown-portal:visible .dropdown-option')
      .first();
    if (await child.isVisible().catch(() => false)) {
      await child.click({ timeout: 3_000 });
    }
    await waitForBusyGone(page, 1_000);
    return true;
  }
  return false;
}

/**
 * 优先点枚举芯片，否则打开下拉点第一个非「不限 / 自定义」项。
 */
export async function clickFirstChoice(
  page: Page,
  row: Locator
): Promise<boolean> {
  if (await clickEnumChip(row)) {
    return true;
  }
  const select = row.locator('.ant-select, .el-select, .yry-select-option').first();
  if ((await select.count()) === 0) {
    return false;
  }
  await select.click({ timeout: 5_000 });
  const options = page.locator(
    '.ant-select-dropdown:visible .ant-select-item-option:not(.ant-select-item-option-disabled), ' +
      '.el-select-dropdown:visible .el-select-dropdown__item'
  );
  await options
    .first()
    .waitFor({ state: 'visible', timeout: 5_000 })
    .catch(() => undefined);
  const count = await options.count();
  for (let index = 0; index < count; index += 1) {
    const text = ((await options.nth(index).innerText()) ?? '')
      .replace(/\s+/g, ' ')
      .trim();
    if (EMPTY_ENUM_PREFIXES.some((prefix) => text.startsWith(prefix))) {
      continue;
    }
    await options.nth(index).click({ timeout: 3_000 });
    await waitForBusyGone(page, 1_000);
    return true;
  }
  await page.keyboard.press('Escape').catch(() => undefined);
  return false;
}

/**
 * 数值型区间若有单位下拉且当前为空，则选第一项。
 */
export async function selectRangeUnit(page: Page, row: Locator): Promise<boolean> {
  const unitSeg = row.locator('.seg.unit');
  if ((await unitSeg.count()) === 0) {
    return true;
  }
  const selected = unitSeg.locator('.ant-select-selection-item');
  if ((await selected.count()) > 0 && (await selected.first().isVisible().catch(() => false))) {
    const text = ((await selected.first().innerText()) ?? '').trim();
    if (text) {
      return true;
    }
  }
  await unitSeg.locator('.ant-select').first().click({ timeout: 5_000 });
  const option = page
    .locator(
      '.ant-select-dropdown:visible .ant-select-item-option, ' +
        '.el-select-dropdown:visible .el-select-dropdown__item'
    )
    .first();
  await option.waitFor({ state: 'visible', timeout: 3_000 }).catch(() => undefined);
  if ((await option.count()) === 0 || !(await option.isVisible())) {
    return false;
  }
  await option.click({ timeout: 3_000 });
  return true;
}

/**
 * 打开层级按钮对应的弹层。
 */
export async function openHierarchyModal(page: Page, row: Locator): Promise<boolean> {
  const trigger = row.locator('.shaixuan-btn, .add-item').first();
  if ((await trigger.count()) === 0) {
    return false;
  }
  const opened = await trigger.evaluate((element) => {
    if (!(element instanceof HTMLElement)) {
      return false;
    }
    ['mousedown', 'mouseup', 'click'].forEach((type) => {
      element.dispatchEvent(
        new MouseEvent(type, {
          bubbles: true,
          cancelable: true,
          view: window
        })
      );
    });
    return true;
  });
  if (!opened) {
    return false;
  }
  await waitForOverlayVisible(page, 5_000);
  return true;
}

/**
 * 在已打开的层级弹框中勾选首个节点并确认。
 */
export async function confirmFirstTreeNode(page: Page): Promise<boolean> {
  const antModal = page.locator('.ant-modal-wrap:visible').first();
  if ((await antModal.count()) > 0) {
    const checkbox = antModal.locator('.ant-tree-checkbox').first();
    if ((await checkbox.count()) > 0) {
      await checkbox.click({ timeout: 4_000 }).catch(() => undefined);
    } else {
      await antModal
        .locator('.ant-tree-node-content-wrapper, .ant-tree-title')
        .first()
        .click({ timeout: 4_000 })
        .catch(() => undefined);
    }
    await waitForBusyGone(page, API_OPTIONAL_TIMEOUT_MS);
    const confirm = antModal.getByRole('button', { name: /确认|确定/ });
    if ((await confirm.count()) > 0) {
      await confirm.first().click({ timeout: 4_000 }).catch(() => undefined);
    }
    await waitForOverlayHidden(page);
    return true;
  }
  return false;
}
