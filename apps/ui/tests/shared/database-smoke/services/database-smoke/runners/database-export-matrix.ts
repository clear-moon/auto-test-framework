import type { Page } from '@playwright/test';
import type {
  DatabaseExportApiResponse,
  DatabaseExportMatrixConfig,
  DatabaseExportRoundResult
} from '../../../models/database-export-matrix.model.js';
import { DEFAULT_EXPORT_MODES } from '../../../models/database-export-matrix.model.js';
import type {
  DatabaseSmokeIssueKind,
  DatabaseSmokeModule,
  DatabaseSmokeProfile,
  DatabaseSmokeSkip
} from '../../../models/database-smoke.model.js';
import type { ExportDialogComponent } from '../../../components/database/export-dialog.component.js';

/** 单步操作结果；与 `OperationOutcome` 结构一致。 */
export interface DatabaseExportMatrixOutcome {
  error?: string;
  warning?: string;
  kind?: DatabaseSmokeIssueKind;
}

/**
 * 导出矩阵 runner 的最小运行上下文：
 * 只依赖「导出弹层组件」与「单步执行器」，demo 的 page 对象都满足。
 */
export interface DatabaseExportMatrixContext {
  module: DatabaseSmokeModule;
  profile: DatabaseSmokeProfile;
  page: { page: Page; exportDialog: ExportDialogComponent };
  runOperation: (
    module: DatabaseSmokeModule,
    operation: string,
    action: () => Promise<DatabaseExportMatrixOutcome>
  ) => Promise<void>;
  addSkip: (skip: DatabaseSmokeSkip) => void;
}

/** 导出矩阵 runner 形参类型。 */
export type DatabaseExportMatrixRunner = (
  context: DatabaseExportMatrixContext
) => Promise<void>;

/** 判断导出接口响应是否存在 HTTP 或业务错误。 */
function responseError(
  response: DatabaseExportApiResponse | null
): string | null {
  if (!response) {
    return '接口未返回响应';
  }
  if (response.status >= 400) {
    return `HTTP ${response.status}`;
  }
  if (response.code !== null && ![0, 200].includes(Number(response.code))) {
    return `业务码 ${response.code}${response.message ? `：${response.message}` : ''}`;
  }
  return null;
}

/** 生成单轮导出的失败原因。 */
function roundErrors(result: DatabaseExportRoundResult): string[] {
  const errors: string[] = [];
  const confError = responseError(result.exportConf);
  if (confError) {
    errors.push(`export_conf ${confError}`);
  }
  const taskError = responseError(result.exportTask);
  if (taskError) {
    errors.push(`export_task ${taskError}`);
  }
  result.taskPolls.forEach((poll, index) => {
    const pollError = responseError(poll.response);
    if (pollError) {
      errors.push(`task_item#${index + 1} ${pollError}`);
    }
  });
  if (result.timedOut) {
    errors.push('task_item 超过轮询等待上限仍为 pending');
  }
  if (!result.latestTask) {
    errors.push('task_item 未返回任务状态');
  } else if (result.latestTask.status === 'failed') {
    errors.push(`导出失败：${result.latestTask.reason || '未返回 reason'}`);
  } else if (result.latestTask.status !== 'completed') {
    errors.push(`导出未完成：${result.latestTask.status}`);
  }
  return errors;
}

/**
 * 解析当前库要跑的导出模式；未声明则覆盖列表数据与自定义。
 */
function resolveExportModes(
  profile: DatabaseSmokeProfile
): ReadonlySet<string> {
  return new Set(profile.exportModes ?? DEFAULT_EXPORT_MODES);
}

/**
 * 通用列表导出矩阵：
 * 按 profile.exportModes 执行列表首个、列表全选、自定义首个、自定义全选，
 * 校验 export_conf / export_task / task_item，并等待任务终态。
 * 未声明的模式记 skip；缺自定义时断言弹层无对应页签。
 *
 * 目标库 URL 校验按 `profile.expectedTableId` 决定：需要校验的库填了才校验，
 * 未填写时不做 `/table/{id}` 校验。
 */
export const createDatabaseExportMatrixRunner = (
  config: DatabaseExportMatrixConfig
): DatabaseExportMatrixRunner => async (context) => {
  const { module, profile } = context;
  const modes = resolveExportModes(profile);

  if (profile.expectedTableId !== undefined) {
    await context.runOperation(module, '校验目标库', async () => {
      const expected = `/table/${profile.expectedTableId}`;
      const actualUrl = context.page.page.url();
      return actualUrl.includes(expected)
        ? {}
        : {
            error: `目标库 URL 不匹配，期望包含 ${expected}，实际为 ${actualUrl}`,
            kind: 'ui'
          };
    });
  }

  for (const round of config.rounds) {
    if (!modes.has(round.mode)) {
      context.addSkip({
        module,
        operation: `导出-${round.id}`,
        reason: `Profile 声明当前库不支持 ${round.mode} 导出模式`
      });
      continue;
    }
    await context.runOperation(module, `导出-${round.id}`, async () => {
      const result = await context.page.exportDialog.runExportRound(
        round,
        config.taskTimeoutMs,
        profile
      );
      const errors = roundErrors(result);
      if (errors.length === 0) {
        return {};
      }
      return {
        error: errors.join('；'),
        kind: errors.some((error) => /HTTP|业务码/.test(error))
          ? 'http'
          : 'business'
      };
    });
  }

  if (!modes.has('custom')) {
    await context.runOperation(module, '断言无自定义导出页签', async () => {
      return context.page.exportDialog.assertCustomModeAbsent(profile);
    });
  }
};
