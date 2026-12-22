import type {
  DatabaseSmokeIssue,
  DatabaseSmokeIssueKind,
  DatabaseSmokeModule,
  DatabaseSmokeProfile,
  DatabaseSmokeReport,
  DatabaseSmokeSkip,
  DatabaseSmokeWarning
} from '../../../models/database-smoke.model.js';
import type { DatabasePage } from '../../../pages/database.page.js';
import type { ApiErrorMonitor } from '../api-error-monitor.js';

/** 单步操作结果。 */
export interface OperationOutcome {
  error?: string;
  warning?: string;
  kind?: DatabaseSmokeIssueKind;
}

/** 公共功能模块 runner 共用的执行上下文。 */
export interface DatabaseSmokeRunContext {
  module: DatabaseSmokeModule;
  profile: DatabaseSmokeProfile;
  report: DatabaseSmokeReport;
  monitor: ApiErrorMonitor;
  page: DatabasePage;
  runOperation: (
    module: DatabaseSmokeModule,
    operation: string,
    action: () => Promise<OperationOutcome>
  ) => Promise<void>;
  addIssue: (issue: DatabaseSmokeIssue) => void;
  addWarning: (warning: DatabaseSmokeWarning) => void;
  addSkip: (skip: DatabaseSmokeSkip) => void;
}

/** 单个模块的执行函数。 */
export type DatabaseSmokeModuleRunner = (
  context: DatabaseSmokeRunContext
) => Promise<void>;
