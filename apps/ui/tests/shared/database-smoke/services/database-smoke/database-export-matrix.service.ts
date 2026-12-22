import type {
  DatabaseExportMatrixConfig,
  DatabaseExportRound
} from '../../models/database-export-matrix.model.js';
import type {
  DatabaseSmokeModule,
  DatabaseSmokeProfile,
  DatabaseSmokeReport
} from '../../models/database-smoke.model.js';
import { createDatabaseExportMatrixRunner } from './runners/database-export-matrix.js';
import type { DatabaseExportMatrixRunner } from './runners/database-export-matrix.js';

/**
 * 通用列表导出矩阵。
 * 每轮最多轮询 task_item 60 秒，直到任务离开 pending。
 */
export const DATABASE_EXPORT_MATRIX: DatabaseExportMatrixConfig = {
  taskTimeoutMs: 60_000,
  rounds: [
    { id: 'list-first', mode: 'list', selection: 'first' },
    { id: 'list-all', mode: 'list', selection: 'all' },
    { id: 'custom-first', mode: 'custom', selection: 'first' },
    { id: 'custom-all', mode: 'custom', selection: 'all' }
  ] satisfies readonly DatabaseExportRound[]
};

/**
 * 导出矩阵服务所需的宿主能力：`DatabaseSmokeService` 提供按 runner 跑模块的入口。
 */
export interface DatabaseExportMatrixHost {
  runModuleWithRunner(
    module: DatabaseSmokeModule,
    profile: DatabaseSmokeProfile,
    runner: DatabaseExportMatrixRunner
  ): Promise<DatabaseSmokeReport>;
}

/**
 * 列表导出矩阵业务服务。
 *
 * 用例层只传 profile：矩阵配置由本服务内部固定，实际轮次按 profile.exportModes 过滤。
 */
export class DatabaseExportMatrixService {
  constructor(private readonly databaseSmokeService: DatabaseExportMatrixHost) {}

  /** 按库声明的导出模式执行矩阵并校验任务终态。 */
  async check(profile: DatabaseSmokeProfile): Promise<DatabaseSmokeReport> {
    return this.databaseSmokeService.runModuleWithRunner(
      'listExport',
      profile,
      createDatabaseExportMatrixRunner(DATABASE_EXPORT_MATRIX)
    );
  }
}
