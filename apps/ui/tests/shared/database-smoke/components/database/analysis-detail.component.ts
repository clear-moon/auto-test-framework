import type { Locator, Page, Request } from '@playwright/test';
import { DatabaseInteractions } from './database-interactions.component.js';

/**
 * 图表分析深层下钻组件，负责图表详情、表格页签、导出和关联分析页。
 */
export class AnalysisDetailComponent {
  constructor(
    private readonly page: Page,
    private readonly interactions: DatabaseInteractions,
    /** 当前业务接口段来源（由 DatabasePage 在进库时注入），用于等分析页数据接口突发。 */
    private readonly apiSegProvider: () => string | null = () => null
  ) {}

  /** 判断图表卡片是否存在可下钻标题。 */
  async hasChartDetail(title: string): Promise<boolean> {
    return this.chartDetailLocator(title)
      .isVisible()
      .catch(() => false);
  }

  /** 打开指定图表卡片的详情页。 */
  async openChartDetail(title: string): Promise<boolean> {
    const titleLocator = this.chartDetailLocator(title);
    if (
      !(await titleLocator
        .waitFor({ state: 'visible', timeout: 20_000 })
        .then(() => true)
        .catch(() => false))
    ) {
      return false;
    }

    const targetUrl =
      await this.interactions.clickAndCaptureOpenUrl(titleLocator);
    if (!targetUrl) {
      return false;
    }

    await this.openAnalysisUrl(targetUrl);
    return true;
  }

  /** 读取当前表格可见页签。 */
  async getTableTabLabels(): Promise<string[]> {
    // 表格为异步渲染：读页签前先等表格容器出现（元素等待，出现即返回）。
    if (!(await this.waitForAnalysisTable())) {
      return [];
    }
    const tabs = this.page.locator('.table-container .stat-tab');
    const labels: string[] = [];
    for (let index = 0; index < (await tabs.count()); index += 1) {
      const tab = tabs.nth(index);
      if (await tab.isVisible().catch(() => false)) {
        const label = (await tab.innerText()).replace(/\s+/g, ' ').trim();
        if (label) {
          labels.push(label);
        }
      }
    }
    return labels;
  }

  /** 判断当前页面是否存在分析表格（短等，等表格容器渲染）。 */
  async hasTable(): Promise<boolean> {
    return this.waitForAnalysisTable(5_000);
  }

  /** 切换当前表格页签。 */
  async clickTableTab(label: string): Promise<boolean> {
    const tab = this.page
      .locator('.table-container .stat-tab')
      .filter({ hasText: label })
      .first();
    if (!(await tab.isVisible().catch(() => false))) {
      return false;
    }
    await tab.click({ timeout: 5_000 });
    await this.interactions.waitForUiSettle(5_000);
    // 切页签会拉该页签的表格数据接口：等这批请求发完再收尾，避免接口落在操作窗口之外。
    await this.waitForAnalysisApiQuiet();
    return true;
  }

  /** 触发当前表格导出。 */
  async exportTable(): Promise<boolean> {
    // 表格异步渲染时导出入口可能尚未挂载：先等表格容器出现再找按钮。
    if (!(await this.waitForAnalysisTable())) {
      return false;
    }
    const button = this.page.locator('.table-container .btn-item').first();
    if (!(await button.isVisible().catch(() => false))) {
      return false;
    }
    const downloadPromise = this.armDownload();
    await button.click({ timeout: 5_000 });
    // 导出后等加载遮罩消失，再等导出接口这一批请求发完（不再固定 12s 盲等）。
    await this.interactions.waitForUiSettle(12_000);
    await this.waitForAnalysisApiQuiet();
    await downloadPromise;
    return true;
  }

