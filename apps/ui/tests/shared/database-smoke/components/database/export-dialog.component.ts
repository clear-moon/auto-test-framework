import type { Locator, Page, Response } from '@playwright/test';
import type {
  DatabaseExportApiResponse,
  DatabaseExportRound,
  DatabaseExportRoundResult,
  DatabaseExportTaskPoll,
  DatabaseExportTaskState
} from '../../models/database-export-matrix.model.js';
import type { DatabaseSmokeProfile } from '../../models/database-smoke.model.js';
import type { DatabaseSmokeUiText } from '../../models/database-smoke.ui.js';
import { getDatabaseSmokeUiText } from '../../models/database-smoke.ui.js';
import {
  DatabaseInteractions,
  waitForBusyGone,
  waitForNextApi,
  waitForOverlayHidden,
  waitForOverlayVisible
} from './database-interactions.component.js';

/** 导出弹层内「自定义」子分类页签选择器。 */
const CUSTOM_CATEGORY_TAB_SELECTOR =
  '.enum-dimension-container .ant-tabs-tab:visible';

/** 导出弹层模式页签选择器。 */
const EXPORT_MODE_TAB_SELECTOR = '.tab-radio-item';

/** 导出弹层内可勾选项选择器。 */
const EXPORT_CHECKBOX_SELECTOR = 'label.ant-checkbox-wrapper:visible';

/**
 * 列表导出弹层组件：通用导出矩阵剧本。
 *
 * 文案全部走 `getDatabaseSmokeUiText(profile.locale)`，不写死中文；
 * 目标库 URL 校验由 runner 按 `profile.expectedTableId` 负责，本组件只管弹层。
 */
export class ExportDialogComponent {
  private readonly interactions: DatabaseInteractions;

  constructor(private readonly page: Page) {
    this.interactions = new DatabaseInteractions(page);
  }

