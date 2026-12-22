import { CHART_API_HINTS } from '../../../components/database/chart-analysis.component.js';
import type { DatabaseSmokeRunContext } from './types.js';

/** 覆盖当前分析页表格页签和导出入口。 */
async function runTableCoverage(
  context: DatabaseSmokeRunContext,
  label: string
): Promise<void> {
  const { page, module } = context;
  const tabs = await page.analysis.getTableTabLabels();
  const operations = tabs.length > 0 ? tabs : [null];

  for (const tab of operations) {
    if (tab) {
      await context.runOperation(module, `${label}-表格-${tab}`, async () => {
        const clicked = await page.analysis.clickTableTab(tab);
        return clicked
          ? {}
          : { error: `未找到分析表格页签：${tab}` };
      });
    }

    await context.runOperation(
      module,
      `${label}-导出${tab ? `-${tab}` : ''}`,
      async () => {
        const exported = await page.analysis.exportTable();
        return exported
          ? {}
          : { error: `未找到分析表格导出入口：${label}` };
      }
    );
  }

  if (tabs.length > 1) {
    await page.analysis.clickTableTab(tabs[0]);
  }
}

/** 覆盖嵌套分析页面的维度导出与图表详情。 */
async function runNestedAnalysisCoverage(
  context: DatabaseSmokeRunContext,
  label: string
): Promise<void> {
  const { page, module, profile } = context;

  if (await page.analysis.hasDimensionsPopup()) {
    await context.runOperation(module, `${label}-全选分析维度`, async () => {
      const enabled = await page.analysis.enableAllDimensions();
      return enabled
        ? {}
        : { error: `分析维度全选失败：${label}` };
    });
  }

  await context.runOperation(module, `${label}-滚动加载`, async () => {
    await page.analysis.scrollToBottom();
    return {};
  });

  if (await page.analysis.hasTable()) {
    await runTableCoverage(context, `${label}-关联页表格`);
  }

  if (await page.analysis.hasDimensionExport()) {
    await context.runOperation(module, `${label}-分析维度导出`, async () => {
      const exported = await page.analysis.exportDimensions();
      return exported ? {} : { error: `分析维度导出失败：${label}` };
    });
  }

  const analysisPageUrl = page.analysis.getCurrentUrl();
  const titles = await page.analysis.getChartDetailTitles(
    profile.analysisCoverage?.maxChartDetails ?? 2
  );
  for (const title of titles) {
    let opened = false;
    await context.runOperation(
      module,
      `${label}-图表下钻-${title}`,
      async () => {
        opened = await page.analysis.openChartDetail(title);
        return opened
          ? {}
          : { error: `未找到可下钻图表：${title}` };
      }
    );
    if (!opened) {
      continue;
    }

    await runTableCoverage(context, `${label}-${title}`);
    await context.runOperation(
      module,
      `${label}-${title}-返回分析页`,
      async () => {
        const navigated = await page.analysis.gotoUrl(analysisPageUrl);
        return navigated ? {} : { error: `返回分析页失败：${label}` };
      }
    );
  }
}

/**
 * 图表分析模块扩展：覆盖分析下钻、嵌套分析与关联导出子流程。
 */
export async function runAnalysisCoverage(
  context: DatabaseSmokeRunContext
): Promise<void> {
  const { page, module, profile } = context;
  const coverage = profile.analysisCoverage;
  if (!coverage || coverage.chartDetailTitles.length === 0) {
    return;
  }

  const chartTab = profile.capabilities.chart.tabs?.[0];
  for (const [index, title] of coverage.chartDetailTitles.entries()) {
    let opened = false;
    await context.runOperation(module, `分析下钻-${title}`, async () => {
      opened = await page.analysis.openChartDetail(title);
      return opened ? {} : { error: `未找到图表分析下钻标题：${title}` };
    });
    if (!opened) {
      continue;
    }

    await runTableCoverage(context, `分析下钻-${title}`);

    let nestedOpened = false;
    await context.runOperation(
      module,
      `分析下钻-${title}-关联分析`,
      async () => {
        nestedOpened = await page.analysis.openFirstTableLink();
        return nestedOpened
          ? {}
          : { error: `分析表格未找到关联分析入口：${title}` };
      }
    );
    if (nestedOpened) {
      await runNestedAnalysisCoverage(context, `分析下钻-${title}`);
    }

    if (index < coverage.chartDetailTitles.length - 1) {
      await context.runOperation(
        module,
        `分析下钻-${title}-返回图表分析`,
        async () => {
          await page.goto(profile);
          if (!chartTab) {
            return {};
          }
          // 先挂图表接口监听再点页签（与 图表分析模块初始化同口径），未命中退化为等遮罩消失。
          const chartRequestPromise = page.waitForNextApi({
            apiSeg: profile.apiSeg,
            hints: CHART_API_HINTS,
            timeoutMs: 20_000
          });
          const clicked = await page.chart.open(chartTab);
          if (clicked) {
            await chartRequestPromise;
          }
          await page.waitForBusyGone();
          return clicked ? {} : { error: `返回图表分析失败：${chartTab}` };
        }
      );
    }
  }
}
