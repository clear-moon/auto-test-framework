import { expect, type Page } from '@playwright/test';

export class FilterFormComponent {
  constructor(readonly page: Page) {}

  /**
   * 按 label 填写文本筛选项。
   */
  async fillText(label: string | RegExp, value: string): Promise<void> {
    await this.page.getByRole('textbox', { name: label }).fill(value);
  }

  /**
   * 点击搜索按钮并等待列表刷新。
   */
  async search(): Promise<void> {
    await Promise.all([
      this.page.waitForLoadState('networkidle').catch(() => undefined),
      this.page.getByRole('button', { name: /搜 索|搜索/ }).click()
    ]);
  }

  /**
   * 点击重置按钮并等待列表恢复。
   */
  async reset(): Promise<void> {
    await Promise.all([
      this.page.waitForLoadState('networkidle').catch(() => undefined),
      this.page.getByRole('button', { name: /重 置|重置/ }).click()
    ]);
  }

  /**
   * 校验文本筛选项为空。
   */
  async expectTextEmpty(label: string | RegExp): Promise<void> {
    await expect(this.page.getByRole('textbox', { name: label })).toHaveValue('');
  }
}
