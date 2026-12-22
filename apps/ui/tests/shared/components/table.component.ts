import { expect, type Locator } from '@playwright/test';

export class TableComponent {
  constructor(readonly root: Locator) {}

  /**
   * 校验表格表头文本。
   */
  async expectHeaders(headers: string[]): Promise<void> {
    for (const header of headers) {
      await expect(this.root).toContainText(header);
    }
  }

  /**
   * 校验列表区域已完成渲染。
   */
  async expectLoaded(): Promise<void> {
    await expect(this.root).toBeVisible();
    await expect(this.root).toContainText(/暂无数据|共\s*\d+\s*条/);
  }

  /**
   * 校验表格或空态中包含目标文本。
   */
  async expectContainsText(text: string | RegExp): Promise<void> {
    await expect(this.root).toContainText(text);
  }

  /**
   * 获取当前可见数据行数量，不包含空态行。
   */
  async visibleRowCount(): Promise<number> {
    return this.root.locator('tbody tr').filter({ hasNotText: '暂无数据' }).count();
  }

  /**
   * 读取表格区域文本，便于组合断言和调试输出。
   */
  async textContent(): Promise<string> {
    return this.root.innerText();
  }
}
