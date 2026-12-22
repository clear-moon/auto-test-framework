import type {
  PlaywrightTestArgs,
  PlaywrightTestOptions,
  PlaywrightWorkerArgs,
  PlaywrightWorkerOptions,
  TestType
} from '@playwright/test';
import {
  attachDatabaseSmokeReport,
  expectDatabaseSmokeClean
} from './assertions/database-smoke.assertions.js';
import type {
  DatabaseSmokeProfile,
  DatabaseSmokeReport
} from './models/database-smoke.model.js';

/** 薄入口可传入的 test：只要带 databaseExportMatrixService fixture 与标准选项即可。 */
export type DatabaseExportMatrixTest = TestType<
  PlaywrightTestArgs &
    PlaywrightTestOptions & {
      databaseExportMatrixService: {
        check(profile: DatabaseSmokeProfile): Promise<DatabaseSmokeReport>;
      };
    },
  PlaywrightWorkerArgs & PlaywrightWorkerOptions
>;

/** 导出矩阵用例注册参数。 */
export interface DatabaseExportMatrixCaseOptions {
  /** 业务线标签，例如 `@demo`，用于区分不同部署。 */
  bizTag?: string;
}

/**
 * 为一个数据库注册列表导出矩阵用例：薄入口只绑库身份，流程走共享引擎。
 * 实际轮次按 profile.exportModes 过滤，缺省为列表数据 + 自定义。
 *
 * 用例标题追加 `@db-<profile.id>` 与 `@export-matrix` 标签，
 * 供 `npx playwright test --grep` 选择目标库。
 */
export function defineDatabaseExportMatrixCase(
  test: DatabaseExportMatrixTest,
  profile: DatabaseSmokeProfile,
  options: DatabaseExportMatrixCaseOptions = {}
): void {
  const { bizTag } = options;
  const title = [
    '导出矩阵与任务轮询',
    bizTag,
    `@db-${profile.id}`,
    '@export-matrix'
  ]
    .filter((tag): tag is string => Boolean(tag))
    .join(' ');

  test.describe(`${profile.name} 列表导出矩阵`, () => {
    test.describe.configure({
      timeout: profile.timeoutMs ?? 600_000
    });

    test(title, async ({ databaseExportMatrixService }, testInfo) => {
      const report = await databaseExportMatrixService.check(profile);

      await attachDatabaseSmokeReport(
        testInfo,
        `${profile.id}-export-matrix.json`,
        report
      );

      expectDatabaseSmokeClean(report);
    });
  });
}
