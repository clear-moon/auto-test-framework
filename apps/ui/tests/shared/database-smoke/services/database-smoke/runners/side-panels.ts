import type { DatabaseSmokeModuleRunner } from './types.js';
import {
  isCapabilityEnabled,
  missingOperationOutcome,
  recordMissingCapability
} from './capabilities.js';

/**
 * 周边功能模块：验证检索设置、收藏、历史和下载记录入口。
 */
export const runSidePanels: DatabaseSmokeModuleRunner = async (context) => {
  const { page, module, profile } = context;
  const capability = profile.capabilities.sidePanels;

  if (!isCapabilityEnabled(context, capability, '周边功能')) {
    return;
  }

  const operationLabels = [
    ...(capability.requiredOperations ?? []),
    ...(capability.optionalOperations ?? [])
  ];
  const optionalLabels = new Set(capability.optionalOperations ?? []);
  for (const label of operationLabels) {
    const hasEntry = await page.interactions.hasText(label, { maxWidth: 160 });
    if (!hasEntry) {
      recordMissingCapability(
        context,
        optionalLabels.has(label)
          ? { mode: 'optional' }
          : capability,
        `周边-${label}`,
        `未找到周边功能入口：${label}`
      );
      continue;
    }

    await context.runOperation(module, `周边-${label}`, async () => {
      // openSidePanel 内部已等对应 drawer / modal 出现，删除原 6s 盲等。
      const opened = await page.exportAndSidePanel.openSidePanel(label);
      await page.closeOverlays(profile);
      return opened
        ? {}
        : missingOperationOutcome(
            optionalLabels.has(label) ? 'optional' : capability.mode,
            `周边功能入口不可用：${label}`
          );
    });
  }
};
