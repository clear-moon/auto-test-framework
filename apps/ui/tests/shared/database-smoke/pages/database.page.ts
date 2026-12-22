import { expect, type Page, type Request } from '@playwright/test';
import { AnalysisDetailComponent } from '../components/database/analysis-detail.component.js';
import { AdvancedSearchComponent } from '../components/database/advanced-search.component.js';
import { ChartAnalysisComponent } from '../components/database/chart-analysis.component.js';
import {
  API_NAV_TIMEOUT_MS,
  DatabaseInteractions,
  waitForBusyGone as waitForPageBusyGone,
  waitForNextApi,
  type WaitForNextApiOptions
} from '../components/database/database-interactions.component.js';
import { DataTableComponent } from '../components/database/data-table.component.js';
import { DetailPageComponent } from '../components/database/detail-page.component.js';
import { ExportAndSidePanelComponent } from '../components/database/export-and-side-panel.component.js';
import { ExportDialogComponent } from '../components/database/export-dialog.component.js';
import { FilterPanelComponent } from '../components/database/filter-panel.component.js';
import { PivotAnalysisComponent } from '../components/database/pivot-analysis.component.js';
import type { DatabaseSmokeProfile } from '../models/database-smoke.model.js';
import { getDatabaseSmokeUiText } from '../models/database-smoke.ui.js';

/**
 * 数据库模块入口页面对象，负责导航、就绪校验和能力组件装配。
 */
export class DatabasePage {
  readonly interactions: DatabaseInteractions;
  readonly analysis: AnalysisDetailComponent;
  readonly filters: FilterPanelComponent;
  readonly table: DataTableComponent;
  readonly detail: DetailPageComponent;
  readonly advancedSearch: AdvancedSearchComponent;
  readonly chart: ChartAnalysisComponent;
  readonly pivot: PivotAnalysisComponent;
  readonly exportAndSidePanel: ExportAndSidePanelComponent;
  readonly exportDialog: ExportDialogComponent;

  /** 本次进库的 Profile（goto 时注入），供分析子组件等业务接口使用。 */
  private profile?: DatabaseSmokeProfile;

  constructor(readonly page: Page) {
    this.interactions = new DatabaseInteractions(page);
    this.analysis = new AnalysisDetailComponent(
      page,
      this.interactions,
      () => this.profile?.apiSeg ?? null
    );
    this.filters = new FilterPanelComponent(page, this.interactions);
    this.table = new DataTableComponent(page, this.interactions);
    this.detail = new DetailPageComponent(page, this.interactions);
    this.advancedSearch = new AdvancedSearchComponent(page, this.interactions);
    this.chart = new ChartAnalysisComponent(page, this.interactions);
    this.pivot = new PivotAnalysisComponent(page, this.interactions);
    this.exportAndSidePanel = new ExportAndSidePanelComponent(
      page,
      this.interactions
    );
    this.exportDialog = new ExportDialogComponent(page);
  }

  /**
   * 打开目标数据库页面：先挂主列表接口监听再导航，未命中交给 expectReady 就绪校验，不再固定 8s 盲等。
   */
  async goto(profile: DatabaseSmokeProfile): Promise<void> {
    this.profile = profile;
    const listRequestPromise = waitForNextApi(this.page, {
      apiSeg: profile.apiSeg,
      hints: [profile.listEndpoint],
      timeoutMs: API_NAV_TIMEOUT_MS
    });
    await this.page.goto(profile.path, { waitUntil: 'domcontentloaded' });
    await listRequestPromise;
  }

  /**
   * 校验目标数据库页面已进入可用状态。
   */
  async expectReady(profile: DatabaseSmokeProfile): Promise<void> {
    await expect(this.page).toHaveURL(
      new RegExp(this.escapeRegExp(profile.path))
    );
    await expect(this.page.locator('body')).toContainText(profile.pageTitle, {
      timeout: 30_000
    });
    // 就绪必需项：进库后搜索按钮必须可用。给显式上限（页面渲染慢时不误判），出现即通过。
    await expect(
      this.page
        .getByRole('button', {
          name: getDatabaseSmokeUiText(profile.locale).searchButtonPattern
        })
        .first()
    ).toBeVisible({ timeout: 20_000 });
  }

  /** 等待页面加载遮罩消失（等接口 / 渲染稳定）。 */
  async waitForUiSettle(timeout = 8_000): Promise<void> {
    await this.interactions.waitForUiSettle(timeout);
  }

  /** 等待页面加载遮罩消失；当前无遮罩立即返回，超时不抛错。 */
  async waitForBusyGone(timeoutMs = 8_000): Promise<void> {
    await waitForPageBusyGone(this.page, timeoutMs);
  }

  /**
   * 在当前标签页挂「下一次业务接口」监听（调用时立即挂上，调用方随后 click 再 await 结果）。
   * 超时 / 未命中返回 null，由调用方决定是否转 warning / error。
   */
  waitForNextApi(options: WaitForNextApiOptions): Promise<Request | null> {
    return waitForNextApi(this.page, options);
  }

  /** 等待任一弹层出现（modal / drawer / 下载记录面板）。 */
  async waitForOverlayVisible(timeoutMs = 5_000): Promise<boolean> {
    return this.interactions.waitForOverlayVisible(timeoutMs);
  }

  /** 关闭当前所有可见弹出层。 */
  async closeOverlays(profile?: DatabaseSmokeProfile): Promise<void> {
    await this.interactions.closeOverlays(
      getDatabaseSmokeUiText(profile?.locale).overlayDismissPattern
    );
  }

  /** 读取当前页面可见的 error toast。 */
  async collectErrorToasts(): Promise<string[]> {
    return this.interactions.collectErrorToasts();
  }

  /** 转义字符串，供 URL 正则匹配使用。 */
  private escapeRegExp(value: string): string {
    return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }
}
