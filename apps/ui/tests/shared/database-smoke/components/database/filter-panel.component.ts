import type { Page } from '@playwright/test';
import type { DatabaseSmokeProfile } from '../../models/database-smoke.model.js';
import { getDatabaseSmokeUiText } from '../../models/database-smoke.ui.js';
import {
  API_OPTIONAL_TIMEOUT_MS,
  DatabaseInteractions,
  waitForBusyGone,
  waitForNextApi,
  waitForOverlayHidden,
  waitForOverlayVisible
} from './database-interactions.component.js';

/** 数据库筛选项类型。 */
export type DatabaseFilterKind =
  | 'enum'
  | 'tree'
  | 'range'
  | 'text'
  | 'combobox'
  | 'none';

/** 页面自动发现的筛选项。 */
export interface DatabaseFilterDescriptor {
  index: number;
  name: string;
  kind: DatabaseFilterKind;
}

/**
 * 数据库筛选面板组件，负责筛选项发现、填值与重置。
 */
export class FilterPanelComponent {
  constructor(
    private readonly page: Page,
    private readonly interactions: DatabaseInteractions
  ) {}

  /**
   * 重置或清空当前筛选项。
   * 先挂主列表接口监听再点击（beta 实测重置会重新拉主列表），替代 1100ms 固定等待。
   */
  async resetFilters(profile: DatabaseSmokeProfile): Promise<boolean> {
    const uiText = getDatabaseSmokeUiText(profile.locale);
    const listRequestPromise = waitForNextApi(this.page, {
      apiSeg: profile.apiSeg,
      hints: [profile.listEndpoint],
      timeoutMs: 15_000
    });
    const reset =
      (await this.clickFirstText(uiText.resetLabels)) ||
      (await this.clickFirstText(uiText.clearLabels));
    if (reset) {
      await listRequestPromise;
    }
    return reset;
  }

  /** 自动发现页面可见筛选项及控件类型。 */
  async discoverFilters(): Promise<DatabaseFilterDescriptor[]> {
    return this.page.evaluate(() => {
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const rows = Array.from(
        document.querySelectorAll(
          '.search-grid-item, .filter-item, .search-item'
        )
      );
      const result: Array<{
        index: number;
        name: string;
        kind:
          | 'enum'
          | 'tree'
          | 'range'
          | 'text'
          | 'combobox'
          | 'none';
      }> = [];

      rows.forEach((row, index) => {
        if (!(row instanceof HTMLElement) || row.offsetHeight <= 0) {
          return;
        }
        row.setAttribute('data-smoke-row', String(index));
        const label = row.querySelector(
          '.lable, .label-text, .label, .row-label'
        );
        const name = normalize(label?.textContent ?? '')
          .split('\n')[0]
          .split(' ')[0]
          .slice(0, 32);
        if (!name) {
          return;
        }

        const enums = row.querySelectorAll(
          '.f-t-check-item, .select-item-view .item'
        );
        const treeButton = row.querySelector('.shaixuan-btn, .add-item');
        const inputs = Array.from(row.querySelectorAll('input')).filter(
          (input) => {
            if (!(input instanceof HTMLElement) || input.offsetHeight <= 0) {
              return false;
            }
            if (/ant-select-selection-search/.test(input.className)) {
              return false;
            }
            return !['checkbox', 'radio'].includes(input.type);
          }
        );
        const select = row.querySelector('.ant-select, .el-select');

        let kind: (typeof result)[number]['kind'] = 'none';
        if (enums.length > 1) {
          kind = 'enum';
        } else if (inputs.length >= 2) {
          kind = 'range';
        } else if (inputs.length === 1) {
          kind = 'text';
        } else if (treeButton) {
          kind = 'tree';
        } else if (select) {
          kind = 'combobox';
        }

        result.push({ index, name, kind });
      });

      return result;
    });
  }

