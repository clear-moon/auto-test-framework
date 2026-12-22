import type { Page } from '@playwright/test';
import type { DatabaseSmokeProfile } from '../../models/database-smoke.model.js';
import { getDatabaseSmokeUiText } from '../../models/database-smoke.ui.js';
import { DatabaseInteractions } from './database-interactions.component.js';

/**
 * 数据库高级检索组件，负责入口、关键词输入和首个条件填值。
 */
export class AdvancedSearchComponent {
  constructor(
    private readonly page: Page,
    private readonly interactions: DatabaseInteractions
  ) {}

  /** 判断高级检索入口是否存在。 */
  async hasEntry(label: string): Promise<boolean> {
    return this.interactions.hasText(label, { maxWidth: 160 });
  }

  /** 打开高级检索入口（等面板或「我已知晓」引导出现，不再固定 sleep）。 */
  async open(
    label: string,
    profile: DatabaseSmokeProfile
  ): Promise<boolean> {
    const acknowledgement = getDatabaseSmokeUiText(
      profile.locale
    ).advancedAcknowledgement;
    // 高级检索面板以关键词输入框为就绪信号（placeholder 前缀随语言变化）。
    const inputPrefixes = getDatabaseSmokeUiText(profile.locale).inputPrefixes;
    const panelReadySelector = inputPrefixes
      .flatMap((prefix) => [
        `input[placeholder^="${prefix}"]:visible`,
        `textarea[placeholder^="${prefix}"]:visible`
      ])
      .join(', ');
    const panelInput = this.page.locator(panelReadySelector).first();
    let clicked = await this.interactions.clickText(label, { maxWidth: 160 });
    // 等面板或引导弹层其一出现，替代原 2000ms 固定等待。
    if (acknowledgement) {
      const guideButton = this.page.getByText(acknowledgement).first();
      await Promise.race([
        panelInput
          .waitFor({ state: 'visible', timeout: 3_000 })
          .catch(() => undefined),
        guideButton
          .waitFor({ state: 'visible', timeout: 3_000 })
          .catch(() => undefined)
      ]);
      if (
        await this.interactions.hasText(acknowledgement, {
          maxWidth: 220
        })
      ) {
        await this.interactions.clickText(acknowledgement, {
          maxWidth: 220
        });
        // 等引导弹层关闭再重开面板，替代原 2000ms 固定等待。
        await guideButton
          .waitFor({ state: 'hidden', timeout: 3_000 })
          .catch(() => undefined);
        clicked = await this.interactions.clickText(label, { maxWidth: 160 });
      }
    } else {
      await panelInput
        .waitFor({ state: 'visible', timeout: 3_000 })
        .catch(() => undefined);
    }
    await panelInput
      .waitFor({ state: 'visible', timeout: 5_000 })
      .catch(() => undefined);
    return clicked;
  }

  /** 在高级检索中填写首个关键词组合框。 */
  async fillFirstValue(profile: DatabaseSmokeProfile): Promise<boolean> {
    const inputPrefixes = getDatabaseSmokeUiText(profile.locale).inputPrefixes;
    const nativeInputSelector = inputPrefixes
      .flatMap((prefix) => [
        `input[placeholder^="${prefix}"]:visible`,
        `textarea[placeholder^="${prefix}"]:visible`
      ])
      .join(', ');
    const nativeInput = this.page
      .locator(nativeInputSelector)
      .first();
    if (
      (await nativeInput.count()) > 0 &&
      (await nativeInput.isEditable().catch(() => false))
    ) {
      await nativeInput
        .fill(profile.sampleValues.advancedSearch)
        .catch(() => undefined);
      return true;
    }

    const opened = await this.page.evaluate((prefixes) => {
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const placeholder = Array.from(
        document.querySelectorAll(
          '.ant-select-selection-placeholder, .el-select .el-input__inner'
        )
      ).find(
        (element) =>
          element instanceof HTMLElement &&
          prefixes.some((prefix) =>
            normalize(
              element.textContent || element.getAttribute('placeholder')
            ).startsWith(prefix)
          ) &&
          element.offsetHeight > 0
      );
      if (!(placeholder instanceof HTMLElement)) {
        return false;
      }

      const select = placeholder.closest('.ant-select, .el-select');
      const input = select?.querySelector('input');
      if (input instanceof HTMLElement) {
        input.click();
      }
      return true;
    }, inputPrefixes);

    if (!opened) {
      return false;
    }

    const input = this.page
      .locator(
        '.ant-select:focus-within input, .el-select:focus-within input, .ant-select input, .el-select input'
      )
      .first();
    await input
      .pressSequentially(profile.sampleValues.advancedSearch, { delay: 70 })
      .catch(() => undefined);

    const option = this.page
      .locator(
        '.ant-select-dropdown:visible .ant-select-item-option, .el-select-dropdown:visible .el-select-dropdown__item'
      )
      .first();
    // 等联想下拉选项出现替代 1600ms 固定等待。
    await option
      .waitFor({ state: 'visible', timeout: 3_000 })
      .catch(() => undefined);
    if ((await option.count()) > 0) {
      await option.click().catch(() => undefined);
    }
    return true;
  }
}