  /**
   * 执行一轮列表导出：
   * 打开弹层、切模式、勾选首项/全选、确认，并等 export_conf / export_task / task_item 终态。
   */
  async runExportRound(
    round: DatabaseExportRound,
    taskTimeoutMs: number,
    profile: DatabaseSmokeProfile
  ): Promise<DatabaseExportRoundResult> {
    type ExportEvent = {
      name: 'export_conf' | 'export_task' | 'task_item';
      response: DatabaseExportApiResponse;
      requestBody: unknown;
      task: DatabaseExportTaskState | null;
    };
    type ExportResponseBody = {
      code?: number | string;
      message?: string;
      reason?: string;
      data?: {
        item?: {
          task?: string;
          task_id?: string;
          status?: string;
          reason?: string;
        };
      };
    };

    const uiText = getDatabaseSmokeUiText(profile.locale);
    const events: ExportEvent[] = [];
    const pendingReads = new Set<Promise<void>>();
    const endpointName = (url: string): ExportEvent['name'] | null => {
      if (url.includes(`/${profile.apiSeg}/list/export_conf`)) {
        return 'export_conf';
      }
      if (url.includes(`/${profile.apiSeg}/list/export_task`)) {
        return 'export_task';
      }
      if (url.includes('/v1/demo/export/task_item')) {
        return 'task_item';
      }
      return null;
    };
    const onResponse = (response: Response): void => {
      const name = endpointName(response.url());
      if (!name) {
        return;
      }
      const read = (async () => {
        let body: ExportResponseBody | null = null;
        try {
          body = (await response.json()) as ExportResponseBody | null;
        } catch {
          body = null;
        }
        let requestBody: unknown = null;
        try {
          requestBody = response.request().postDataJSON();
        } catch {
          requestBody = null;
        }
        const item = body?.data?.item;
        events.push({
          name,
          response: {
            status: response.status(),
            code: body?.code ?? null,
            message: body?.message || body?.reason || ''
          },
          requestBody,
          task: item
            ? {
                taskId: item.task ?? item.task_id ?? '',
                status: item.status ?? '',
                reason: item.reason ?? ''
              }
            : null
        });
      })().finally(() => pendingReads.delete(read));
      pendingReads.add(read);
    };
    const settle = async (): Promise<void> => {
      while (pendingReads.size > 0) {
        await Promise.allSettled([...pendingReads]);
      }
    };
    const waitForEvent = async (
      name: ExportEvent['name'],
      afterIndex: number,
      timeoutMs: number,
      predicate: (event: ExportEvent) => boolean = () => true
    ): Promise<{ event: ExportEvent; index: number } | null> => {
      const deadline = Date.now() + timeoutMs;
      while (Date.now() < deadline) {
        await settle();
        for (let index = afterIndex + 1; index < events.length; index += 1) {
          const event = events[index];
          if (event.name === name && predicate(event)) {
            return { event, index };
          }
        }
        await this.page.waitForTimeout(100);
      }
      return null;
    };

    this.page.on('response', onResponse);
    try {
      const modal = await this.openExportDialog(profile, uiText);
      if (!modal) {
        throw new Error(`导出数据弹层连续三次未打开（${profile.name}）`);
      }
      const confirmation = await waitForEvent('export_conf', -1, 10_000);

      await this.switchExportMode(modal, round.mode, uiText);
      const selection =
        round.selection === 'all'
          ? await this.selectAllExportItems(modal, uiText)
          : await this.selectFirstExportItem(modal, uiText);

      const taskStartIndex = events.length - 1;
      await this.confirmExport(modal, uiText);
      const taskEvent = await waitForEvent(
        'export_task',
        taskStartIndex,
        15_000
      );
      const taskId = taskEvent?.event.task?.taskId || null;
      let lastEventIndex = taskEvent?.index ?? taskStartIndex;
      const taskPolls: DatabaseExportTaskPoll[] = [];
      let latestTask: DatabaseExportTaskState | null = null;
      let timedOut = false;
      const deadline = Date.now() + taskTimeoutMs;

      while (Date.now() < deadline) {
        const remaining = deadline - Date.now();
        const nextEvent = await waitForEvent(
          'task_item',
          lastEventIndex,
          remaining,
          (event) => !taskId || event.task?.taskId === taskId
        );
        if (!nextEvent) {
          timedOut = true;
          break;
        }
        lastEventIndex = nextEvent.index;
        latestTask = nextEvent.event.task;
        taskPolls.push({
          response: nextEvent.event.response,
          task: latestTask
        });
        if (latestTask?.status && latestTask.status !== 'pending') {
          break;
        }
      }

      const taskRequest = taskEvent?.event.requestBody as
        | {
            checked?: {
              dimensions?: {
                label?: string;
                selected?: boolean;
                columns?: { label?: string; selected?: boolean }[];
              }[];
            }[];
          }
        | null;
      const dimensions = (taskRequest?.checked ?? []).flatMap(
        (category) => category.dimensions ?? []
      );
      return {
        roundId: round.id,
        mode: round.mode,
        selection: round.selection,
        selectedCount: selection.selectedCount,
        totalCount: selection.totalCount,
        selectedDimensions: dimensions
          .filter((dimension) => dimension.selected)
          .map((dimension) => dimension.label ?? '')
          .filter(Boolean),
        selectedColumns: dimensions
          .flatMap((dimension) => dimension.columns ?? [])
          .filter((column) => column.selected)
          .map((column) => column.label ?? '')
          .filter(Boolean),
        exportConf: confirmation?.event.response ?? null,
        exportTask: taskEvent?.event.response ?? null,
        taskPolls,
        latestTask,
        timedOut
      };
    } finally {
      this.page.off('response', onResponse);
      await settle();
      await this.closeExportDialog(uiText);
    }
  }

  /**
   * 打开导出弹层并确认不存在自定义模式页签。
   * 只检查 `.tab-radio-item`，避免命中「自定义列」说明文案。
   */
  async assertCustomModeAbsent(
    profile: DatabaseSmokeProfile
  ): Promise<{ error?: string; kind?: 'ui' }> {
    const uiText = getDatabaseSmokeUiText(profile.locale);
    const modal = await this.openExportDialog(profile, uiText);
    if (!modal) {
      return {
        error: `导出数据弹层连续三次未打开（${profile.name}）`,
        kind: 'ui'
      };
    }
    try {
      await modal
        .locator(EXPORT_MODE_TAB_SELECTOR)
        .first()
        .waitFor({ state: 'visible', timeout: 10_000 })
        .catch(() => undefined);
      const present: string[] = [];
      for (const label of uiText.exportExportModeLabels.custom) {
        const tab = modal
          .locator(EXPORT_MODE_TAB_SELECTOR)
          .filter({ hasText: label })
          .first();
        if (await tab.isVisible().catch(() => false)) {
          present.push(label);
        }
      }
      if (present.length > 0) {
        return {
          error: `导出弹层出现未声明的自定义页签：${present.join(' / ')}`,
          kind: 'ui'
        };
      }
      return {};
    } finally {
      await this.closeExportDialog(uiText);
    }
  }

