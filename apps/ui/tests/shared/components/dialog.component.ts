import { expect, type Locator, type Page } from '@playwright/test';

export class DialogComponent {
  readonly dialog: Locator;

  constructor(
    readonly page: Page,
    readonly name: string | RegExp
  ) {
    this.dialog = page.getByRole('dialog', { name });
  }

  /**
   * 校验弹框可见。
   */
  async expectVisible(): Promise<void> {
    await expect(this.dialog).toBeVisible();
  }

  /**
   * 校验弹框内包含指定文案。
   */
  async expectContainsText(text: string | RegExp): Promise<void> {
    await expect(this.dialog).toContainText(text);
  }

  /**
   * 点击弹框确认按钮。
   */
  async confirm(): Promise<void> {
    await this.dialog.getByRole('button', { name: /确 定|确定|保存|提交/ }).click();
  }

  /**
   * 点击弹框取消按钮。
   */
  async cancel(): Promise<void> {
    await this.dialog.getByRole('button', { name: /取 消|取消/ }).click();
    await expect(this.dialog).toBeHidden();
  }

  /**
   * 点击弹框右上角关闭按钮。
   */
  async close(): Promise<void> {
    const closeButton = this.dialog.getByRole('button', { name: /Close|关闭/ }).first();
    await closeButton.click();
    await expect(this.dialog).toBeHidden();
  }
}
