import { expect, type Locator, type Page } from '@playwright/test';

export class AceEditorComponent {
  constructor(
    readonly page: Page,
    readonly root: Locator
  ) {}

  /**
   * 校验 Ace 编辑器已渲染。
   */
  async expectVisible(): Promise<void> {
    await expect(this.root.locator('.ace_content')).toBeVisible();
  }

  /**
   * 清空并输入多行文本。
   */
  async fill(value: string): Promise<void> {
    await this.expectVisible();
    await this.root.locator('.ace_content').click();
    await this.page.keyboard.press(process.platform === 'darwin' ? 'Meta+A' : 'Control+A');
    await this.page.keyboard.press('Backspace');
    await this.page.keyboard.type(value);
  }
}