  /**
   * 打开导出弹层：最多重试三次；英文环境首次导出需先点确认引导。
   */
  private async openExportDialog(
    profile: DatabaseSmokeProfile,
    uiText: DatabaseSmokeUiText
  ): Promise<Locator | null> {
    const modal = this.exportDialog(uiText);
    for (let attempt = 0; attempt < 3; attempt += 1) {
      await this.closeExportDialog(uiText);
      if (!(await this.clickExportButton(uiText))) {
        await this.page.keyboard.press('Escape').catch(() => undefined);
        await this.page.waitForTimeout(400);
        continue;
      }
      await waitForOverlayVisible(this.page, 5_000);
      const acknowledgement = uiText.exportAcknowledgement;
      if (
        acknowledgement &&
        (await this.interactions.hasText(acknowledgement, { maxWidth: 220 }))
      ) {
        await this.interactions.clickText(acknowledgement, { maxWidth: 220 });
        await waitForOverlayHidden(this.page);
        await waitForOverlayVisible(this.page, 5_000);
      }
      const opened = await modal
        .waitFor({ state: 'visible', timeout: 5_000 })
        .then(() => true)
        .catch(() => false);
      if (opened) {
        return modal;
      }
      await this.interactions.closeOverlays(uiText.overlayDismissPattern);
      await this.page.keyboard.press('Escape').catch(() => undefined);
      await this.page.waitForTimeout(400);
    }
    return null;
  }

