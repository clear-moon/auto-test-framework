import type {
  PlaywrightTestArgs,
  PlaywrightTestOptions,
  PlaywrightWorkerArgs,
  PlaywrightWorkerOptions,
  TestType
} from '@playwright/test';
import { expectDatabaseSmokeClean } from './assertions/database-smoke.assertions.js';
import type {
  DatabaseSmokeModule,
  DatabaseSmokeProfile,
  DatabaseSmokeReport
} from './models/database-smoke.model.js';
import {
  getDatabaseSmokeModuleName,
  type DatabaseSmokeModule as DatabaseSmokeModuleKey
} from './models/database-smoke.modules.js';

/** 数据库能力稳定 key，与 API 侧能力落位对齐。 */
export type DatabaseCapabilityKey = Exclude<
  DatabaseSmokeModuleKey,
  'compare'
>;

/** 共享冒烟服务在能力套件里需要的能力结构（业务线服务结构等价即可注入）。 */
interface DatabaseCapabilityService {
  runModule(
    module: DatabaseSmokeModule,
    profile: DatabaseSmokeProfile
  ): Promise<DatabaseSmokeReport>;
  checkFilters(profile: DatabaseSmokeProfile): Promise<DatabaseSmokeReport>;
  checkList(profile: DatabaseSmokeProfile): Promise<DatabaseSmokeReport>;
  checkAdvancedSearch(
    profile: DatabaseSmokeProfile
  ): Promise<DatabaseSmokeReport>;
  checkChart(profile: DatabaseSmokeProfile): Promise<DatabaseSmokeReport>;
  checkPivot(profile: DatabaseSmokeProfile): Promise<DatabaseSmokeReport>;
  checkListExport(profile: DatabaseSmokeProfile): Promise<DatabaseSmokeReport>;
  checkSidePanels(profile: DatabaseSmokeProfile): Promise<DatabaseSmokeReport>;
  checkDetail(profile: DatabaseSmokeProfile): Promise<DatabaseSmokeReport>;
}

/** 薄入口可传入的 test：只要带有 databaseSmokeService fixture 与标准选项即可。 */
export type DatabaseCapabilityTest = TestType<
  PlaywrightTestArgs &
    PlaywrightTestOptions & {
      databaseSmokeService: DatabaseCapabilityService;
    },
  PlaywrightWorkerArgs & PlaywrightWorkerOptions
>;

/** 单个能力用例的模块、中文名与服务入口。 */
interface DatabaseCapabilityCase {
  /** 稳定模块 key，同时是能力目录映射依据。 */
  module: DatabaseSmokeModule;
  /** 调用服务上与该能力一一对应的具名方法。 */
  run(
    service: DatabaseCapabilityService,
    profile: DatabaseSmokeProfile
  ): Promise<DatabaseSmokeReport>;
}

/** 8 个能力用例与公共功能模块的对应关系。 */
const DATABASE_CAPABILITY_CASES: Record<
  DatabaseCapabilityKey,
  DatabaseCapabilityCase
> = {
  filters: {
    module: 'filters',
    run: (service, profile) => service.checkFilters(profile)
  },
  list: {
    module: 'list',
    run: (service, profile) => service.checkList(profile)
  },
  advancedSearch: {
    module: 'advancedSearch',
    run: (service, profile) => service.checkAdvancedSearch(profile)
  },
  chart: {
    module: 'chart',
    run: (service, profile) => service.checkChart(profile)
  },
  pivot: {
    module: 'pivot',
    run: (service, profile) => service.checkPivot(profile)
  },
  listExport: {
    module: 'listExport',
    run: (service, profile) => service.checkListExport(profile)
  },
  sidePanels: {
    module: 'sidePanels',
    run: (service, profile) => service.checkSidePanels(profile)
  },
  detail: {
    module: 'detail',
    run: (service, profile) => service.checkDetail(profile)
  }
};

/** 中文能力目录名到稳定 key 的别名，便于薄入口直接写目录名。 */
const DATABASE_CAPABILITY_ALIASES: Record<string, DatabaseCapabilityKey> = {
  筛选项: 'filters',
  列表与浏览维: 'list',
  高级检索: 'advancedSearch',
  图表分析: 'chart',
  数据透视: 'pivot',
  列表导出: 'listExport',
  周边功能: 'sidePanels',
  详情页: 'detail'
};

/** 能力用例注册参数。 */
export interface DatabaseCapabilityCaseOptions {
  /** 业务线标签，例如 `@demo`，用于区分不同部署。 */
  bizTag?: string;
  /** 单模块干净断言，默认共享 `expectDatabaseSmokeClean`；业务线可传自己的包内断言。 */
  expectClean?: (report: DatabaseSmokeReport) => void;
}

/**
 * 解析能力参数：稳定 key 与中文目录名都可传入。
 */
function resolveCapabilityCase(
  capability: DatabaseCapabilityKey | string
): DatabaseCapabilityCase {
  const key = DATABASE_CAPABILITY_ALIASES[capability] ?? capability;
  const capabilityCase =
    DATABASE_CAPABILITY_CASES[key as DatabaseCapabilityKey];
  if (!capabilityCase) {
    throw new Error(`未知数据库能力：${capability}`);
  }
  return capabilityCase;
}

/**
 * 为一个数据库注册单个能力用例：薄入口只绑定库身份与能力，流程仍走共享引擎。
 *
 * 用例标题追加 `@db-<profile.id>` 与 `@family-<profile.family>` 标签，
 * 供 `npx playwright test --grep` 选择目标库与模块。
 * 默认带 `@database-smoke`，冒烟即标签；新增能力用例可另行决定是否挂该标签。
 */
export function defineDatabaseCapabilityCase(
  test: DatabaseCapabilityTest,
  profile: DatabaseSmokeProfile,
  capability: DatabaseCapabilityKey | string,
  options: DatabaseCapabilityCaseOptions = {}
): void {
  const { bizTag, expectClean = expectDatabaseSmokeClean } = options;
  const { module, run } = resolveCapabilityCase(capability);
  const moduleName = getDatabaseSmokeModuleName(module);
  const commonTags = [bizTag, '@database-smoke', '@smoke'].filter(
    (tag): tag is string => Boolean(tag)
  );

  const title = [
    moduleName,
    ...commonTags,
    `@database-module-${module}`,
    `@db-${profile.id}`,
    profile.family ? `@family-${profile.family}` : undefined
  ]
    .filter((tag): tag is string => Boolean(tag))
    .join(' ');

  test.describe(`${profile.name}数据库 UI 冒烟`, () => {
    test.describe.configure({ timeout: profile.timeoutMs ?? 300_000 });

    test(title, async ({ databaseSmokeService }, testInfo) => {
      const report = await run(databaseSmokeService, profile);

      await testInfo.attach(`database-smoke-${module}.json`, {
        body: JSON.stringify(report, null, 2),
        contentType: 'application/json'
      });

      expectClean(report);
    });
  });
}
