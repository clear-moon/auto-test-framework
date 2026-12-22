import type { Page } from '@playwright/test';
import type { DatabaseSmokeProfile } from '../../models/database-smoke.model.js';
import { getDatabaseSmokeUiText } from '../../models/database-smoke.ui.js';
import { DatabaseInteractions } from './database-interactions.component.js';

/** 页面自动发现的子表下钻入口。 */
export interface DatabaseSubTableTarget {
  index: number;
  label: string;
}

/** 列表中的可遍历控件。 */
export interface DatabaseIndexedTarget {
  index: number;
  label: string;
}

/** 列表接口结果摘要。 */
export interface DatabaseListResponseSummary {
  error: string | null;
  total: number | null;
  rows: number | null;
}

/**
 * 数据库列表组件，负责搜索、排序、分页、浏览维和子表下钻。
 */
export class DataTableComponent {
  constructor(
    private readonly page: Page,
    private readonly interactions: DatabaseInteractions
  ) {}

  /**
   * 点击搜索并等待主列表接口，返回超时或控件缺失说明。
   */
  async search(
    profile: DatabaseSmokeProfile,
    endpoint = profile.listEndpoint
  ): Promise<string | null> {
    const summary = await this.searchSummary(profile, endpoint);
    return summary.error;
  }

  /** 执行搜索并返回列表接口的总数和行数摘要。 */
  async searchSummary(
    profile: DatabaseSmokeProfile,
    endpoint = profile.listEndpoint
  ): Promise<DatabaseListResponseSummary> {
    const uiText = getDatabaseSmokeUiText(profile.locale);
    return this.inspectEndpointResponse(profile, endpoint, async () =>
      this.interactions.clickText(uiText.searchButtonLabel, {
        maxWidth: 160,
        last: true
      })
    );
  }

  /**
   * 在动作期间等待目标库主列表接口，避免固定等待掩盖请求错误。
   */
  async withListResponse(
    profile: DatabaseSmokeProfile,
    action: () => Promise<boolean>
  ): Promise<string | null> {
    return this.withEndpointResponse(profile, profile.listEndpoint, action);
  }

  /**
   * 在动作期间等待指定列表端点，供同一数据库的多个列表视图复用。
   */
  async withEndpointResponse(
    profile: DatabaseSmokeProfile,
    endpoint: string,
    action: () => Promise<boolean>
  ): Promise<string | null> {
    const result = await this.inspectEndpointResponse(
      profile,
      endpoint,
      action
    );
    return result.error;
  }

  /**
   * 在动作期间等待指定列表接口，并解析数量和行数摘要。
   */
  async inspectEndpointResponse(
    profile: DatabaseSmokeProfile,
    endpoint: string,
    action: () => Promise<boolean>
  ): Promise<DatabaseListResponseSummary> {
    // 只匹配动作后新发起的请求，避免误收动作前仍在途的旧响应。
    const requestPromise = this.page
      .waitForRequest(
        (request) =>
          request.url().includes(profile.apiSeg) &&
          request.url().includes(endpoint),
        { timeout: 45_000 }
      )
      .catch(() => null);

    const clicked = await action();
    if (!clicked) {
      // 未点中操作控件时立即返回，不再空等满 45s；后台监听自行超时并被吞掉。
      void requestPromise;
      return {
        error: '未触发列表操作',
        total: null,
        rows: null
      };
    }
    const requestResult = await requestPromise;
    if (!requestResult) {
      return {
        error: '主列表接口 45s 无响应',
        total: null,
        rows: null
      };
    }

    const responseResult = await requestResult.response();
    if (!responseResult) {
      return {
        error: '主列表接口无响应',
        total: null,
        rows: null
      };
    }

    const body = await responseResult.json().catch(() => null);
    return {
      error: null,
      total: this.readNumericField(body, [
        'total',
        'count',
        'total_count',
        'totalCount'
      ]),
      rows: this.readRowsLength(body)
    };
  }

