import { expect, type TestInfo } from '@playwright/test';
import type { DatabaseSmokeReport } from '../models/database-smoke.model.js';

/**
 * 把模块 JSON 报告挂到当前 Playwright 用例，供 HTML 报告下载。
 */
export async function attachDatabaseSmokeReport(
  testInfo: TestInfo,
  name: string,
  report: DatabaseSmokeReport
): Promise<void> {
  await testInfo.attach(name, {
    body: JSON.stringify(report, null, 2),
    contentType: 'application/json'
  });
}

/**
 * 校验单相数据库冒烟没有接口、页面或提示错误。
 */
export function expectDatabaseSmokeClean(report: DatabaseSmokeReport): void {
  const details = report.issues
    .map((issue) => {
      const target = [issue.path, issue.status, issue.code]
        .filter((value) => value !== undefined && value !== null)
        .join(' / ');
      return `[${issue.kind}] ${issue.operation}: ${issue.message}${
        target ? ` (${target})` : ''
      }`;
    })
    .join('\n');

  expect(
    report.issues,
    `${report.profileId} ${report.module} 模块存在 ${report.issues.length} 个问题\n${details}`
  ).toEqual([]);
}
