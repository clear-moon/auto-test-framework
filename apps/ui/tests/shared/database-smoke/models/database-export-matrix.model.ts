/** 数据库导出模式。 */
export type DatabaseExportMode = 'list' | 'custom';

/** 未声明 exportModes 时的默认覆盖：列表数据 + 自定义。 */
export const DEFAULT_EXPORT_MODES: readonly DatabaseExportMode[] = [
  'list',
  'custom'
];

/** 数据库导出选择范围。 */
export type DatabaseExportSelection = 'first' | 'all';

/** 数据库单次导出轮次。 */
export interface DatabaseExportRound {
  id: string;
  mode: DatabaseExportMode;
  selection: DatabaseExportSelection;
}

/**
 * 数据库导出矩阵配置。
 *
 * 目标库 URL 校验改由 `profile.expectedTableId` 决定：需要校验的库填了才校验，
 * 否则不校验。
 */
export interface DatabaseExportMatrixConfig {
  taskTimeoutMs: number;
  rounds: readonly DatabaseExportRound[];
}

/** 导出接口响应快照。 */
export interface DatabaseExportApiResponse {
  status: number;
  code: number | string | null;
  message: string;
}

/** task_item 任务状态快照。 */
export interface DatabaseExportTaskState {
  taskId: string;
  status: string;
  reason: string;
}

/** task_item 单次轮询响应。 */
export interface DatabaseExportTaskPoll {
  response: DatabaseExportApiResponse;
  task: DatabaseExportTaskState | null;
}

/** 单次导出结果。 */
export interface DatabaseExportRoundResult {
  roundId: string;
  mode: DatabaseExportMode;
  selection: DatabaseExportSelection;
  selectedCount: number;
  totalCount: number;
  selectedDimensions: string[];
  selectedColumns: string[];
  exportConf: DatabaseExportApiResponse | null;
  exportTask: DatabaseExportApiResponse | null;
  taskPolls: DatabaseExportTaskPoll[];
  latestTask: DatabaseExportTaskState | null;
  timedOut: boolean;
}