  /** 打开当前表格首个关联分析链接。 */
  async openFirstTableLink(): Promise<boolean> {
    let link: Locator | null = null;
    for (let attempt = 0; attempt < 6 && !link; attempt += 1) {
      link = await this.markFirstInteractiveTableText();
      if (!link) {
        // 关联分析入口在表格行内异步渲染：等行元素出现再重试（出现即返回），替代原 2s 固定等待。
        await this.page
          .locator(
            '.table-container .ant-table-row, .table-container .el-table__row'
          )
          .first()
          .waitFor({ state: 'visible', timeout: 2_000 })
          .catch(() => undefined);
      }
    }
    if (!link) {
      return false;
    }

    try {
      const targetUrl = await this.interactions.clickAndCaptureOpenUrl(link);
      if (!targetUrl) {
        return false;
      }

      await this.openAnalysisUrl(targetUrl);
      return true;
    } finally {
      await this.page
        .evaluate(() => {
          document
            .querySelectorAll('[data-database-smoke-link="true"]')
            .forEach((item) =>
              item.removeAttribute('data-database-smoke-link')
            );
        })
        .catch(() => undefined);
    }
  }

  /** 判断当前分析页是否存在维度导出入口（短等，等异步渲染）。 */
  async hasDimensionExport(): Promise<boolean> {
    return this.isVisibleWithin(this.page.locator('.chart-export').first(), 5_000);
  }

  /** 判断当前分析页是否存在分析维度选择入口（短等，等异步渲染）。 */
  async hasDimensionsPopup(): Promise<boolean> {
    return this.isVisibleWithin(this.dimensionsPopupTrigger(), 5_000);
  }

  /** 打开分析维度弹层并勾选全部维度。 */
  async enableAllDimensions(): Promise<boolean> {
    const trigger = this.dimensionsPopupTrigger();
    if (!(await trigger.isVisible().catch(() => false))) {
      return false;
    }
    await this.dispatchClick(trigger);

    const content = this.page.locator('.checkbox-content').first();
    if (
      !(await content
        .waitFor({ state: 'visible', timeout: 5_000 })
        .then(() => true)
        .catch(() => false))
    ) {
      return false;
    }

    const checkbox = content
      .locator('.checkbox-all .ant-checkbox input')
      .first();
    if (!(await checkbox.isChecked().catch(() => false))) {
      await this.dispatchClick(
        content.locator('.checkbox-all .ant-checkbox-wrapper').first()
      );
    }
    await this.page.keyboard.press('Escape').catch(() => undefined);
    // 全选维度会触发分析页重新拉数：等这批请求发完（不再固定 8s 盲等）。
    await this.interactions.waitForUiSettle(8_000);
    await this.waitForAnalysisApiQuiet();
    return true;
  }

  /** 打开维度导出弹层并确认导出。 */
  async exportDimensions(): Promise<boolean> {
    const button = this.page.locator('.chart-export').first();
    if (!(await button.isVisible().catch(() => false))) {
      return false;
    }
    await button.click({ timeout: 5_000 });

    const confirm = this.page.locator('.table-export-container .btns').last();
    if (
      !(await confirm
        .waitFor({ state: 'visible', timeout: 8_000 })
        .then(() => true)
        .catch(() => false))
    ) {
      return false;
    }
    const downloadPromise = this.armDownload();
    await confirm.click({ timeout: 5_000 });
    // 确认导出后等导出接口这一批请求发完（不再固定 8s 盲等）。
    await this.interactions.waitForUiSettle(8_000);
    await this.waitForAnalysisApiQuiet();
    await downloadPromise;
    return true;
  }

  /** 读取当前分析页可见的图表下钻标题。 */
  async getChartDetailTitles(max = 2): Promise<string[]> {
    const titles: string[] = [];
    const locator = this.page.locator('.chart-title.is-href');
    for (let index = 0; index < (await locator.count()); index += 1) {
      const item = locator.nth(index);
      if (!(await item.isVisible().catch(() => false))) {
        continue;
      }
      const title = (await item.innerText()).replace(/\s+/g, ' ').trim();
      if (title && !titles.includes(title)) {
        titles.push(title);
      }
      if (titles.length >= max) {
        break;
      }
    }
    return titles;
  }

