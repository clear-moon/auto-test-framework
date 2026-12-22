import { test } from '@playwright/test';
import type { DatabaseFilterKind } from '../../../components/database/filter-panel.component.js';
import type { DatabaseSmokeModuleRunner } from './types.js';
import {
  isCapabilityEnabled,
  recordMissingCapability
} from './capabilities.js';

/**
 * 筛选项模块：按筛选项类型抽样验证搜索和重置（每种类型最多 maxFiltersPerKind 个，默认 1）。
 */
export const runFilters: DatabaseSmokeModuleRunner = async (context) => {
  const { page, module, profile } = context;
  const capability = profile.capabilities.filters;
  if (!isCapabilityEnabled(context, capability, '筛选项')) {
    return;
  }

  const filters = await test.step('发现筛选项', async () =>
    page.filters.discoverFilters()
  );
  if (
    filters.length === 0 &&
    !recordMissingCapability(
      context,
      capability,
      '发现筛选项',
      '未发现任何可见筛选项'
    )
  ) {
    return;
  }

  // 先分离非交互项：每种发现的 none 各记一次 warning，不参与抽样、不点击。
  const interactive: {
    index: number;
    name: string;
    kind: DatabaseFilterKind;
  }[] = [];
  for (const filter of filters) {
    if (filter.kind === 'none') {
      context.addWarning({
        module,
        operation: `筛选-${filter.name}(none)`,
        message: '非交互控件，跳过'
      });
      continue;
    }
    interactive.push(filter);
  }

  // 按 DOM 发现顺序，每种类型取最多 maxFiltersPerKind（默认 1）个交互筛选项。
  const maxPerKind = profile.maxFiltersPerKind ?? 1;
  const kindCounts = new Map<DatabaseFilterKind, number>();
  const sampled = interactive.filter((filter) => {
    const used = kindCounts.get(filter.kind) ?? 0;
    if (used >= maxPerKind) {
      return false;
    }
    kindCounts.set(filter.kind, used + 1);
    return true;
  });
  context.addWarning({
    module,
    operation: '筛选项抽样',
    message: `筛选项抽样：发现 ${interactive.length}，执行 ${sampled.length}（每种类型最多 ${maxPerKind} 个）`
  });

  await page.filters.resetFilters(profile);
  for (const filter of sampled) {
    const operation = `筛选-${filter.name}(${filter.kind})`;
    const optionalFilter = profile.optionalFilters?.some((label) =>
      filter.name.startsWith(label)
    );

    await context.runOperation(module, operation, async () => {
      const totalBefore = await page.table.readVisibleTotal();
      await page.closeOverlays(profile);
      const applied = await page.filters.applyFilter(filter, profile);
      if (!applied) {
        return optionalFilter
          ? { warning: `可选筛选项未能应用：${filter.kind}` }
          : { error: `未能应用筛选项类型：${filter.kind}` };
      }
      const sampleValue = page.filters.resolveSample(filter.name, profile);
      const canAssertEmpty =
        (filter.kind === 'text' || filter.kind === 'combobox') &&
        (await page.table.hasTextInRows(sampleValue));
      // searchSummary 内部已挂列表接口等待，无需额外 sleep。
      const searchResult = await page.table.searchSummary(profile);
      if (searchResult.error) {
        return optionalFilter
          ? { warning: searchResult.error }
          : {
              error: searchResult.error,
              kind: searchResult.error.includes('45s') ? 'timeout' : 'ui'
            };
      }
      // 接口已返回，等渲染遮罩收尾后再核对页面总数。
      await page.waitForBusyGone();

      const totalAfter = await page.table.waitForVisibleTotal(
        searchResult.total
      );
      if (
        canAssertEmpty &&
        totalBefore !== null &&
        totalBefore > 0 &&
        ((searchResult.total !== null && searchResult.total === 0) ||
          (searchResult.rows !== null && searchResult.rows === 0))
      ) {
        const message = `搜索前总数 ${totalBefore}，搜索后结果为空`;
        return optionalFilter
          ? { warning: message }
          : { error: message, kind: 'ui' };
      }
      if (
        searchResult.total !== null &&
        totalAfter !== null &&
        searchResult.total !== totalAfter
      ) {
        const message = `列表接口总数 ${searchResult.total} 与页面总数 ${totalAfter} 不一致`;
        return optionalFilter
          ? { warning: message }
          : { error: message, kind: 'ui' };
      }

      return {};
    });
    await page.filters.resetFilters(profile);
  }
};
