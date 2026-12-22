import type { Page } from '@playwright/test';
import { DatabaseInteractions } from './database-interactions.component.js';

/**
 * 数据库透视分析组件，负责透视页签和统计操作。
 */
export class PivotAnalysisComponent {
  constructor(
    private readonly page: Page,
    private readonly interactions: DatabaseInteractions
  ) {}

  /** 判断数据透视页签是否存在。 */
  async hasTab(label: string): Promise<boolean> {
    return this.interactions.hasTab(label);
  }

  /** 打开数据透视页签。 */
  async open(label: string): Promise<boolean> {
    return this.interactions.clickTab(label);
  }

  /** 发现透视结果中的树表展开图标。 */
  async discoverExpandIcons(): Promise<number[]> {
    return this.page.evaluate(() =>
      Array.from(
        document.querySelectorAll(
          '.pivot-data-content .el-table__expand-icon'
        )
      )
        .filter(
          (item) =>
            item instanceof HTMLElement &&
            item.offsetHeight > 0 &&
            item.offsetWidth > 0
        )
        .map((_, index) => index)
    );
  }

  /** 点击指定索引的透视结果展开图标。 */
  async clickExpandIcon(index: number): Promise<boolean> {
    return this.page.evaluate((targetIndex) => {
      const items = Array.from(
        document.querySelectorAll(
          '.pivot-data-content .el-table__expand-icon'
        )
      ).filter(
        (item) =>
          item instanceof HTMLElement &&
          item.offsetHeight > 0 &&
          item.offsetWidth > 0
      );
      const target = items[targetIndex];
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
    }, index);
  }

  /** 点击透视区域中指定文本的安全只读控件。 */
  async clickVisibleText(label: string): Promise<boolean> {
    return this.interactions.clickText(label, { maxWidth: 180 });
  }

  /** 悬浮透视详情首个“更多”单元格并触发弹层加载。 */
  async hoverFirstMoreCell(): Promise<boolean> {
    const cell = this.page
      .locator('.pivot-data-content .more-td')
      .filter({ has: this.page.locator('.moreTitle') })
      .first();
    if ((await cell.count()) === 0 || !(await cell.isVisible())) {
      return false;
    }
    await cell.hover({ timeout: 4_000 }).catch(() => undefined);
    const panel = this.page.locator('.ul-scroll .container').first();
    // 等浮层面板出现替代 1500ms 固定等待。
    await panel
      .waitFor({ state: 'visible', timeout: 3_000 })
      .catch(() => undefined);
    if ((await panel.count()) > 0) {
      await panel.hover({ timeout: 3_000 }).catch(() => undefined);
      await panel.evaluate((element) => {
        element.scrollTop = element.scrollHeight;
      });
    }
    return true;
  }

  /** 点击数据透视中的指定控件。 */
  async clickOperation(label: string): Promise<boolean> {
    const button = this.page
      .locator('button')
      .filter({ hasText: label })
      .last();
    if ((await button.count()) > 0 && (await button.isVisible())) {
      await button.click().catch(() => undefined);
      return true;
    }
    return this.interactions.clickText(label, { maxWidth: 200 });
  }
}
