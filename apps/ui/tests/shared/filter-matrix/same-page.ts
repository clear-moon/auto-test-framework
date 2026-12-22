import type {
  PlaywrightTestArgs,
  PlaywrightTestOptions,
  PlaywrightWorkerArgs,
  PlaywrightWorkerOptions,
  TestType
} from '@playwright/test';
import type {
  DatabaseSmokeProfile
} from '../database-smoke/models/database-smoke.model.js';

/** 薄入口可传入的 test：只要带数据库筛选项矩阵 fixture 与标准选项即可。 */
export type SamePageFilterMatrixTest = TestType<
  PlaywrightTestArgs &
    PlaywrightTestOptions & {
      databaseFilterMatrixService: {
        checkAllFields(profile: DatabaseSmokeProfile): Promise<void>;
      };
    },
  PlaywrightWorkerArgs & PlaywrightWorkerOptions
>;

/** 同一页面逐项检索用例注册参数。 */
export interface SamePageFilterMatrixCaseOptions {
  /** 业务线标签，例如 `@demo`，用于区分不同部署。 */
  bizTag?: string;
}

/**
 * 为一个数据库注册同一页面逐项检索用例：薄入口只绑库身份，流程走共享引擎。
 *
 * 用例标题追加 `@db-<profile.id>`、`@filter-matrix` 与 `@same-page` 标签，
 * 供 `npx playwright test --grep` 选择目标库。
 */
export function defineSamePageFilterMatrixCase(
  test: SamePageFilterMatrixTest,
  profile: DatabaseSmokeProfile,
  options: SamePageFilterMatrixCaseOptions = {}
): void {
  const { bizTag } = options;
  const title = [
    '全部筛选项 @same-page',
    `@db-${profile.id}`,
    '@filter-matrix',
    bizTag
  ]
    .filter((tag): tag is string => Boolean(tag))
    .join(' ');

  test.describe(`${profile.name}筛选项同一页面逐项检索`, () => {
    test.describe.configure({
      timeout: profile.timeoutMs ?? 600_000
    });

    test(title, async ({ databaseFilterMatrixService }) => {
      await databaseFilterMatrixService.checkAllFields(profile);
    });
  });
}