  /** 读取页面当前展示的数据库总数。 */
  async readVisibleTotal(): Promise<number | null> {
    const text = await this.page
      .locator(
        '.database-header .subtitle, .ant-pagination-total-text, .el-pagination__total'
      )
      .first()
      .textContent()
      .catch(() => null);
    if (!text) {
      return null;
    }
    const matched = text.replace(/,/g, '').match(/\d+/);
    return matched ? Number(matched[0]) : null;
  }

  /** 等待页面总数更新到接口返回值，超时后返回最后一次读取结果。 */
  async waitForVisibleTotal(
    expected: number | null,
    timeout = 15_000
  ): Promise<number | null> {
    const deadline = Date.now() + timeout;
    let current = await this.readVisibleTotal();
    while (
      expected !== null &&
      current !== expected &&
      Date.now() < deadline
    ) {
      await this.page.waitForTimeout(500);
      current = await this.readVisibleTotal();
    }
    return current;
  }

  /** 判断指定文本是否出现在当前列表数据行中。 */
  async hasTextInRows(value: string): Promise<boolean> {
    if (!value) {
      return false;
    }
    return this.page.evaluate((target) => {
      const normalize = (text: string | null | undefined): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      return Array.from(
        document.querySelectorAll('.ant-table-tbody tr.ant-table-row, tbody tr')
      ).some(
        (row) =>
          row instanceof HTMLElement &&
          row.offsetHeight > 0 &&
          normalize(row.textContent).includes(target)
      );
    }, value);
  }

  /** 发现当前页面可排序表头名称。 */
  async discoverSortableHeaders(): Promise<string[]> {
    return this.page.evaluate(() => {
      const normalize = (text: string | null | undefined): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const headers = Array.from(
        document.querySelectorAll('.ant-table-thead th, thead th')
      ).filter(
        (header) =>
          header instanceof HTMLElement &&
          header.offsetParent !== null &&
          (header.className.includes('has-sorters') ||
            header.querySelector('.caret-wrapper'))
      );
      return headers.map((header) =>
        normalize(header.textContent).split(' ')[0].slice(0, 10)
      );
    });
  }

