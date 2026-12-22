import type { FilterCatalogField } from './models/filter-catalog.model.js';
import type {
  FilterWidgetSession,
  FilterWidgetStepResult
} from './filter-widgets/types.js';
import type { DatabaseSmokeRunContext } from '../database-smoke/services/database-smoke/runners/types.js';

/**
 * 用冒烟 runner 上下文注入控件剧本的 reset / search / runStep。
 * 搜索、重置仍走 DatabasePage 现有方法，不在控件里重写。
 */
export function createFilterWidgetSession(
  context: DatabaseSmokeRunContext,
  field: FilterCatalogField
): FilterWidgetSession {
  const { page, module, profile } = context;
  return {
    page: page.page,
    field,
    profile,
    sample: page.filters.resolveSample(field.label, profile),
    async reset() {
      await page.filters.resetFilters(profile);
    },
    async search(): Promise<FilterWidgetStepResult> {
      const searchResult = await page.table.searchSummary(
        profile,
        profile.listEndpoint
      );
      if (!searchResult.error) {
        return { total: searchResult.total };
      }
      return {
        error: searchResult.error,
        kind: searchResult.error.includes('45s') ? 'timeout' : 'ui',
        total: searchResult.total
      };
    },
    async runStep(name, action) {
      await context.runOperation(module, name, action);
    }
  };
}