  /** 按筛选项类型填入代表值。 */
  async applyFilter(
    filter: DatabaseFilterDescriptor,
    profile: DatabaseSmokeProfile
  ): Promise<boolean> {
    const selector = `[data-smoke-row="${filter.index}"]`;

    if (filter.kind === 'enum') {
      const emptyOptionPrefixes = getDatabaseSmokeUiText(
        profile.locale
      ).emptyOptionPrefixes;
      return this.page.evaluate(
        ({ rowSelector, emptyPrefixes }) => {
        const row = document.querySelector(rowSelector);
        if (!(row instanceof HTMLElement)) {
          return false;
        }
        const normalize = (text: string | null): string =>
          (text ?? '').replace(/\s+/g, ' ').trim();
        const options = Array.from(
          row.querySelectorAll('.f-t-check-item, .select-item-view .item')
        );
        const target =
          options.find(
            (option) =>
              !emptyPrefixes.some((prefix) =>
                normalize(option.textContent).startsWith(prefix)
              )
          ) ?? options[1];
        if (!(target instanceof HTMLElement)) {
          return false;
        }

        ['mousedown', 'mouseup', 'click'].forEach((type) => {
          target.dispatchEvent(
            new MouseEvent(type, {
              bubbles: true,
              cancelable: true,
              view: window
            })
          );
        });
        return true;
        },
        { rowSelector: selector, emptyPrefixes: emptyOptionPrefixes }
      );
    }

    if (filter.kind === 'tree') {
      return this.applyTreeFilter(selector, profile);
    }

    const row = this.page.locator(selector);
    const plainInputs = row.locator(
      'input:not([class*="ant-select-selection-search"]):not([type=checkbox]):not([readonly])'
    );
    const inputCount = await plainInputs.count().catch(() => 0);

    if (filter.kind === 'range') {
      if (inputCount < 2) {
        return false;
      }
      await plainInputs
        .nth(0)
        .fill(profile.sampleValues.range.min)
        .catch(() => undefined);
      await plainInputs
        .nth(1)
        .fill(profile.sampleValues.range.max)
        .catch(() => undefined);
      await plainInputs.nth(1).blur().catch(() => undefined);
      // blur 后仅等短暂遮罩消失（搜索留待 searchSummary 定向等列表接口）。
      await waitForBusyGone(this.page, 1_000);
      return true;
    }

    if (inputCount >= 1) {
      const value = this.resolveSample(filter.name, profile);
      await plainInputs.first().click({ timeout: 3_000 }).catch(() => undefined);
      await plainInputs
        .first()
        .fill(value, { timeout: 3_000 })
        .catch(() => undefined);
      await plainInputs.first().blur().catch(() => undefined);
      // blur 后仅等短暂遮罩消失（搜索留待 searchSummary 定向等列表接口）。
      await waitForBusyGone(this.page, 1_000);
      return true;
    }

    const combo = row.locator('.ant-select, .el-select').first();
    if ((await combo.count()) === 0) {
      return false;
    }

    await combo.click().catch(() => undefined);
    const input = combo.locator('input').first();
    await input
      .pressSequentially(this.resolveSample(filter.name, profile), { delay: 70 })
      .catch(() => undefined);
    const option = this.page
      .locator(
        '.ant-select-dropdown:visible .ant-select-item-option, .el-select-dropdown:visible .el-select-dropdown__item'
      )
      .first();
    // 等下拉选项出现替代 1500ms 固定等待。
    await option.waitFor({ state: 'visible', timeout: 3_000 }).catch(() => undefined);
    if ((await option.count()) > 0) {
      await option.click().catch(() => undefined);
    } else {
      await input.press('Enter').catch(() => undefined);
    }
    await waitForBusyGone(this.page, 1_000);
    return true;
  }

  /** 按筛选项名称匹配 Profile 声明的样本值。 */
  resolveSample(name: string, profile: DatabaseSmokeProfile): string {
    return (
      profile.sampleValues.sampleRules.find(({ pattern }) =>
        pattern.test(name)
      )?.value ??
      profile.sampleValues.fallback
    );
  }

  /** 打开并应用 antd 或 Element Plus 树形筛选项。 */
  private async applyTreeFilter(
    selector: string,
    profile: DatabaseSmokeProfile
  ): Promise<boolean> {
    const uiText = getDatabaseSmokeUiText(profile.locale);
    const opened = await this.page.evaluate((rowSelector) => {
      const row = document.querySelector(rowSelector);
      const button = row?.querySelector('.shaixuan-btn, .add-item');
      if (!(button instanceof HTMLElement)) {
        return false;
      }

      ['mousedown', 'mouseup', 'click'].forEach((type) => {
        button.dispatchEvent(
          new MouseEvent(type, {
            bubbles: true,
            cancelable: true,
            view: window
          })
        );
      });
      return true;
    }, selector);

    if (!opened) {
      return false;
    }
    // 等树形筛选弹层（antd modal / Element overlay）出现替代 2200ms 固定等待。
    await waitForOverlayVisible(this.page, 5_000);

    const antModal = this.page.locator('.ant-modal-wrap:visible').first();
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
      // 勾选后等树节点异步加载遮罩消失，替代 600ms 固定等待。
      await waitForBusyGone(this.page, API_OPTIONAL_TIMEOUT_MS);
      const confirm = antModal.getByRole('button', {
        name: uiText.confirmButtonPattern
      });
      if ((await confirm.count()) > 0) {
        await confirm.first().click({ timeout: 4_000 }).catch(() => undefined);
      }
      // 等弹层关闭替代 900ms 固定等待；无弹层立即返回。
      await waitForOverlayHidden(this.page);
      await this.interactions.closeOverlays(uiText.overlayDismissPattern);
      return true;
    }

    const applied = await this.page.evaluate((confirmSource) => {
      const confirmMatcher = new RegExp(confirmSource, 'i');
      const overlay = Array.from(
        document.querySelectorAll('.el-overlay')
      ).find(
        (item) =>
          item instanceof HTMLElement &&
          getComputedStyle(item).display === 'block' &&
          item.offsetHeight > 100
      );
      if (!(overlay instanceof HTMLElement)) {
        return false;
      }

      const node = overlay.querySelector(
        '.el-tree-node__content, .el-checkbox__label, .select-item, .item'
      );
      if (node instanceof HTMLElement) {
        node.click();
      }
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const confirm = Array.from(overlay.querySelectorAll('button')).find(
        (button) => confirmMatcher.test(normalize(button.textContent))
      );
      if (confirm instanceof HTMLElement) {
        confirm.click();
      }
      return true;
    }, uiText.confirmButtonPattern.source);
    // 等弹层关闭替代 800ms 固定等待；无弹层立即返回。
    await waitForOverlayHidden(this.page);
    await this.interactions.closeOverlays(uiText.overlayDismissPattern);
    return applied;
  }

  /** 依次尝试一组重置控件文案。 */
  private async clickFirstText(labels: readonly string[]): Promise<boolean> {
    for (const label of labels) {
      if (
        await this.interactions.clickText(label, {
          maxWidth: 120,
          last: true
        })
      ) {
        return true;
      }
    }
    return false;
  }
}
