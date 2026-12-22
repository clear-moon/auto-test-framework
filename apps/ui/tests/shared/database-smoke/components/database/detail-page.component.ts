import type { Page } from '@playwright/test';
import { DatabaseInteractions } from './database-interactions.component.js';

/** 详情页可遍历控件。 */
export interface DetailIndexedItem {
  index: number;
  label: string;
}

/**
 * 通用详情页组件，负责首行跳转、详情菜单和只读操作遍历。
 */
export class DetailPageComponent {
  constructor(
    private readonly page: Page,
    private readonly interactions: DatabaseInteractions
  ) {}

  /** 点击列表首行中的首个可点击详情入口。 */
  async clickFirstRowDetail(): Promise<boolean> {
    const marked = await this.page.evaluate(() => {
      const normalize = (text: string | null | undefined): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const rows = Array.from(
        document.querySelectorAll('.ant-table-tbody tr.ant-table-row, tbody tr')
      ).filter(
        (row) =>
          row instanceof HTMLElement &&
          row.offsetHeight > 0 &&
          normalize(row.textContent).length > 4 &&
          row.querySelectorAll('td').length > 0
      );
      const row = rows[0];
      if (!(row instanceof HTMLElement)) {
        return false;
      }

      const firstCell = row.querySelector('td');
      const candidates = Array.from(
        (firstCell ?? row).querySelectorAll(
          'a, button, [role="button"], .link, [class*="link"], span'
        )
      ).filter((candidate) => {
        if (!(candidate instanceof HTMLElement)) {
          return false;
        }
        const style = getComputedStyle(candidate);
        return (
          candidate.offsetHeight > 0 &&
          candidate.offsetWidth > 0 &&
          (candidate.matches('a, button, [role="button"]') ||
            style.cursor === 'pointer' ||
            /link/i.test(candidate.className))
        );
      });
      const target =
        candidates.find((candidate) => /link/i.test(candidate.className)) ??
        candidates.find(
          (candidate) => getComputedStyle(candidate).cursor === 'pointer'
        ) ??
        candidates[0];
      if (!(target instanceof HTMLElement)) {
        return false;
      }

      target.setAttribute('data-smoke-detail-target', 'true');
      return true;
    });
    if (!marked) {
      return false;
    }

    await this.page.evaluate(() => {
      window.open = (url?: string | URL): Window | null => {
        if (url) {
          window.location.href = String(url);
        }
        return window;
      };
    });
    await this.page
      .locator('[data-smoke-detail-target="true"]')
      .first()
      .click({ force: true, timeout: 5_000 })
      .catch(() => undefined);
    return true;
  }

  /** 等待详情路由完成加载。 */
  async waitForDetailReady(): Promise<boolean> {
    return this.page
      .waitForURL(/\/detail(?:\?|$)/, { timeout: 20_000 })
      .then(() => true)
      .catch(() => false);
  }

  /** 发现详情页可见快捷导航菜单。 */
  async discoverMenuItems(): Promise<string[]> {
    return this.page.evaluate(() => {
      const normalize = (text: string | null | undefined): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      return Array.from(
        document.querySelectorAll(
          '.anchor-nav-sidebar .ant-anchor-link-title, .anchor-nav-sidebar .ant-anchor-link a'
        )
      )
        .filter(
          (item) =>
            item instanceof HTMLElement &&
            item.offsetHeight > 0 &&
            item.offsetWidth > 0 &&
            normalize(item.textContent).length > 0
        )
        .map((item) => normalize(item.textContent))
        .filter((item, index, list) => list.indexOf(item) === index);
    });
  }

  /** 点击详情页指定快捷导航菜单。 */
  async clickMenuItem(label: string): Promise<boolean> {
    const item = this.page
      .locator('.anchor-nav-sidebar .ant-anchor-link-title')
      .filter({ hasText: label })
      .first();
    if ((await item.count()) === 0) {
      return false;
    }
    await item.click({ timeout: 4_000 }).catch(() => undefined);
    await this.page.waitForTimeout(1_500);
    return true;
  }

