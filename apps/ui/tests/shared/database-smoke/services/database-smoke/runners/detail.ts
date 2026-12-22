import type { DatabaseSmokeModuleRunner } from './types.js';
import {
  isCapabilityEnabled,
  missingOperationOutcome,
  recordMissingCapability
} from './capabilities.js';
import type { DatabaseSmokeRunContext } from './types.js';

/** 逆序执行详情页发现到的控件，避免 DOM 变化导致索引漂移。 */
async function runIndexedDetailOperations(
  context: DatabaseSmokeRunContext,
  prefix: string,
  items: ReadonlyArray<{ index: number; label: string }>,
  click: (index: number) => Promise<boolean>,
  waitMs: number
): Promise<void> {
  for (const item of [...items].reverse()) {
    await context.runOperation(
      context.module,
      `${prefix}-${item.label.slice(0, 24)}`,
      async () => {
        const clicked = await click(item.index);
        await context.page.waitForUiSettle(waitMs);
        await context.page.closeOverlays(context.profile);
        await context.page.page.keyboard.press('Escape').catch(() => undefined);
        return clicked
          ? {}
          : { warning: `${prefix}控件已失效：${item.label}` };
      }
    );
  }
}

/** 遍历当前可见详情筛选触发器。 */
async function runDetailFilters(
  context: DatabaseSmokeRunContext,
  prefix: string
): Promise<void> {
  const filterTriggers = await context.page.detail.discoverVisibleFilterTriggers();
  await runIndexedDetailOperations(
    context,
    prefix,
    filterTriggers,
    (index) => context.page.detail.clickVisibleFilterTrigger(index),
    2_500
  );
}

/** 遍历当前可见详情安全动作，单次最多执行 8 项。 */
async function runDetailActions(
  context: DatabaseSmokeRunContext,
  prefix: string
): Promise<void> {
  const safeActions = (
    await context.page.detail.discoverSafeActions()
  ).slice(0, 8);
  await runIndexedDetailOperations(
    context,
    prefix,
    safeActions,
    (index) => context.page.detail.clickSafeAction(index),
    2_000
  );
}

/**
 * 详情页模块：从首行进入详情页并遍历可见只读能力。
 */
export const runDetail: DatabaseSmokeModuleRunner = async (context) => {
  const { page, module, profile } = context;
  const capability = profile.capabilities.detail;

  if (!isCapabilityEnabled(context, capability, '详情页')) {
    return;
  }

  await context.runOperation(module, '详情页-首行跳转', async () => {
    const clicked = await page.detail.clickFirstRowDetail();
    if (!clicked) {
      return missingOperationOutcome(
        capability.mode,
        '未找到列表首行详情入口'
      );
    }
    const ready = await page.detail.waitForDetailReady();
    await page.waitForUiSettle(5_000);
    return ready ? {} : { error: '详情页路由未完成跳转' };
  });

  const menuItems = await page.detail.discoverMenuItems();
  if (
    menuItems.length === 0 &&
    !recordMissingCapability(
      context,
      capability,
      '详情页-快捷导航',
      '未发现详情页快捷导航'
    )
  ) {
    return;
  }

  for (const label of menuItems) {
    await context.runOperation(module, `详情菜单-${label}`, async () => {
      const clicked = await page.detail.clickMenuItem(label);
      return clicked
        ? {}
        : missingOperationOutcome(
            capability.mode,
            `详情菜单不可用：${label}`
          );
    });
    await context.runOperation(module, `详情-${label}-导出`, async () => {
      if (await page.detail.hasTabsForSection(label)) {
        return {};
      }
      const exported = await page.detail.clickExportForSection(label);
      await page.waitForUiSettle(3_000);
      await page.closeOverlays(profile);
      return exported
        ? {}
        : { warning: `当前详情区块没有导出入口：${label}` };
    });
  }

  const tabs = await page.detail.discoverVisibleTabs();
  for (const tab of [...tabs].reverse()) {
    await context.runOperation(
      module,
      `详情子页签-${tab.label.slice(0, 24)}`,
      async () => {
        const clicked = await page.detail.clickVisibleTab(tab.index);
        await page.waitForUiSettle(3_000);
        return clicked
          ? {}
          : { warning: `详情子页签已失效：${tab.label}` };
      }
    );
    await context.runOperation(module, `详情-${tab.label}-导出`, async () => {
      const exported = await page.detail.clickExportForActiveTab(tab.label);
      await page.waitForUiSettle(3_000);
      await page.closeOverlays(profile);
      return exported
        ? {}
        : { warning: `当前详情子页签没有导出入口：${tab.label}` };
    });
    await runDetailFilters(context, `详情-${tab.label}-筛选`);
    await runDetailActions(context, `详情-${tab.label}-只读动作`);
  }

  if (tabs.length === 0) {
    await runDetailFilters(context, '详情筛选');
    await runDetailActions(context, '详情只读动作');
  }

  const sortHeaders = await page.table.discoverSortableHeaders();
  if (sortHeaders.length > 0) {
    await context.runOperation(module, '详情页-首个排序', async () => {
      const clicked = await page.table.clickSortHeader(0);
      await page.waitForUiSettle(2_500);
      return clicked ? {} : { error: '详情页排序点击失败' };
    });
  }

  await context.runOperation(module, '详情页-下一页', async () => {
    const clicked = await page.table.clickNextPage();
    await page.waitForUiSettle(2_500);
    return clicked ? {} : { warning: '当前详情页没有下一页' };
  });

  await context.runOperation(module, '详情页-只读操作', async () => {
    const action = await page.detail.clickFirstReadOnlyAction();
    if (!action) {
      return { warning: '当前详情页没有可遍历的只读弹层入口' };
    }
    await page.waitForUiSettle(2_500);
    await page.detail.closeOverlays();
    return {};
  });
};
