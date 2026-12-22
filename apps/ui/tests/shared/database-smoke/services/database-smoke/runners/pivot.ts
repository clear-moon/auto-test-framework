import {
  API_NAV_TIMEOUT_MS,
  API_OPTIONAL_TIMEOUT_MS
} from '../../../components/database/database-interactions.component.js';
import type { DatabaseSmokeModuleRunner } from './types.js';
import {
  isCapabilityEnabled,
  missingOperationOutcome,
  recordMissingCapability
} from './capabilities.js';

/**
 * 数据透视模块：验证数据透视、统计切换和导出（等透视接口 / 弹层，不用固定 sleep）。
 */
export const runPivot: DatabaseSmokeModuleRunner = async (context) => {
  const { page, module, profile } = context;
  const capability = profile.capabilities.pivot;
  const tab = capability.tabs?.[0] ?? '数据透视';

  if (!isCapabilityEnabled(context, capability, tab)) {
    return;
  }

  const hasTab = await page.pivot.hasTab(tab);
  if (
    !hasTab &&
    !recordMissingCapability(
      context,
      capability,
      `透视-${tab}`,
      `当前数据库无数据透视页签：${tab}`
    )
  ) {
    return;
  }

  await context.runOperation(module, '透视-打开面板', async () => {
    // 打开透视面板会拉 pivot_config，先挂监听再点页签，替代 6s 盲等；未点中不空等。
    const configRequestPromise = page.waitForNextApi({
      apiSeg: profile.apiSeg,
      hints: ['pivot_config'],
      timeoutMs: 20_000
    });
    const clicked = await page.pivot.open(tab);
    if (!clicked) {
      return { error: '数据透视页签点击失败' };
    }
    await configRequestPromise;
    await page.waitForBusyGone();
    return {};
  });

  await context.runOperation(module, '透视-确定', async () => {
    // 确定后走 pivot_composite_main（精确统计为 precision_list），先挂监听再点；
    // 透视计算可慢保留较长超时，但未点中「确定」不得空等 60s。
    const compositeRequestPromise = page.waitForNextApi({
      apiSeg: profile.apiSeg,
      hints: ['pivot_composite_main', 'pivot_precision_list'],
      timeoutMs: 60_000
    });
    const clicked = await page.interactions.clickText('确定', {
      maxWidth: 120
    });
    if (!clicked) {
      return { error: '透视面板未就绪' };
    }
    await compositeRequestPromise;
    await page.waitForBusyGone();
    return {};
  });

  const operationLabels = [
    ...(capability.requiredOperations ?? []),
    ...(capability.optionalOperations ?? [])
  ];
  const optionalLabels = new Set(capability.optionalOperations ?? []);
  for (const label of operationLabels) {
    await context.runOperation(module, `透视-${label}`, async () => {
      // 统计切换先挂 pivot 接口监听再点（导航口径 8s）；未命中退化为等遮罩消失。
      const pivotRequestPromise = page.waitForNextApi({
        apiSeg: profile.apiSeg,
        hints: ['pivot'],
        timeoutMs: API_NAV_TIMEOUT_MS
      });
      const clicked = await page.pivot.clickOperation(label);
      if (!clicked) {
        await page.closeOverlays(profile);
        return optionalLabels.has(label)
          ? { warning: '当前数据库未提供该透视控件' }
          : missingOperationOutcome(
              capability.mode,
              `未找到透视控件：${label}`
            );
      }
      await pivotRequestPromise;
      await page.waitForBusyGone(2_000);
      await page.closeOverlays(profile);
      return {};
    });
  }

  const expandIcons = await page.pivot.discoverExpandIcons();
  for (const index of [...expandIcons].reverse().slice(0, 2)) {
    await context.runOperation(module, '透视-展开结果子表', async () => {
      const clicked = await page.pivot.clickExpandIcon(index);
      // 展开为前端行为，等渲染遮罩消失即可（可选口径 3s），替代 6s 盲等。
      await page.waitForBusyGone(API_OPTIONAL_TIMEOUT_MS);
      return clicked ? {} : { warning: '透视结果展开图标已失效' };
    });
  }

  await context.runOperation(module, '透视-查看详情', async () => {
    const clicked = await page.pivot.clickVisibleText('透视详情');
    // 等详情弹层出现替代 6s 盲等。
    await page.waitForOverlayVisible(5_000);
    return clicked ? {} : { warning: '未发现透视详情入口' };
  });

  await context.runOperation(module, '透视-详情导出', async () => {
    // 详情导出走 pivot_precision_export，先挂监听再点（导航口径 8s），替代 6s 盲等。
    const exportRequestPromise = page.waitForNextApi({
      apiSeg: profile.apiSeg,
      hints: ['pivot', 'export'],
      timeoutMs: API_NAV_TIMEOUT_MS
    });
    const clicked = await page.pivot.clickVisibleText('导出透视表');
    if (clicked) {
      await exportRequestPromise;
    }
    await page.waitForBusyGone();
    return clicked ? {} : { warning: '未发现透视详情导出入口' };
  });

  await context.runOperation(module, '透视-详情更多', async () => {
    const clicked = await page.pivot.hoverFirstMoreCell();
    // hover 浮层加载在组件内已等面板可见，这里只收尾遮罩，替代 5s 盲等。
    await page.waitForBusyGone(2_000);
    await page.closeOverlays(profile);
    return clicked ? {} : { warning: '未发现透视详情更多入口' };
  });
};