  /** 读取当前页面 URL。 */
  getCurrentUrl(): string {
    return this.page.url();
  }

  /** 跳转到保存的分析页 URL。 */
  async gotoUrl(url: string): Promise<boolean> {
    await this.openAnalysisUrl(url);
    return true;
  }

  /** 滚动到页面底部，触发延迟加载的分析维度。 */
  async scrollToBottom(): Promise<void> {
    await this.page.evaluate(() => {
      window.scrollTo(0, document.body.scrollHeight);
    });
    // 滚动后延迟加载分析维度 / 表格：等其中任一出现（出现即返回），替代原 5s 固定等待。
    await Promise.race([
      this.isVisibleWithin(this.page.locator('.chart-export').first(), 5_000),
      this.waitForAnalysisTable(5_000)
    ]);
    // 延迟加载会连带拉数据的接口：等这批请求发完再收尾。
    await this.waitForAnalysisApiQuiet();
  }

  /** 定位指定图表卡片中的可下钻标题。 */
  private chartDetailLocator(title: string) {
    return this.page
      .locator('.chart-item-box')
      .filter({ hasText: title })
      .locator('.chart-title.is-href')
      .first();
  }

  /** 定位分析维度弹层触发入口，排除列表布局切换。 */
  private dimensionsPopupTrigger(): Locator {
    return this.page
      .locator('.whole-parse-tabs .chart-column')
      .filter({ hasText: /Analysis dimension|分析维度/i })
      .first();
  }

  /** 通过 DOM 事件点击控件，规避页面遮挡和重绘。 */
  private async dispatchClick(locator: Locator): Promise<void> {
    await locator.evaluate((element) => {
      ['mousedown', 'mouseup', 'click'].forEach((type) => {
        element.dispatchEvent(
          new MouseEvent(type, {
            bubbles: true,
            cancelable: true,
            view: window
          })
        );
      });
    });
  }

  /** 标记表格内首个可见的可点击文本，供真实点击使用。 */
  private async markFirstInteractiveTableText(): Promise<Locator | null> {
    const marked = await this.page.evaluate(() => {
      const normalize = (value: string | null | undefined): string =>
        (value ?? '').replace(/\s+/g, ' ').trim();
      const headers = Array.from(
        document.querySelectorAll(
          '.table-container .ant-table-thead th, .table-container .el-table__header th'
        )
      );
      const linkHeaderIndex = headers.findIndex((header) => {
        if (!(header instanceof HTMLElement) || header.offsetHeight <= 0) {
          return false;
        }
        return /title|name|detail|category|关键词|标题|名称|详情|分类/i.test(
          normalize(header.innerText || header.textContent)
        );
      });
      const targetColumnIndex = linkHeaderIndex >= 0 ? linkHeaderIndex : 1;

      const rows = Array.from(
        document.querySelectorAll(
          '.table-container .ant-table-row, .table-container .el-table__row'
        )
      );
      for (const row of rows) {
        if (!(row instanceof HTMLElement) || row.offsetHeight <= 0) {
          continue;
        }
        const cells = Array.from(row.querySelectorAll('td'));
        const targetCells = [
          cells[targetColumnIndex],
          ...cells.filter((_, index) => index !== targetColumnIndex)
        ].filter((cell): cell is HTMLTableCellElement =>
          Boolean(cell)
        );
        for (const cell of targetCells) {
          const candidates = Array.from(
            cell.querySelectorAll('span,div,a,button')
          );
          const target = candidates.find((item) => {
            if (!(item instanceof HTMLElement)) {
              return false;
            }
            const text = (item.innerText || item.textContent || '')
              .replace(/\s+/g, ' ')
              .trim();
            const rect = item.getBoundingClientRect();
            return (
              Boolean(text) &&
              /[A-Za-z\u4e00-\u9fff]/.test(text) &&
              rect.width > 0 &&
              rect.height > 0 &&
              getComputedStyle(item).cursor === 'pointer'
            );
          });
          if (target instanceof HTMLElement) {
            target.setAttribute('data-database-smoke-link', 'true');
            return true;
          }
        }
      }
      return false;
    });

    if (!marked) {
      return null;
    }
    return this.page
      .locator('[data-database-smoke-link="true"]')
      .first();
  }