  /**
   * 点击页面当前可见的导出按钮。
   *
   * 部分页面工具栏比视口宽，按钮右缘会溢出到视口外：
   * 此时 force click 既不报错也点不到按钮（坐标落在视口之外），
   * 故先滚动进视口做真实点击，几何命中失败再退回 DOM click。
   */
  private async clickExportButton(
    uiText: DatabaseSmokeUiText
  ): Promise<boolean> {
    await this.interactions.closeOverlays(uiText.overlayDismissPattern);
    await this.page.keyboard.press('Escape').catch(() => undefined);
    await this.page.waitForTimeout(400);
    const button = this.page
      .getByRole('button')
      .filter({ hasText: uiText.listExportButtonPattern })
      .last();
    if ((await button.count()) > 0 && (await button.isVisible())) {
      await button.scrollIntoViewIfNeeded().catch(() => undefined);
      try {
        await button.click({ timeout: 5_000 });
        return true;
      } catch {
        // 仍被遮挡 / 裁切时用元素自身 click 兜底：点击事件照样冒泡到权限控制层。
        return await button
          .evaluate((element) => {
            (element as HTMLElement).click();
            return true;
          })
          .catch(() => false);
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

  /** 元素在超时内可见就点击；不可见返回 false，不抛错。 */
  private async clickVisible(
    target: Locator,
    timeoutMs: number
  ): Promise<boolean> {
    try {
      await target.waitFor({ state: 'visible', timeout: timeoutMs });
      await target.click({ timeout: timeoutMs });
      return true;
    } catch {
      return false;
    }
  }

  /** 获取当前可见的导出数据弹层（标题候选任一命中）。 */
  private exportDialog(uiText: DatabaseSmokeUiText): Locator {
    return this.page
      .locator('.ant-modal:visible')
      .filter({ hasText: titlePattern(uiText) })
      .first();
  }

  /** 关闭当前可见的导出数据弹层。 */
  private async closeExportDialog(
    uiText: DatabaseSmokeUiText
  ): Promise<void> {
    const modal = this.exportDialog(uiText);
    if (!(await modal.isVisible().catch(() => false))) {
      return;
    }
    await modal
      .locator('.ant-modal-close')
      .evaluate((element) => {
        if (element instanceof HTMLElement) {
          element.click();
        }
      })
      .catch(() => undefined);
    await modal
      .waitFor({ state: 'hidden', timeout: 5_000 })
      .catch(() => undefined);
  }

  /**
   * 切换导出模式。
   * 自定义模式下再点第一个可见分类页签：页签文案随库变化，禁止写死库名。
   *
   * 弹层内容异步渲染（export_conf 回来后才有页签），故候选都用可见性等待，
   * 不再用一次性 count / isVisible 判定。
   */
  private async switchExportMode(
    modal: Locator,
    mode: 'list' | 'custom',
    uiText: DatabaseSmokeUiText
  ): Promise<void> {
    const labels = uiText.exportExportModeLabels[mode];
    let clicked = false;
    for (const label of labels) {
      const tab = modal
        .locator(EXPORT_MODE_TAB_SELECTOR)
        .filter({ hasText: label })
        .first();
      if (await this.clickVisible(tab, 5_000)) {
        clicked = true;
        break;
      }
      const fallback = modal.getByText(label, { exact: true }).last();
      if (await this.clickVisible(fallback, 5_000)) {
        clicked = true;
        break;
      }
    }
    if (!clicked) {
      throw new Error(`导出弹层未找到模式页签：${labels.join(' / ')}`);
    }
    // 等页签内容渲染完成，避免后续选中状态读取到空列表。
    await modal
      .locator(EXPORT_CHECKBOX_SELECTOR)
      .first()
      .waitFor({ state: 'visible', timeout: 10_000 })
      .catch(() => undefined);
    if (mode === 'custom') {
      const categoryTab = modal.locator(CUSTOM_CATEGORY_TAB_SELECTOR).first();
      if ((await categoryTab.count()) > 0) {
        await categoryTab
          .click({ timeout: 3_000 })
          .catch(() => undefined);
      }
    }
    await this.page.waitForTimeout(100);
  }

  /** 在导出弹层内点击确认按钮。 */
  private async confirmExport(
    modal: Locator,
    uiText: DatabaseSmokeUiText
  ): Promise<void> {
    await modal.getByText(uiText.exportConfirmPattern).last().click();
  }

  /** 读取导出弹层当前可见的选择状态。 */
  private async exportSelectionState(
    modal: Locator,
    uiText: DatabaseSmokeUiText
  ): Promise<{
    header: Locator;
    items: Locator;
    selectedCount: number;
    totalCount: number;
  }> {
    const labels = modal.locator(EXPORT_CHECKBOX_SELECTOR);
    const header = labels
      .filter({ hasText: uiText.exportSelectionHeaderPattern })
      .first();
    const items = labels.filter({
      hasNotText: uiText.exportSelectionHeaderPattern
    });
    return {
      header,
      items,
      selectedCount: await items.evaluateAll((elements) =>
        elements.filter(
          (element) =>
            (
              element.querySelector(
                'input[type="checkbox"]'
              ) as HTMLInputElement | null
            )?.checked
        ).length
      ),
      totalCount: await items.count()
    };
  }

  /** 清空导出维度和字段选择。 */
  private async clearExportSelection(
    modal: Locator,
    uiText: DatabaseSmokeUiText
  ): Promise<void> {
    let state = await this.exportSelectionState(modal, uiText);
    if (state.selectedCount > 0) {
      await state.header.click();
      await this.page.waitForTimeout(100);
      state = await this.exportSelectionState(modal, uiText);
      if (state.selectedCount > 0) {
        await state.header.click();
        await this.page.waitForTimeout(100);
      }
    }
  }

  /** 只选择第一个导出维度或字段。 */
  private async selectFirstExportItem(
    modal: Locator,
    uiText: DatabaseSmokeUiText
  ): Promise<{ selectedCount: number; totalCount: number }> {
    await this.clearExportSelection(modal, uiText);
    const state = await this.exportSelectionState(modal, uiText);
    await state.items.first().click();
    await this.page.waitForTimeout(100);
    return this.exportSelectionState(modal, uiText);
  }

  /** 通过全选框选择当前模式的全部导出项。 */
  private async selectAllExportItems(
    modal: Locator,
    uiText: DatabaseSmokeUiText
  ): Promise<{ selectedCount: number; totalCount: number }> {
    await this.clearExportSelection(modal, uiText);
    const state = await this.exportSelectionState(modal, uiText);
    await state.header.click();
    await this.page.waitForTimeout(100);
    return this.exportSelectionState(modal, uiText);
  }
}

/** 把弹层标题候选拼成匹配正则。 */
function titlePattern(uiText: DatabaseSmokeUiText): RegExp {
  const alternatives = uiText.exportDialogTitles.map((title) =>
    title.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  );
  return new RegExp(alternatives.join('|'));
}
