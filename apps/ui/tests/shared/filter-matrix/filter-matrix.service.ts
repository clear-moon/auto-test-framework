import { test, type Page } from '@playwright/test';
import {
  attachDatabaseSmokeReport,
  expectDatabaseSmokeClean
} from '../database-smoke/assertions/database-smoke.assertions.js';
import type {
  DatabaseSmokeModule,
  DatabaseSmokeProfile,
  DatabaseSmokeReport
} from '../database-smoke/models/database-smoke.model.js';
import type {
  DatabaseSmokeModuleRunner
} from '../database-smoke/services/database-smoke/runners/types.js';
import type { FilterCatalogField } from './models/filter-catalog.model.js';
import {
  createRunAllFilterFields,
  createRunFilterField
} from './filter-matrix.runner.js';

/** 筛选项矩阵所需宿主能力；默认直达，点树仍可显式传入。 */
export interface FilterMatrixHost {
  runModuleWithRunner(
    module: DatabaseSmokeModule,
    profile: DatabaseSmokeProfile,
    runner: DatabaseSmokeModuleRunner,
    options?: { entry?: 'tree' | 'direct' }
  ): Promise<DatabaseSmokeReport>;
}

/**
 * 通用筛选项逐项检索业务服务。
 */
export class DatabaseFilterMatrixService {
  constructor(private readonly databaseHostService: FilterMatrixHost) {}

  /**
   * 直达列表页后只跑一个筛选项，挂字段 JSON 报告并校验 issues 为空。
   * 同名 label 的定位仍按整份 catalog 计算 nth。
   */
  async checkField(
    profile: DatabaseSmokeProfile,
    field: FilterCatalogField,
    options?: { entry?: 'tree' | 'direct' }
  ): Promise<void> {
    const runFilterField = createRunFilterField(field);
    const report = await this.databaseHostService.runModuleWithRunner(
      'filters',
      profile,
      async (context) => {
        await this.dismissOperationGuideIfPresent(context.page.page);
        await runFilterField(context);
      },
      options
    );
    const fieldIdTag = field.fieldId ?? field.label.replace(/\s+/g, '-');
    await attachDatabaseSmokeReport(
      test.info(),
      `${profile.id}-filter-${fieldIdTag}.json`,
      report
    );
    expectDatabaseSmokeClean(report);
  }

  /**
   * 直达列表页一次后，按 catalog 顺序串跑全部筛选项。
   * 每个字段仍走原控件剧本（重置 → 填值 → 检索），不累积条件。
   */
  async checkAllFields(
    profile: DatabaseSmokeProfile,
    options?: { entry?: 'tree' | 'direct' }
  ): Promise<void> {
    const runAllFilterFields = createRunAllFilterFields();
    const report = await this.databaseHostService.runModuleWithRunner(
      'filters',
      profile,
      async (context) => {
        await this.dismissOperationGuideIfPresent(context.page.page);
        await runAllFilterFields(context);
      },
      options
    );
    await attachDatabaseSmokeReport(
      test.info(),
      `${profile.id}-filter-all.json`,
      report
    );
    expectDatabaseSmokeClean(report);
  }

  /**
   * 进库后若实际出现首次操作引导，则点击“跳过”后继续。
   * 未出现引导时立即返回，不等待、不影响其它页面。
   */
  private async dismissOperationGuideIfPresent(page: Page): Promise<void> {
    const guide = page.locator('.operation-guide');
    if (!(await guide.isVisible().catch(() => false))) {
      return;
    }

    const skipButton = guide.getByRole('button', {
      name: /跳过|Skip/i
    });
    if (!(await skipButton.isVisible().catch(() => false))) {
      return;
    }

    await skipButton.click();
    await guide
      .waitFor({ state: 'hidden', timeout: 5_000 })
      .catch(() => undefined);
  }
}
