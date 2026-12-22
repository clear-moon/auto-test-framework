import type { Locator, Page } from '@playwright/test';
import { waitForBusyGone } from '../../database-smoke/components/database/database-interactions.component.js';
import type { FilterCatalogField } from '../models/filter-catalog.model.js';
import { fieldRowExists, locateFieldRow } from './locate-row.js';
import type { FilterWidgetProcedure } from './types.js';

/** 批量检索固定样本，只按换行分隔。 */
export const BATCH_SEARCH_TEXT = '示例关键词\n第二行';

const MODAL = '.batch-search-modal:visible';

/** 命中率分析表格中的一行。 */
export interface BatchSearchAnalysisRow {
  keyword: string;
  count: string;
  result: string;
  checked: boolean;
}

/**
 * 竖版筛选项上的批量检索弹层操作。
 * 输入只填固定换行样本，不处理导入文件和下载模板。
 */
export class BatchSearchComponent {
  constructor(private readonly page: Page) {}

  /**
   * 定位已打开的批量检索弹层。
   */
  private modal(): Locator {
    return this.page.locator(MODAL).first();
  }

  /**
   * 点击字段行批量图标，打开弹层。
   */
  async open(field: FilterCatalogField): Promise<void> {
    const row = locateFieldRow(this.page, field);
    if (!(await fieldRowExists(row))) {
      throw new Error(`未找到筛选项：${field.label}`);
    }
    await row.locator('.batch-search-icon').click({ timeout: 5_000 });
    await this.modal().waitFor({ state: 'visible', timeout: 8_000 });
  }

  /**
   * 按固定换行样本填入文本框。
   */
  async fill(): Promise<void> {
    const input = this.modal().locator('textarea').first();
    await input.click({ timeout: 5_000 });
    await input.fill(BATCH_SEARCH_TEXT);
  }

  /**
   * 读取文本框内容，以及页脚「n/3000字」。
   */
  async readText(): Promise<{ text: string; count: string }> {
    const modal = this.modal();
    const text = await modal.locator('textarea').first().inputValue();
    const footer = (await modal.locator('.upload-data-number').innerText()) ?? '';
    const count = footer.match(/\d+\/3000字/)?.[0] ?? '';
    return { text, count };
  }

  /**
   * 勾选或取消「精确」。弹层没有该勾选时不操作。
   */
  async setPrecise(on: boolean): Promise<boolean> {
    const checkbox = this.modal().getByRole('checkbox', { name: '精确' });
    if ((await checkbox.count()) === 0) {
      return false;
    }
    if (on) {
      await checkbox.check({ timeout: 5_000 });
    } else {
      await checkbox.uncheck({ timeout: 5_000 });
    }
    return true;
  }

  /**
   * 点击清空，文本框和命中率分析一起收起。
   */
  async clear(): Promise<void> {
    await this.modal().getByRole('button', { name: '清空' }).click({ timeout: 5_000 });
    await waitForBusyGone(this.page, 2_000);
  }

  /**
   * 点击命中率分析，等到右侧表格出现。
   */
  async analyze(): Promise<void> {
    await this.modal()
      .getByRole('button', { name: '命中率分析' })
      .click({ timeout: 5_000 });
    await this.modal()
      .locator('.keyword-table-batch')
      .waitFor({ state: 'visible', timeout: 45_000 });
    await waitForBusyGone(this.page, 5_000);
  }

  /**
   * 读取命中率分析表格。跳过 antd 隐藏测量行。
   */
  async readAnalysis(): Promise<BatchSearchAnalysisRow[]> {
    const rows = this.modal().locator('.keyword-table-batch tbody tr');
    const count = await rows.count();
    const result: BatchSearchAnalysisRow[] = [];
    for (let index = 0; index < count; index += 1) {
      const row = rows.nth(index);
      const text = ((await row.innerText()) ?? '').replace(/\s+/g, ' ').trim();
      if (!text) {
        continue;
      }
      const cells = row.locator('td');
      const cellCount = await cells.count();
      if (cellCount < 4) {
        continue;
      }
      result.push({
        keyword: ((await cells.nth(1).innerText()) ?? '').trim(),
        count: ((await cells.nth(2).innerText()) ?? '').trim(),
        result: ((await cells.nth(3).innerText()) ?? '').trim(),
        checked: (await row.locator('.ant-checkbox-checked').count()) > 0
      });
    }
    return result;
  }

  /**
   * 按关键词勾选或取消命中率分析结果。
   */
  async setSelection(keyword: string, checked: boolean): Promise<void> {
    const row = this.modal()
      .locator('.keyword-table-batch tbody tr')
      .filter({ hasText: keyword })
      .first();
    await row.waitFor({ state: 'visible', timeout: 5_000 });
    const selected = (await row.locator('.ant-checkbox-checked').count()) > 0;
    if (selected === checked) {
      return;
    }
    await row.locator('.ant-checkbox').first().click({ timeout: 5_000 });
  }

  /**
   * 点击确定，等待弹层关闭。
   */
  async confirm(): Promise<void> {
    const modal = this.modal();
    await modal.getByRole('button', { name: '确定' }).click({ timeout: 5_000 });
    await modal.waitFor({ state: 'hidden', timeout: 8_000 });
  }

  /**
   * 点击右上角关闭，不提交。
   */
  async close(): Promise<void> {
    const modal = this.modal();
    await modal.locator('.ant-modal-close').click({ timeout: 5_000 });
    await modal.waitFor({ state: 'hidden', timeout: 8_000 });
  }
}

/**
 * 字段原剧本之后再跑一遍批量检索：重置、填固定换行样本、确定，再点页面检索。
 * 仅 catalog 标了 batch 的字段进入。
 */
export const runBatchSearch: FilterWidgetProcedure = async (session) => {
  const { page, field } = session;
  if (!field.batch) {
    return;
  }

  const batch = new BatchSearchComponent(page);
  await session.reset();
  await session.runStep(`逐项检索-${field.label}-批量检索`, async () => {
    await batch.open(field);
    await batch.fill();
    await batch.confirm();
    const echoed = ((await locateFieldRow(page, field).innerText()) ?? '').replace(
      /\s+/g,
      ''
    );
    const hasBoth = echoed.includes('示例关键词') && echoed.includes('第二行');
    const hasCollapsedTag =
      (echoed.includes('示例关键词') || echoed.includes('第二行')) && /\+\d+/.test(echoed);
    if (!hasBoth && !hasCollapsedTag) {
      return {
        error: `批量检索未回显到筛选项：${field.label}`,
        kind: 'ui'
      };
    }
    return session.search();
  });
};