  /**
   * 跳转分析页并等就绪：页面自身路由跳转或导出下载残留可能打断本次导航（ERR_ABORTED），
   * 此处按「已在跳转」容忍，由 waitForAnalysisReady 判定是否真正到位。
   */
  private async openAnalysisUrl(targetUrl: string): Promise<void> {
    try {
      await this.page.goto(targetUrl, { waitUntil: 'domcontentloaded' });
    } catch {
      // 导航被断言为 abort 时不直接判失败，交给就绪校验。
    }
    await this.waitForAnalysisReady();
  }

  /**
   * 点击导出前先挂下载监听，返回「等下载落地」的 Promise（未触发则跳过、不失败）：
   * 导出是浏览器下载时，下载未完会打断紧随其后的页面导航（ERR_ABORTED）。
   */
  private armDownload(timeoutMs = 5_000): Promise<void> {
    return this.page
      .waitForEvent('download', { timeout: timeoutMs })
      .then(async (download) => {
        await download.path().catch(() => null);
      })
      .catch(() => undefined);
  }

  /** 元素在超时内可见即返回 true（出现即返回），用于替代固定等待。 */
  private isVisibleWithin(
    locator: Locator,
    timeoutMs: number
  ): Promise<boolean> {
    return locator
      .waitFor({ state: 'visible', timeout: timeoutMs })
      .then(() => true)
      .catch(() => false);
  }

  /** 等分析页表格容器出现（表格为异步渲染，出现即返回），超时返回 false。 */
  private waitForAnalysisTable(timeoutMs = 12_000): Promise<boolean> {
    return this.isVisibleWithin(
      this.page.locator('.table-container').first(),
      timeoutMs
    );
  }

  /**
   * 等分析页数据接口突发结束：连续 `quietMs` 无新的业务接口请求即返回（首次即安静则立即返回），
   * 上限 `timeoutMs` 兜底。替代原先「固定 4–18s 盲等」——既等到了并行发起的多个数据接口，
   * 又不把 45s 当 settle。
   */
  private async waitForAnalysisApiQuiet(
    firstRequestTimeoutMs = 3_000,
    quietMs = 1_000,
    timeoutMs = 12_000
  ): Promise<void> {
    const apiSeg = this.apiSegProvider();
    if (!apiSeg) {
      return;
    }
    const startedAt = Date.now();
    const deadline = startedAt + timeoutMs;
    let lastRequestAt: number | null = null;
    const onRequest = (request: Request): void => {
      if (request.url().includes(apiSeg)) {
        lastRequestAt = Date.now();
      }
    };
    this.page.on('request', onRequest);
    try {
      // 先等首个业务请求（纯前端操作等满 firstRequestTimeoutMs 即返回，不空等）。
      while (lastRequestAt === null && Date.now() - startedAt < firstRequestTimeoutMs) {
        await this.page.waitForTimeout(100);
      }
      // 多波数据（先图表配置、后维度聚合）会分批发起：等连续 quietMs 无新请求才算收尾。
      while (
        lastRequestAt !== null &&
        Date.now() < deadline &&
        Date.now() - (lastRequestAt as number) < quietMs
      ) {
        await this.page.waitForTimeout(100);
      }
    } finally {
      this.page.off('request', onRequest);
    }
  }

  /** 等待当前分析页面主体渲染完成。 */
  private async waitForAnalysisReady(): Promise<void> {
    await this.page
      .locator('.chart-detail-page, .chart-list, .table-container')
      .first()
      .waitFor({ state: 'visible', timeout: 30_000 });
    // 主体可见后再等分析页数据接口（下拉/概览/趋势等）发完，替代原 4s 固定等待。
    await this.waitForAnalysisApiQuiet();
  }
}
