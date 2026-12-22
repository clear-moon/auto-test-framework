import type { Page } from '@playwright/test';
import type { DatabaseSmokeProfile } from '../../models/database-smoke.model.js';
import { getDatabaseSmokeUiText } from '../../models/database-smoke.ui.js';
import {
  API_NAV_TIMEOUT_MS,
  DatabaseInteractions,
  waitForBusyGone,
  waitForNextApi,
  waitForOverlayHidden,
  waitForOverlayVisible
} from './database-interactions.component.js';

/**
 * 数据库导出与周边功能组件，负责列表导出和侧栏入口。
 */
export class ExportAndSidePanelComponent {
  constructor(
    private readonly page: Page,
    private readonly interactions: DatabaseInteractions
  ) {}

  /**
   * 打开列表导出并确认弹层：等「导出数据」弹层与 export_conf / export_task 接口，
   * 不再用固定 sleep；保留「未确认则重点一次导出」的重试路径。
   */
  async exportList(profile: DatabaseSmokeProfile): Promise<boolean> {
    const uiText = getDatabaseSmokeUiText(profile.locale);
    // 导出弹层挂载时拉取 export_conf，监听先于点击挂上。
    const confRequestPromise = waitForNextApi(this.page, {
      apiSeg: profile.apiSeg,
      hints: ['export_conf'],
      timeoutMs: API_NAV_TIMEOUT_MS
    });
    if (!(await this.clickExportButton(profile))) {
      return false;
    }
    // 等引导或「导出数据」弹层出现（短超时，没有则跳过）。
    await waitForOverlayVisible(this.page, 5_000);
    if (
      uiText.exportAcknowledgement &&
      (await this.clickVisibleText(uiText.exportAcknowledgement))
    ) {
      await waitForOverlayHidden(this.page);
      await waitForOverlayVisible(this.page, 5_000);
    }
    await confRequestPromise;

    let confirmed = await this.confirmWithTask(
      uiText.exportConfirmPattern,
      profile.apiSeg
    );
    if (!confirmed) {
      await this.clickExportButton(profile);
      await waitForOverlayVisible(this.page, 5_000);
      confirmed = await this.confirmWithTask(
        uiText.exportConfirmPattern,
        profile.apiSeg
      );
    }
    return confirmed;
  }

  /** 点击周边功能入口并等侧栏 / 弹层出现。 */
  async openSidePanel(label: string): Promise<boolean> {
    const clicked = await this.interactions.clickText(label, { maxWidth: 160 });
    if (clicked) {
      // 等对应 drawer / modal 出现替代 1200ms 固定等待。
      await waitForOverlayVisible(this.page, 3_000);
    }
    return clicked;
  }

  /** 打开下载记录抽屉。 */
  async openDownloadRecord(profile: DatabaseSmokeProfile): Promise<boolean> {
    const uiText = getDatabaseSmokeUiText(profile.locale);
    const opened = await this.interactions.clickText(
      uiText.downloadRecordLabel,
      {
        maxWidth: 160
      }
    );
    if (opened) {
      // 等下载记录面板出现替代 2000ms 固定等待。
      await waitForOverlayVisible(this.page, 3_000);
    }
    return opened;
  }

  /** 读取下载记录当前可见任务数量和文本。 */
  async readDownloadRecords(): Promise<{
    count: number;
    items: string[];
  }> {
    const rows = this.page.locator(
      '.export-history-modal .custom-table-row, .export-history .custom-table-row'
    );
    const count = await rows.count().catch(() => 0);
    const items = await rows.allTextContents().catch(() => []);
    return {
      count,
      items: items
        .map((item) => item.replace(/\s+/g, ' ').trim())
        .filter(Boolean)
    };
  }

  /** 关闭下载记录抽屉。 */
  async closeDownloadRecord(
    profile: DatabaseSmokeProfile
  ): Promise<void> {
    await this.interactions.closeOverlays(
      getDatabaseSmokeUiText(profile.locale).overlayDismissPattern
    );
  }

  /** 点击页面当前可见的导出按钮。 */
  private async clickExportButton(
    profile: DatabaseSmokeProfile
  ): Promise<boolean> {
    const uiText = getDatabaseSmokeUiText(profile.locale);
    const button = this.page
      .getByRole('button')
      .filter({ hasText: uiText.listExportButtonPattern })
      .last();
    if ((await button.count()) > 0 && (await button.isVisible())) {
      try {
        await button.click({ timeout: 3_000 });
        return true;
      } catch {
        return false;
      }
    }
    for (const label of uiText.listExportButtonLabels) {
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

  /** 点击当前页面中指定精确文案的可见控件。 */
  private async clickVisibleText(label: string): Promise<boolean> {
    const target = this.page.getByText(label, { exact: true }).last();
    try {
      await target.waitFor({ state: 'visible', timeout: 3_000 });
      await target.click({ timeout: 3_000 });
      return true;
    } catch {
      return false;
    }
  }

  /**
   * 先挂 export_task 监听再点确认；确认后等任务接口与遮罩收尾。
   * 未点中确认时立即返回 false，不空等监听超时。
   */
  private async confirmWithTask(
    pattern: RegExp,
    apiSeg: string
  ): Promise<boolean> {
    const taskRequestPromise = waitForNextApi(this.page, {
      apiSeg,
      hints: ['export_task'],
      timeoutMs: 15_000
    });
    const confirmed = await this.confirmExport(pattern);
    if (confirmed) {
      await taskRequestPromise;
      await waitForBusyGone(this.page);
    }
    return confirmed;
  }

  /** 在导出弹层中点击确认控件。 */
  private async confirmExport(pattern: RegExp): Promise<boolean> {
    const overlay = this.page
      .locator('.ant-modal-wrap:visible, .el-overlay:visible, .ant-drawer:visible')
      .last();
    const confirm = overlay.getByText(pattern).last();
    try {
      await confirm.waitFor({ state: 'visible', timeout: 5_000 });
      await confirm.click({ timeout: 5_000 });
      return true;
    } catch {
      return false;
    }
  }
}