  /** 发现详情页全部可见子页签。 */
  async discoverVisibleTabs(): Promise<DetailIndexedItem[]> {
    return this.page.evaluate(() => {
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      return Array.from(
        document.querySelectorAll('.detail-container .switch-tab .tab-item')
      )
        .filter(
          (item) =>
            item instanceof HTMLElement &&
            item.offsetHeight > 0 &&
            item.offsetWidth > 0
        )
        .map((item, index) => ({
          index,
          label: normalize(item.textContent)
        }))
        .filter((item) => item.label.length > 0);
    });
  }

  /** 点击指定索引的详情子页签。 */
  async clickVisibleTab(index: number): Promise<boolean> {
    return this.page.evaluate((targetIndex) => {
      const items = Array.from(
        document.querySelectorAll('.detail-container .switch-tab .tab-item')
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

  /** 发现详情页全部可见表头筛选触发器。 */
  async discoverVisibleFilterTriggers(): Promise<DetailIndexedItem[]> {
    return this.page.evaluate(() => {
      const normalize = (text: string | null | undefined): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      return Array.from(
        document.querySelectorAll('.detail-container .ant-table-filter-trigger')
      )
        .filter(
          (item) =>
            item instanceof HTMLElement &&
            item.offsetHeight > 0 &&
            item.offsetWidth > 0
        )
        .map((item, index) => {
          const header = item.closest('th');
          return {
            index,
            label: normalize(header?.textContent) || `筛选${index + 1}`
          };
        });
    });
  }

  /** 打开指定索引的详情表头筛选。 */
  async clickVisibleFilterTrigger(index: number): Promise<boolean> {
    return this.page.evaluate((targetIndex) => {
      const items = Array.from(
        document.querySelectorAll('.detail-container .ant-table-filter-trigger')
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

  /** 发现详情页安全的只读或导出动作。 */
  async discoverSafeActions(): Promise<DetailIndexedItem[]> {
    return this.page.evaluate(() => {
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const matcher =
        /^(来源|关联信息|更多|展开|收起|表格|图表|分析|全部)$/;
      return Array.from(
        document.querySelectorAll(
          '.detail-container button, .detail-container a, .detail-container [role="button"], .detail-container .ant-btn, .detail-container .link'
        )
      )
        .filter((item) => {
          if (!(item instanceof HTMLElement)) {
            return false;
          }
          return (
            item.offsetHeight > 0 &&
            item.offsetWidth > 0 &&
            matcher.test(normalize(item.textContent))
          );
        })
        .map((item, index) => ({
          index,
          label: normalize(item.textContent)
        }));
    });
  }

  /** 点击指定索引的详情安全动作。 */
  async clickSafeAction(index: number): Promise<boolean> {
    return this.page.evaluate((targetIndex) => {
      const normalize = (text: string | null | undefined): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const matcher =
        /^(来源|关联信息|更多|展开|收起|表格|图表|分析|全部)$/;
      const items = Array.from(
        document.querySelectorAll(
          '.detail-container button, .detail-container a, .detail-container [role="button"], .detail-container .ant-btn, .detail-container .link'
        )
      ).filter(
        (item) =>
          item instanceof HTMLElement &&
          item.offsetHeight > 0 &&
          item.offsetWidth > 0 &&
          matcher.test(normalize(item.textContent))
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

  /** 点击指定详情区块标题附近唯一的导出按钮。 */
  async clickExportForSection(title: string): Promise<string | null> {
    return this.page.evaluate((targetTitle) => {
      const normalize = (text: string | null | undefined): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const titles = Array.from(
        document.querySelectorAll(
          '.detail-container h1, .detail-container h2, .detail-container h3, .detail-container h4, .detail-container .title, .detail-container .name, .detail-container [class*="font-honor"]'
        )
      ).filter(
        (item) =>
          item instanceof HTMLElement &&
          item.offsetHeight > 0 &&
          normalize(item.textContent).includes(targetTitle)
      );
      for (const titleElement of titles) {
        let container = titleElement.parentElement;
        let depth = 0;
        while (
          container &&
          !container.matches('.detail-container') &&
          depth < 6
        ) {
          const button = Array.from(
            container.querySelectorAll('button, .ant-btn, [role="button"]')
          ).find(
            (item) =>
              item instanceof HTMLElement &&
              item.offsetHeight > 0 &&
              item.offsetWidth > 0 &&
              item.offsetWidth < 180 &&
              /导出/.test(normalize(item.textContent))
          );
          if (button instanceof HTMLElement) {
            ['mousedown', 'mouseup', 'click'].forEach((type) => {
              button.dispatchEvent(
                new MouseEvent(type, {
                  bubbles: true,
                  cancelable: true,
                  view: window
                })
              );
            });
            return normalize(button.textContent);
          }
          container = container.parentElement;
          depth += 1;
        }
      }
      return null;
    }, title);
  }

  /** 判断指定详情区块标题附近是否存在子页签。 */
  async hasTabsForSection(title: string): Promise<boolean> {
    return this.page.evaluate((targetTitle) => {
      const normalize = (text: string | null | undefined): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const titles = Array.from(
        document.querySelectorAll(
          '.detail-container h1, .detail-container h2, .detail-container h3, .detail-container h4, .detail-container .title, .detail-container .name, .detail-container [class*="font-honor"]'
        )
      ).filter(
        (item) =>
          item instanceof HTMLElement &&
          item.offsetHeight > 0 &&
          normalize(item.textContent).includes(targetTitle)
      );
      for (const titleElement of titles) {
        let container = titleElement.parentElement;
        let depth = 0;
        while (
          container &&
          !container.matches('.detail-container') &&
          depth < 6
        ) {
          if (container.querySelector('.switch-tab .tab-item')) {
            return true;
          }
          container = container.parentElement;
          depth += 1;
        }
      }
      return false;
    }, title);
  }

  /** 点击指定详情子页签所在区块的导出按钮。 */
  async clickExportForActiveTab(label: string): Promise<string | null> {
    return this.page.evaluate((targetLabel) => {
      const normalize = (text: string | null | undefined): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const tabs = Array.from(
        document.querySelectorAll('.detail-container .switch-tab .tab-item')
      ).filter(
        (item) =>
          item instanceof HTMLElement &&
          item.offsetHeight > 0 &&
          item.offsetWidth > 0
      );
      const tab =
        tabs.find(
          (item) =>
            item.classList.contains('active') &&
            normalize(item.textContent).includes(targetLabel)
        ) ??
        tabs.find((item) =>
          normalize(item.textContent).includes(targetLabel)
        );
      if (!(tab instanceof HTMLElement)) {
        return null;
      }

      let container = tab.parentElement;
      let depth = 0;
      while (
        container &&
        !container.matches('.detail-container') &&
        depth < 6
      ) {
        const button = Array.from(
          container.querySelectorAll('button, .ant-btn, [role="button"]')
        ).find(
          (item) =>
            item instanceof HTMLElement &&
            item.offsetHeight > 0 &&
            item.offsetWidth > 0 &&
            item.offsetWidth < 180 &&
            /导出/.test(normalize(item.textContent))
        );
        if (button instanceof HTMLElement) {
          ['mousedown', 'mouseup', 'click'].forEach((type) => {
            button.dispatchEvent(
              new MouseEvent(type, {
                bubbles: true,
                cancelable: true,
                view: window
              })
            );
          });
          return normalize(button.textContent);
        }
        container = container.parentElement;
        depth += 1;
      }
      return null;
    }, label);
  }

  /** 点击当前详情页内首个安全的只读操作。 */
  async clickFirstReadOnlyAction(): Promise<string | null> {
    return this.page.evaluate(() => {
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const matcher = /^(查看|详情|更多|来源|关联信息)$/;
      const candidates = Array.from(
        document.querySelectorAll('button, a, [role="button"], .link')
      ).filter(
        (item) =>
          item instanceof HTMLElement &&
          item.offsetHeight > 0 &&
          item.offsetWidth > 0 &&
          matcher.test(normalize(item.innerText || item.textContent))
      );
      const target = candidates[0];
      if (!(target instanceof HTMLElement)) {
        return null;
      }
      const label = normalize(target.innerText || target.textContent);
      ['mousedown', 'mouseup', 'click'].forEach((type) => {
        target.dispatchEvent(
          new MouseEvent(type, {
            bubbles: true,
            cancelable: true,
            view: window
          })
        );
      });
      return label;
    });
  }

  /** 关闭详情页当前可见弹层。 */
  async closeOverlays(): Promise<void> {
    await this.interactions.closeOverlays();
  }
}
