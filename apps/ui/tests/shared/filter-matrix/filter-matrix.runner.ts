import type {
  FilterCatalog,
  FilterCatalogField
} from './models/filter-catalog.model.js';
import type {
  DatabaseSmokeModuleRunner,
  DatabaseSmokeRunContext
} from '../database-smoke/services/database-smoke/runners/types.js';
import {
  loadFilterCatalog,
  resolveCatalogFileName,
  resolveFilterCatalogBiz
} from './filter-catalog.js';
import {
  resolveFilterWidgetProcedure,
  runBatchSearch
} from './filter-widgets/index.js';
import { setActiveFilterCatalog } from './filter-widgets/locate-row.js';
import { createFilterWidgetSession } from './filter-widget-session.js';

/**
 * 加载 catalog、记下同名 nth，并按需校验目标库 URL。
 * catalog 缺失时记失败并返回 null。
 */
async function prepareFilterCatalog(
  context: DatabaseSmokeRunContext
): Promise<FilterCatalog | null> {
  const { module, profile } = context;
  const catalogBiz = resolveFilterCatalogBiz(profile.locale);
  const catalog = loadFilterCatalog(catalogBiz, profile.id);
  if (!catalog) {
    await context.runOperation(module, '加载筛选项清单', async () => ({
      error: `未找到筛选项 catalog：tests/shared/filter-matrix/catalog/${resolveCatalogFileName(profile.id)}/library.json`,
      kind: 'ui'
    }));
    return null;
  }

  setActiveFilterCatalog(catalog.fields);

  if (profile.expectedTableId !== undefined) {
    await context.runOperation(module, '校验目标库', async () => {
      const expected = `/table/${profile.expectedTableId}`;
      return context.page.page.url().includes(expected)
        ? {}
        : {
            error: `目标库 URL 不匹配，期望包含 ${expected}，实际为 ${context.page.page.url()}`,
            kind: 'ui'
          };
    });
  }

  return catalog;
}

/**
 * 在当前已打开的列表页上跑一个筛选项的控件剧本。
 */
async function runOneFilterField(
  context: DatabaseSmokeRunContext,
  field: FilterCatalogField
): Promise<void> {
  const { module } = context;

  if (field.skipReason) {
    context.addWarning({
      module,
      operation: `逐项检索-${field.label}`,
      message: field.skipReason
    });
    return;
  }

  const procedure = resolveFilterWidgetProcedure(field.type);
  if (!procedure) {
    await context.runOperation(
      module,
      `逐项检索-${field.label}`,
      async () => ({
        error: `未登记筛选项类型：${field.label}(${field.type})`,
        kind: 'ui'
      })
    );
    return;
  }

  const session = createFilterWidgetSession(context, field);
  await procedure(session);
  if (field.batch) {
    await runBatchSearch(session);
  }
}

/**
 * 只跑 catalog 中的一个筛选项。同名 label 的 nth 仍按整份 catalog 计算。
 */
export function createRunFilterField(
  field: FilterCatalogField
): DatabaseSmokeModuleRunner {
  return async (context) => {
    const catalog = await prepareFilterCatalog(context);
    if (!catalog) {
      return;
    }
    await runOneFilterField(context, field);
  };
}

/**
 * 进页后按 catalog 顺序串跑全部筛选项；每项仍重置后检索，不累积条件。
 */
export function createRunAllFilterFields(): DatabaseSmokeModuleRunner {
  return async (context) => {
    const catalog = await prepareFilterCatalog(context);
    if (!catalog) {
      return;
    }
    for (const field of catalog.fields) {
      await runOneFilterField(context, field);
    }
  };
}
