import type { DatabaseSmokeModuleRunner } from './types.js';
import {
  isCapabilityEnabled,
  recordMissingCapability
} from './capabilities.js';

/**
 * 高级检索模块：验证高级检索的填值、搜索和重置。
 */
export const runAdvancedSearch: DatabaseSmokeModuleRunner = async (context) => {
  const { page, module, profile } = context;
  const capability = profile.capabilities.advancedSearch;
  const entry = capability.requiredOperations?.[0] ?? '高级检索';

  if (!isCapabilityEnabled(context, capability, entry)) {
    return;
  }

  const hasEntry = await page.advancedSearch.hasEntry(entry);
  if (
    !hasEntry &&
    !recordMissingCapability(
      context,
      capability,
      `高级检索-${entry}`,
      `未发现高级检索入口：${entry}`
    )
  ) {
    return;
  }

  await context.runOperation(module, '高级检索-打开', async () => {
    const opened = await page.advancedSearch.open(entry, profile);
    return opened ? {} : { error: `未找到高级检索入口：${entry}` };
  });

  await context.runOperation(module, '高级检索-填值+搜索', async () => {
    const filled = await page.advancedSearch.fillFirstValue(profile);
    if (!filled) {
      return { error: '未找到可填写的高级检索关键词框' };
    }

    // page.table.search 内部已定向等主列表接口，删除接口返回后的固定 settle。
    const searchError = await page.table.search(profile);
    return searchError
      ? {
          error: searchError,
          kind: searchError.includes('45s') ? 'timeout' : 'ui'
        }
      : {};
  });

  await context.runOperation(module, '高级检索-重置', async () => {
    // resetFilters(profile) 内部先挂 listEndpoint 监听再点击，替代原 4s 盲等。
    const reset = await page.filters.resetFilters(profile);
    return reset ? {} : { error: '无高级检索重置按钮' };
  });
};
