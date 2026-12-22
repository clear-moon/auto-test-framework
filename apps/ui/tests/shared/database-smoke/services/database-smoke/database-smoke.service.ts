import { test, type Page } from '@playwright/test';
import type {
  DatabaseSmokeIssue,
  DatabaseSmokeModule,
  DatabaseSmokeProfile,
  DatabaseSmokeReport,
  DatabaseSmokeSkip,
  DatabaseSmokeWarning
} from '../../models/database-smoke.model.js';
import { DatabasePage } from '../../pages/database.page.js';
import type { ApiFailureCapture } from '../../../network/api-failure-capture.js';
import { ApiErrorMonitor } from './api-error-monitor.js';
import { DATABASE_SMOKE_MODULE_RUNNERS } from './runners/index.js';
import type {
  DatabaseSmokeModuleRunner,
  DatabaseSmokeRunContext,
  OperationOutcome
} from './runners/types.js';

/**
 * 数据库公共功能冒烟业务服务。
 */
export class DatabaseSmokeService {
  private readonly databasePage: DatabasePage;

  constructor(
    private readonly page: Page,
    private readonly capture: ApiFailureCapture
  ) {
    this.databasePage = new DatabasePage(page);
  }

  /**
   * 执行指定数据库的单个冒烟模块并返回结构化报告。
   *
   * 能力用例统一走下面的 check_* 具名入口；本方法保留给按模块 key 选跑的关键路径用例。
   */
  async runModule(
    module: DatabaseSmokeModule,
    profile: DatabaseSmokeProfile
  ): Promise<DatabaseSmokeReport> {
    return this.openAndRun(module, profile);
  }

  /** 筛选项能力。 */
  async checkFilters(
    profile: DatabaseSmokeProfile
  ): Promise<DatabaseSmokeReport> {
    return this.openAndRun('filters', profile);
  }

  /** 列表与浏览维能力。 */
  async checkList(
    profile: DatabaseSmokeProfile
  ): Promise<DatabaseSmokeReport> {
    return this.openAndRun('list', profile);
  }

  /** 高级检索能力。 */
  async checkAdvancedSearch(
    profile: DatabaseSmokeProfile
  ): Promise<DatabaseSmokeReport> {
    return this.openAndRun('advancedSearch', profile);
  }

  /** 图表分析能力。 */
  async checkChart(
    profile: DatabaseSmokeProfile
  ): Promise<DatabaseSmokeReport> {
    return this.openAndRun('chart', profile);
  }

  /** 数据透视能力。 */
  async checkPivot(
    profile: DatabaseSmokeProfile
  ): Promise<DatabaseSmokeReport> {
    return this.openAndRun('pivot', profile);
  }

  /** 列表导出能力。 */
  async checkListExport(
    profile: DatabaseSmokeProfile
  ): Promise<DatabaseSmokeReport> {
    return this.openAndRun('listExport', profile);
  }

  /** 周边功能能力。 */
  async checkSidePanels(
    profile: DatabaseSmokeProfile
  ): Promise<DatabaseSmokeReport> {
    return this.openAndRun('sidePanels', profile);
  }

  /** 详情页能力。 */
  async checkDetail(
    profile: DatabaseSmokeProfile
  ): Promise<DatabaseSmokeReport> {
    return this.openAndRun('detail', profile);
  }

  /** 使用专用 runner 执行指定能力模块。 */
  async runModuleWithRunner(
    module: DatabaseSmokeModule,
    profile: DatabaseSmokeProfile,
    runner: DatabaseSmokeModuleRunner
  ): Promise<DatabaseSmokeReport> {
    return this.openAndRun(module, profile, runner);
  }

