import {
  API_NAV_TIMEOUT_MS,
  API_OPTIONAL_TIMEOUT_MS
} from '../../../components/database/database-interactions.component.js';
import type { DatabaseSmokeRunContext } from './types.js';
import type { DatabaseSmokeModuleRunner } from './types.js';
import {
  isCapabilityEnabled,
  missingOperationOutcome,
  recordMissingCapability
} from './capabilities.js';

/**
 * 执行单个列表视图的排序和分页。
 */
async function runListView(
  context: DatabaseSmokeRunContext,
  label: string,
  endpoint: string,
  switchView: boolean
): Promise<void> {
  const { page, module, profile } = context;
  const capability = profile.capabilities.list;
  const prefix = label ? `${label}-` : '';

  if (switchView) {
    await context.runOperation(module, `列表视图-${label}`, async () => {
      // withEndpointResponse 内部已定向等列表接口，不再追加固定 settle。
      const error = await page.table.withEndpointResponse(
        profile,
        endpoint,
        async () => page.table.clickBrowseTab(label)
      );
      return error
        ? {
            error,
            kind: error.includes('45s') ? 'timeout' : 'ui'
          }
        : {};
    });
  }

  const sortHeaders = (
    await page.table.discoverSortableHeaders()
  ).slice(0, profile.maxSortableColumns ?? 4);

  if (sortHeaders.length === 0) {
    recordMissingCapability(
      context,
      capability,
      `${prefix}排序`,
      '未发现可排序表头'
    );
  }

  for (const [index, sortLabel] of sortHeaders.entries()) {
    await context.runOperation(module, `${prefix}排序-${sortLabel}`, async () => {
      const error = await page.table.withEndpointResponse(
        profile,
        endpoint,
        async () => page.table.clickSortHeader(index)
      );
      return error
        ? {
            error,
            kind: error.includes('45s') ? 'timeout' : 'ui'
          }
        : {};
    });
  }

  await context.runOperation(module, `${prefix}分页-下一页`, async () => {
    const error = await page.table.withEndpointResponse(
      profile,
      endpoint,
      async () => page.table.clickNextPage()
    );
    if (!error) {
      return {};
    }
    if (error === '未触发列表操作') {
      return missingOperationOutcome(
        capability.mode,
        '未找到可用的下一页按钮'
      );
    }
    return {
      error,
      kind: error.includes('45s') ? 'timeout' : 'ui'
    };
  });

  const filterTriggers = await page.table.discoverFilterTriggers();
  for (const trigger of [...filterTriggers].reverse()) {
    await context.runOperation(
      module,
      `${prefix}表头筛选-${trigger.label.slice(0, 20)}`,
      async () => {
        const clicked = await page.table.clickFilterTrigger(trigger.index);
        // 等表头筛选下拉面板可见替代固定 sleep。
        await page.page
          .locator('.ant-table-filter-dropdown, .el-table-filter')
          .first()
          .waitFor({ state: 'visible', timeout: 3_000 })
          .catch(() => undefined);
        await page.closeOverlays(profile);
        await page.page.keyboard.press('Escape').catch(() => undefined);
        return clicked
          ? {}
          : { warning: `表头筛选控件已失效：${trigger.label}` };
      }
    );
  }

  const rowActions = await page.table.discoverRowActions(profile, 3);
  for (const action of [...rowActions].reverse()) {
    await context.runOperation(
      module,
      `${prefix}列表弹层-${action.label.slice(0, 20)}`,
      async () => {
        const clicked = await page.table.clickRowAction(profile, action.index);
        // 等弹层（drawer / modal）出现替代 5s 盲等。
        await page.waitForOverlayVisible(5_000);
        const overlayTabs = await page.table.discoverOverlayTabs();
        for (const tab of [...overlayTabs].reverse()) {
          const tabClicked = await page.table.clickOverlayTab(tab.index);
          await page.waitForBusyGone();
          if (!tabClicked) {
            context.addWarning({
              module,
              operation: `${prefix}弹层页签-${tab.label.slice(0, 20)}`,
              message: '弹层页签已失效'
            });
          }
        }
        const exportLabel = await page.table.clickOverlayExport(profile);
        if (exportLabel) {
          await page.waitForBusyGone();
        }
        await page.closeOverlays(profile);
        await page.page.keyboard.press('Escape').catch(() => undefined);
        return clicked
          ? {}
          : { warning: `列表只读入口已失效：${action.label}` };
      }
    );
  }
}

/**
 * 列表与浏览维模块：验证多列表视图、排序、分页、浏览维和子表下钻。
 */
export const runList: DatabaseSmokeModuleRunner = async (context) => {
  const { page, module, profile } = context;
  const listCapability = profile.capabilities.list;

  if (isCapabilityEnabled(context, listCapability, '列表')) {
    const views = listCapability.views;
    if (views?.length) {
      for (const [index, view] of views.entries()) {
        await runListView(context, view.label, view.endpoint, index > 0);
      }
    } else {
      await runListView(context, '', profile.listEndpoint, false);
    }
  }

  const browseCapability = profile.capabilities.browse;
  if (!isCapabilityEnabled(context, browseCapability, '浏览维')) {
    return;
  }

  const browseTabs = await page.table.discoverBrowseTabs(profile);
  if (
    browseTabs.length === 0 &&
    !recordMissingCapability(
      context,
      browseCapability,
      '浏览维',
      '当前数据库没有可见浏览维页签'
    )
  ) {
    return;
  }

  for (const expected of browseCapability.tabs ?? []) {
    if (!browseTabs.some((tab) => tab.includes(expected))) {
      recordMissingCapability(
        context,
        browseCapability,
        `浏览维-${expected}`,
        `未发现预期浏览维页签：${expected}`
      );
    }
  }

  for (const tab of browseTabs) {
    await context.runOperation(
      module,
      `浏览维-${tab.slice(0, 16)}`,
      async () => {
        // 先挂 list/ 请求监听再点击（切页签按导航口径 8s），替代 5s 盲等。
        const browseRequestPromise = page.waitForNextApi({
          apiSeg: profile.apiSeg,
          hints: ['list/'],
          timeoutMs: API_NAV_TIMEOUT_MS
        });
        const clicked = await page.table.clickBrowseTab(tab);
        if (clicked) {
          await browseRequestPromise;
        }
        await page.waitForBusyGone();
        return clicked ? {} : { error: '浏览维页签点击失败' };
      }
    );

    const targets = await page.table.discoverSubTableTargets(
      profile.maxBrowseSubTableColumns ?? 8
    );
    if (targets.length === 0) {
      context.addWarning({
        module,
        operation: `子表-${tab.slice(0, 16)}`,
        message: '未发现可点击的计数单元格'
      });
      continue;
    }

    for (const target of targets) {
      await context.runOperation(
        module,
        `子表-${tab.slice(0, 16)}-col${target.index + 1}`,
        async () => {
          // 先挂 list/ 请求监听再点击（子表下钻按可选口径 3s），替代 2.5s 盲等。
          const subTableRequestPromise = page.waitForNextApi({
            apiSeg: profile.apiSeg,
            hints: ['list/'],
            timeoutMs: API_OPTIONAL_TIMEOUT_MS
          });
          const clicked = await page.table.clickSubTableTarget(target.index);
          if (clicked) {
            await subTableRequestPromise;
          }
          await page.closeOverlays(profile);
          return clicked ? {} : { error: '子表计数单元格点击失败' };
        }
      );
    }
  }
};
