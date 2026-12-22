import type { Page } from '@playwright/test';
import type { DatabaseSmokeProfile } from '../../models/database-smoke.model.js';
import { getDatabaseSmokeUiText } from '../../models/database-smoke.ui.js';
import {
  DatabaseInteractions,
  waitForOverlayVisible
} from './database-interactions.component.js';

/** 图表分析相关接口 path 片段（覆盖 overview_chart_* / overview_top_*）。 */
export const CHART_API_HINTS = ['overview_chart', 'overview_top'];

/**
 * 数据库图表分析组件，负责图表页签、控件切换和可视化导出。
 */
export class ChartAnalysisComponent {
  constructor(
    private readonly page: Page,
    private readonly interactions: DatabaseInteractions
  ) {}

  /** 判断图表分析页签是否存在。 */
  async hasTab(label: string): Promise<boolean> {
    return this.interactions.hasTab(label);
  }

  /** 打开图表分析页签。 */
  async open(label: string): Promise<boolean> {
    return this.interactions.clickTab(label);
  }

  /** 点击图表分析中的指定控件。 */
  async clickOperation(label: string): Promise<boolean> {
    return this.interactions.clickText(label, { maxWidth: 200 });
  }

  /** 点击图表可视化导出并确认弹层。 */
  async exportVisualChart(profile: DatabaseSmokeProfile): Promise<boolean> {
    const uiText = getDatabaseSmokeUiText(profile.locale);
    if (
      !(await this.interactions.clickText(uiText.chartExportLabel, {
        maxWidth: 200
      }))
    ) {
      return false;
    }
    // 等确认弹层出现替代 2s 固定等待。
    await waitForOverlayVisible(this.page, 3_000);
    return this.interactions.confirmVisibleOverlay(
      uiText.chartExportConfirmPattern
    );
  }
}
