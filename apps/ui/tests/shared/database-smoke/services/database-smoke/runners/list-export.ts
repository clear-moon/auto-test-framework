import type { DatabaseSmokeModuleRunner } from './types.js';
import {
  isCapabilityEnabled,
  missingOperationOutcome,
  recordMissingCapability
} from './capabilities.js';

/**
 * 列表导出模块：验证列表导出弹层和导出任务接口。
 */
export const runListExport: DatabaseSmokeModuleRunner = async (context) => {
  const { page, module, profile } = context;
  const capability = profile.capabilities.listExport;
  const downloadCapability = profile.capabilities.downloadRecord;
  const entry = capability.requiredOperations?.[0] ?? '导出';
  let downloadCountBefore: number | null = null;

  if (!isCapabilityEnabled(context, capability, entry)) {
    return;
  }

  if (isCapabilityEnabled(context, downloadCapability, '下载记录-导出前')) {
    await context.runOperation(module, '下载记录-导出前', async () => {
        const opened = await page.exportAndSidePanel.openDownloadRecord(profile);
      if (!opened) {
        return missingOperationOutcome(
          downloadCapability.mode,
          '未找到下载记录入口'
        );
      }
      const records = await page.exportAndSidePanel.readDownloadRecords();
      downloadCountBefore = records.count;
      await page.exportAndSidePanel.closeDownloadRecord(profile);
      return {};
    });
  }

  const hasEntry = await page.interactions.hasText(entry, {
    maxWidth: 120,
    last: true
  });
  if (
    !hasEntry &&
    !recordMissingCapability(
      context,
      capability,
      `列表导出-${entry}`,
      `未找到列表导出入口：${entry}`
    )
  ) {
    return;
  }

  await context.runOperation(module, '列表-导出(弹层+确定)', async () => {
    // exportList 内部已等「导出数据」弹层与 export_conf / export_task，删除原 10s 盲等。
    const exported = await page.exportAndSidePanel.exportList(profile);
    return exported ? {} : { error: '列表导出入口或确认按钮不可用' };
  });

  if (isCapabilityEnabled(context, downloadCapability, '下载记录-导出后')) {
    await context.runOperation(module, '下载记录-导出后', async () => {
        const opened = await page.exportAndSidePanel.openDownloadRecord(profile);
      if (!opened) {
        return missingOperationOutcome(
          downloadCapability.mode,
          '未找到下载记录入口'
        );
      }
      const records = await page.exportAndSidePanel.readDownloadRecords();
      await page.exportAndSidePanel.closeDownloadRecord(profile);
      if (downloadCountBefore === null) {
        return { warning: '导出前未能取得下载记录基线' };
      }
      if (records.count <= downloadCountBefore) {
        return missingOperationOutcome(
          downloadCapability.mode,
          '导出后下载记录未新增'
        );
      }
      return {};
    });
  }
};
