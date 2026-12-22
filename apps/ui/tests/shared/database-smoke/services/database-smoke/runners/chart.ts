import {
  API_NAV_TIMEOUT_MS
} from '../../../components/database/database-interactions.component.js';
import { CHART_API_HINTS } from '../../../components/database/chart-analysis.component.js';
import type { DatabaseSmokeModuleRunner } from './types.js';
import {
  isCapabilityEnabled,
  missingOperationOutcome,
  recordMissingCapability
} from './capabilities.js';
import { runAnalysisCoverage } from './chart-analysis.js';

/**
 * 图表分析模块：验证图表初始化、切换和可视化导出（等图表接口 / 弹层，不用固定 sleep）。
 */
export const runChart: DatabaseSmokeModuleRunner = async (context) => {
  const { page, module, profile } = context;
  const capability = profile.capabilities.chart;
  const tab = capability.tabs?.[0] ?? '图表';

  if (!isCapabilityEnabled(context, capability, tab)) {
    return;
  }

  const hasTab = await page.chart.hasTab(tab);
  if (
    !hasTab &&
    !recordMissingCapability(
      context,
      capability,
      `图表分析-${tab}`,
      `当前数据库无图表分析页签：${tab}`
    )
  ) {
    return;
  }

  await context.runOperation(module, '图表分析-初始化', async () => {
    // 先挂图表接口监听再点页签，替代 10s 盲等；未点中不空等。
    const chartRequestPromise = page.waitForNextApi({
      apiSeg: profile.apiSeg,
      hints: CHART_API_HINTS,
      timeoutMs: 20_000
    });
    const clicked = await page.chart.open(tab);
    if (!clicked) {
      return { error: '图表页签点击失败' };
    }
    await chartRequestPromise;
    await page.waitForBusyGone();
    return {};
  });

  const operationLabels = [
    ...(capability.requiredOperations ?? []),
    ...(capability.optionalOperations ?? [])
  ];
  const optionalLabels = new Set(capability.optionalOperations ?? []);
  for (const label of capability.unsupportedOperations ?? []) {
    context.addSkip({
      module,
      operation: `图表切换-${label}`,
      reason: '当前数据库未启用该图表切换能力'
    });
  }
  for (const label of operationLabels) {
    await context.runOperation(module, `图表切换-${label}`, async () => {
      // 切换先挂图表接口监听再点（切图表按导航口径 8s）；未命中退化为等渲染遮罩消失。
      const chartRequestPromise = page.waitForNextApi({
        apiSeg: profile.apiSeg,
        hints: CHART_API_HINTS,
        timeoutMs: API_NAV_TIMEOUT_MS
      });
      const clicked = await page.chart.clickOperation(label);
      if (!clicked) {
        return optionalLabels.has(label)
          ? { warning: '当前数据库未提供该图表切换项' }
          : missingOperationOutcome(
              capability.mode,
              `未找到图表切换项：${label}`
            );
      }
      await chartRequestPromise;
      await page.waitForBusyGone(2_000);
      return {};
    });
  }

  await context.runOperation(module, '图表-可视化导出', async () => {
    // 可视化导出确认后走 chart_export；先挂监听再点。
    const exportRequestPromise = page.waitForNextApi({
      apiSeg: profile.apiSeg,
      hints: ['chart_export', 'overview_chart_export'],
      timeoutMs: 20_000
    });
    const exported = await page.chart.exportVisualChart(profile);
    if (exported) {
      await exportRequestPromise;
    }
    await page.waitForBusyGone();
    return exported ? {} : { error: '可视化导出入口或确认按钮不可用' };
  });

  await runAnalysisCoverage(context);
};