  /**
   * 打开数据库页面并执行单个模块：负责接口观测、报告汇总与产物落地。
   */
  private async openAndRun(
    module: DatabaseSmokeModule,
    profile: DatabaseSmokeProfile,
    runner: DatabaseSmokeModuleRunner = DATABASE_SMOKE_MODULE_RUNNERS[module]
  ): Promise<DatabaseSmokeReport> {
    const report: DatabaseSmokeReport = {
      module,
      profileId: profile.id,
      operations: 0,
      issues: [],
      warnings: [],
      skipped: [],
      observedApis: []
    };

    const monitor = new ApiErrorMonitor(this.capture, profile);
    monitor.attach();

    // 详情页模块且 detail 声明 unsupported：导航只为记一条 skip 太浪费，直接跳过进库；
    // 详情 required / optional 的库（如 demo-library）仍正常 goto。
    const skipNavigation =
      module === 'detail' &&
      profile.capabilities.detail.mode === 'unsupported';

    try {
      if (!skipNavigation) {
        await test.step(`打开数据库页面：${profile.name}`, async () => {
          await this.databasePage.goto(profile);
          await this.databasePage.expectReady(profile);
        });
      }

      const initialIssues = await monitor.collectIssues(module, '页面初始化');
      initialIssues.forEach((issue) => this.addIssue(report, issue));
      const initialObservations = await monitor.collectObservations(
        module,
        '页面初始化'
      );
      this.addObservations(report, initialObservations);
      await monitor.reset();

      const context: DatabaseSmokeRunContext = {
        module,
        profile,
        report,
        monitor,
        page: this.databasePage,
        runOperation: (targetModule, operation, action) =>
          this.runOperation(targetModule, operation, action, monitor, report),
        addIssue: (issue) => this.addIssue(report, issue),
        addWarning: (warning) => this.addWarning(report, warning),
        addSkip: (skip) => this.addSkip(report, skip)
      };

      await runner(context);
    } finally {
      await monitor.detach();
    }

    return report;
  }

  /**
   * 执行单步操作，收集接口错误、toast 和页面问题后继续下一项。
   */
  private async runOperation(
    module: DatabaseSmokeModule,
    operation: string,
    action: () => Promise<OperationOutcome>,
    monitor: ApiErrorMonitor,
    report: DatabaseSmokeReport
  ): Promise<void> {
    const issues: DatabaseSmokeIssue[] = [];
    const warnings: DatabaseSmokeWarning[] = [];

    try {
      await test.step(operation, async () => {
        await monitor.reset();
        const outcome = await action();
        // 操作后只等加载遮罩消失（接口已返回的收尾），不再固定 sleep。
        await this.databasePage.waitForBusyGone();

        if (outcome.warning) {
          warnings.push({ module, operation, message: outcome.warning });
        }
        if (outcome.error) {
          issues.push({
            module,
            operation,
            kind: outcome.kind ?? 'ui',
            message: outcome.error
          });
        }

        const toasts = await this.databasePage.collectErrorToasts();
        toasts.forEach((message) => {
          issues.push({
            module,
            operation,
            kind: 'toast',
            message
          });
        });

        issues.push(...(await monitor.collectIssues(module, operation)));
        if (issues.length > 0) {
          throw new Error(
            issues
              .map((issue) => `${issue.kind}: ${issue.message}`)
              .join(' | ')
          );
        }
      });
    } catch (error) {
      if (issues.length === 0) {
        issues.push({
          module,
          operation,
          kind: 'ui',
          message: error instanceof Error ? error.message : String(error)
        });
      }
    }

    const observations = await monitor.collectObservations(module, operation);
    this.addObservations(report, observations);
    report.operations += 1;
    issues.forEach((issue) => this.addIssue(report, issue));
    warnings.forEach((warning) => this.addWarning(report, warning));
  }

  /** 添加当前操作产生的接口观测。 */
  private addObservations(
    report: DatabaseSmokeReport,
    observations: DatabaseSmokeReport['observedApis']
  ): void {
    if (observations.length === 0) {
      return;
    }
    report.observedApis.push(...observations);
  }

  /**
   * 添加去重后的问题记录。
   */
  private addIssue(
    report: DatabaseSmokeReport,
    issue: DatabaseSmokeIssue
  ): void {
    const exists = report.issues.some(
      (item) =>
        item.module === issue.module &&
        item.operation === issue.operation &&
        item.kind === issue.kind &&
        item.path === issue.path &&
        item.status === issue.status &&
        item.message === issue.message
    );
    if (!exists) {
      report.issues.push(issue);
    }
  }

  /**
   * 添加去重后的覆盖提示。
   */
  private addWarning(
    report: DatabaseSmokeReport,
    warning: DatabaseSmokeWarning
  ): void {
    const exists = report.warnings.some(
      (item) =>
        item.module === warning.module &&
        item.operation === warning.operation &&
        item.message === warning.message
    );
    if (!exists) {
      report.warnings.push(warning);
    }
  }

  /**
   * 添加去重后的显式跳过记录。
   */
  private addSkip(report: DatabaseSmokeReport, skip: DatabaseSmokeSkip): void {
    const exists = report.skipped.some(
      (item) =>
        item.module === skip.module &&
        item.operation === skip.operation &&
        item.reason === skip.reason
    );
    if (!exists) {
      report.skipped.push(skip);
    }
  }
}