  /** 点击指定索引的可排序表头。 */
  async clickSortHeader(index: number): Promise<boolean> {
    return this.page.evaluate((targetIndex) => {
      const headers = Array.from(
        document.querySelectorAll('.ant-table-thead th, thead th')
      ).filter(
        (header) =>
          header instanceof HTMLElement &&
          header.offsetParent !== null &&
          (header.className.includes('has-sorters') ||
            Boolean(header.querySelector('.caret-wrapper')))
      );
      const header = headers[targetIndex];
      if (!(header instanceof HTMLElement)) {
        return false;
      }

      ['mousedown', 'mouseup', 'click'].forEach((type) => {
        header.dispatchEvent(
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

  /** 发现当前列表可见的表头筛选触发器。 */
  async discoverFilterTriggers(): Promise<DatabaseIndexedTarget[]> {
    return this.page.evaluate(() => {
      const normalize = (text: string | null | undefined): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      return Array.from(
        document.querySelectorAll('.ant-table-filter-trigger')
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

  /** 打开指定索引的表头筛选触发器。 */
  async clickFilterTrigger(index: number): Promise<boolean> {
    return this.page.evaluate((targetIndex) => {
      const items = Array.from(
        document.querySelectorAll('.ant-table-filter-trigger')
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

  /** 发现列表行中的安全只读入口。 */
  async discoverRowActions(
    profile: DatabaseSmokeProfile,
    maxActions = 8
  ): Promise<DatabaseIndexedTarget[]> {
    const rowActionSource = getDatabaseSmokeUiText(
      profile.locale
    ).rowActionPattern.source;
    return this.page.evaluate(({ limit, matcherSource }) => {
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const matcher = new RegExp(matcherSource, 'i');
      return Array.from(
        document.querySelectorAll(
          '.ant-table-tbody button, .ant-table-tbody a, .ant-table-tbody [role="button"], .ant-table-tbody .link'
        )
      )
        .filter(
          (item) =>
            item instanceof HTMLElement &&
            item.offsetHeight > 0 &&
            item.offsetWidth > 0 &&
            matcher.test(normalize(item.innerText || item.textContent))
        )
        .slice(0, limit)
        .map((item, index) => ({
          index,
          label: normalize(item.textContent)
        }));
    }, { limit: maxActions, matcherSource: rowActionSource });
  }

  /** 点击指定索引的列表行安全入口。 */
  async clickRowAction(
    profile: DatabaseSmokeProfile,
    index: number
  ): Promise<boolean> {
    const rowActionSource = getDatabaseSmokeUiText(
      profile.locale
    ).rowActionPattern.source;
    return this.page.evaluate(({ targetIndex, matcherSource }) => {
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const matcher = new RegExp(matcherSource, 'i');
      const items = Array.from(
        document.querySelectorAll(
          '.ant-table-tbody button, .ant-table-tbody a, .ant-table-tbody [role="button"], .ant-table-tbody .link'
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
    }, { targetIndex: index, matcherSource: rowActionSource });
  }

  /** 发现列表弹层中的可见子页签。 */
  async discoverOverlayTabs(): Promise<DatabaseIndexedTarget[]> {
    return this.page.evaluate(() => {
      const normalize = (text: string | null | undefined): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      return Array.from(
        document.querySelectorAll(
          '.ant-drawer .switch-tab .tab-item, .ant-modal .switch-tab .tab-item'
        )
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

  /** 点击列表弹层中的指定子页签。 */
  async clickOverlayTab(index: number): Promise<boolean> {
    return this.page.evaluate((targetIndex) => {
      const items = Array.from(
        document.querySelectorAll(
          '.ant-drawer .switch-tab .tab-item, .ant-modal .switch-tab .tab-item'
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

  /** 点击列表弹层中首个可见导出按钮。 */
  async clickOverlayExport(
    profile: DatabaseSmokeProfile
  ): Promise<string | null> {
    const exportSource = getDatabaseSmokeUiText(
      profile.locale
    ).overlayExportPattern.source;
    return this.page.evaluate((matcherSource) => {
      const normalize = (text: string | null | undefined): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const matcher = new RegExp(matcherSource, 'i');
      const target = Array.from(
        document.querySelectorAll(
          '.ant-drawer button, .ant-modal button, .ant-drawer .ant-btn, .ant-modal .ant-btn'
        )
      ).find(
        (item) =>
          item instanceof HTMLElement &&
          item.offsetHeight > 0 &&
          item.offsetWidth > 0 &&
          matcher.test(normalize(item.textContent))
      );
      if (!(target instanceof HTMLElement)) {
        return null;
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
      return normalize(target.textContent);
    }, exportSource);
  }

  /** 点击列表下一页。 */
  async clickNextPage(): Promise<boolean> {
    return this.page.evaluate(() => {
      const button = document.querySelector(
        '.ant-pagination-next button, .el-pagination .btn-next'
      );
      if (
        !(button instanceof HTMLElement) ||
        button.hasAttribute('disabled') ||
        button.getAttribute('aria-disabled') === 'true'
      ) {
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
    });
  }

  /** 发现列表中的“按 XX 浏览”页签。 */
  async discoverBrowseTabs(
    profile: DatabaseSmokeProfile
  ): Promise<string[]> {
    const browseSource = getDatabaseSmokeUiText(
      profile.locale
    ).browseTabPattern.source;
    return this.page.evaluate((matcherSource) => {
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const matcher = new RegExp(matcherSource, 'i');
      return Array.from(document.querySelectorAll('.tab-item'))
        .filter(
          (tab) =>
            tab instanceof HTMLElement &&
            tab.offsetHeight > 0 &&
            matcher.test(normalize(tab.textContent))
        )
        .map((tab) => normalize(tab.textContent));
    }, browseSource);
  }

  /** 点击指定浏览维页签。 */
  async clickBrowseTab(label: string): Promise<boolean> {
    return this.interactions.clickTab(label);
  }

  /** 在当前可见数据行中查找真实可点击的计数单元格。 */
  async discoverSubTableTargets(
    maxColumns: number
  ): Promise<DatabaseSubTableTarget[]> {
    return this.page.evaluate((limit) => {
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const rows = Array.from(
        document.querySelectorAll('.ant-table-tbody tr.ant-table-row, tbody tr')
      ).filter(
        (row) =>
          row instanceof HTMLElement &&
          normalize(row.textContent).length > 4 &&
          row.querySelectorAll('td').length > 3
      );
      const row = rows[0];
      if (!(row instanceof HTMLElement)) {
        return [];
      }

      const cells = Array.from(row.querySelectorAll('td'));
      const result: Array<{ index: number; label: string }> = [];
      cells.slice(0, limit).forEach((cell, index) => {
        const candidate =
          cell.querySelector(
            'a, button, [role="button"], .link, .ant-btn-link, span span'
          ) ??
          (cell.firstElementChild instanceof HTMLElement &&
          getComputedStyle(cell.firstElementChild).cursor === 'pointer'
            ? cell.firstElementChild
            : null);
        if (
          candidate instanceof HTMLElement &&
          candidate.offsetHeight > 0 &&
          candidate.offsetWidth > 0
        ) {
          result.push({
            index,
            label: normalize(cell.textContent).slice(0, 24)
          });
        }
      });
      return result;
    }, maxColumns);
  }

  /** 点击指定索引的子表计数单元格。 */
  async clickSubTableTarget(index: number): Promise<boolean> {
    return this.page.evaluate((cellIndex) => {
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const rows = Array.from(
        document.querySelectorAll('.ant-table-tbody tr.ant-table-row, tbody tr')
      ).filter(
        (row) =>
          row instanceof HTMLElement &&
          normalize(row.textContent).length > 4 &&
          row.querySelectorAll('td').length > 3
      );
      const row = rows[0];
      if (!(row instanceof HTMLElement)) {
        return false;
      }

      const cell = row.querySelectorAll('td')[cellIndex];
      const candidate =
        cell?.querySelector(
          'a, button, [role="button"], .link, .ant-btn-link, span span'
        ) ?? cell?.firstElementChild;
      if (!(candidate instanceof HTMLElement)) {
        return false;
      }

      ['mousedown', 'mouseup', 'click'].forEach((type) => {
        candidate.dispatchEvent(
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

  /**
   * 从接口信封中递归读取常见 total 字段。
   */
  private readNumericField(value: unknown, keys: string[]): number | null {
    if (!value || typeof value !== 'object') {
      return null;
    }
    const record = value as Record<string, unknown>;
    for (const key of keys) {
      const candidate = record[key];
      if (
        typeof candidate === 'number' ||
        (typeof candidate === 'string' && /^\d+$/.test(candidate))
      ) {
        return Number(candidate);
      }
    }
    for (const nested of Object.values(record)) {
      const result = this.readNumericField(nested, keys);
      if (result !== null) {
        return result;
      }
    }
    return null;
  }

  /**
   * 从接口信封中递归读取常见行集合长度。
   */
  private readRowsLength(value: unknown): number | null {
    if (!value || typeof value !== 'object') {
      return null;
    }
    const record = value as Record<string, unknown>;
    for (const key of ['rows', 'list', 'items', 'records']) {
      if (Array.isArray(record[key])) {
        return record[key].length;
      }
    }
    for (const nested of Object.values(record)) {
      const result = this.readRowsLength(nested);
      if (result !== null) {
        return result;
      }
    }
    return null;
  }
}
