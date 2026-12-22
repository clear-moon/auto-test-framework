import { expect, type Locator, type Page } from '@playwright/test';
import type {
  CreateRecordInput,
  DemoRecordRow,
  RecordQuery
} from '../models/record.model.js';

export class RecordsPage {
  readonly heading: Locator;
  readonly currentUser: Locator;
  readonly logoutButton: Locator;
  readonly keywordInput: Locator;
  readonly statusSelect: Locator;
  readonly searchButton: Locator;
  readonly resetButton: Locator;
  readonly totalLabel: Locator;
  readonly table: Locator;
  readonly rows: Locator;
  readonly createButton: Locator;
  readonly dialog: Locator;
  readonly createTitleInput: Locator;
  readonly createCategorySelect: Locator;
  readonly createOwnerInput: Locator;
  readonly createSaveButton: Locator;
  readonly createCancelButton: Locator;
  readonly createError: Locator;

  constructor(readonly page: Page) {
    this.heading = page.getByRole('heading', { name: '演示记录' });
    this.currentUser = page.getByTestId('current-user');
    this.logoutButton = page.getByTestId('logout');
    this.keywordInput = page.getByLabel('关键词');
    this.statusSelect = page.getByLabel('状态');
    this.searchButton = page.getByTestId('search');
    this.resetButton = page.getByTestId('reset');
    this.totalLabel = page.getByTestId('record-total');
    this.table = page.getByTestId('records-table');
    this.rows = page.getByTestId('record-row');
    this.createButton = page.getByTestId('create');
    this.dialog = page.getByTestId('create-dialog');
    this.createTitleInput = page.getByTestId('create-title');
    this.createCategorySelect = page.getByTestId('create-category');
    this.createOwnerInput = page.getByTestId('create-owner');
    this.createSaveButton = page.getByTestId('create-save');
    this.createCancelButton = page.getByTestId('create-cancel');
    this.createError = page.getByTestId('create-error');
  }

  /** 打开记录列表页并等待首页数据就绪。 */
  async goto(): Promise<void> {
    await this.page.goto('/records');
    await this.expectReady();
  }

  /** 校验记录页已渲染完成（标题可见且列表状态为 ready）。 */
  async expectReady(): Promise<void> {
    await expect(this.heading).toBeVisible();
    await expect(this.table).toHaveAttribute('data-state', 'ready');
  }

  /** 读取当前登录用户展示名。 */
  async readCurrentUser(): Promise<string> {
    return (await this.currentUser.innerText()).trim();
  }

  /** 读取列表总条数。 */
  async readTotal(): Promise<number> {
    const text = (await this.totalLabel.innerText()).trim();
    return Number(text);
  }

  /** 读取列表所有可见数据行。 */
  async readRows(): Promise<DemoRecordRow[]> {
    const rows: DemoRecordRow[] = [];
    const count = await this.rows.count();
    for (let index = 0; index < count; index += 1) {
      const row = this.rows.nth(index);
      rows.push({
        title: (await row.getByTestId('record-title').innerText()).trim(),
        category: (await row.getByTestId('record-category').innerText()).trim(),
        status: (await row.getByTestId('record-status').innerText()).trim(),
        owner: (await row.getByTestId('record-owner').innerText()).trim()
      });
    }
    return rows;
  }

  /** 按关键词与状态执行检索并等待列表刷新完成。 */
  async search(query: RecordQuery): Promise<void> {
    await this.keywordInput.fill(query.keyword ?? '');
    await this.statusSelect.selectOption(query.status ?? 'all');
    const responsePromise = this.page.waitForResponse(
      (response) =>
        response.url().includes('/api/records') &&
        response.request().method() === 'GET'
    );
    await this.searchButton.click();
    await responsePromise;
    await expect(this.table).toHaveAttribute('data-state', 'ready');
  }

  /** 通过新建弹层创建一条记录并等待新记录出现在列表中。 */
  async createRecord(input: CreateRecordInput): Promise<void> {
    await this.createButton.click();
    await expect(this.dialog).toBeVisible();
    await this.createTitleInput.fill(input.title);
    await this.createCategorySelect.selectOption(input.category);
    await this.createOwnerInput.fill(input.owner);
    const responsePromise = this.page.waitForResponse(
      (response) =>
        response.url().includes('/api/records') &&
        response.request().method() === 'POST'
    );
    await this.createSaveButton.click();
    const response = await responsePromise;
    if (!response.ok()) {
      await expect(this.createError).toBeVisible();
      throw new Error(`新建记录失败：HTTP ${response.status()}`);
    }
    await expect(this.dialog).toBeHidden();
    await expect(
      this.page.getByTestId('record-row').filter({ hasText: input.title })
    ).toBeVisible();
  }
}
