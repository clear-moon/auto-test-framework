import type { Page } from '@playwright/test';
import type { FilterCatalogField } from '../models/filter-catalog.model.js';
import type { DatabaseSmokeProfile } from '../../database-smoke/models/database-smoke.model.js';

/** 控件 adapter 填值时使用的上下文。不知道库名。 */
export interface FilterWidgetApplyContext {
  page: Page;
  field: FilterCatalogField;
  profile: DatabaseSmokeProfile;
  sample: string;
}

/** 单类控件的填值结果。 */
export interface FilterWidgetApplyResult {
  applied: boolean;
  error?: string;
}

/** 竖版控件填值函数。 */
export type FilterWidgetApply = (
  context: FilterWidgetApplyContext
) => Promise<FilterWidgetApplyResult>;

/** 剧本单步结果。与 runner 的 OperationOutcome 对齐，控件不依赖 services。 */
export interface FilterWidgetStepResult {
  error?: string;
  warning?: string;
  kind?: 'timeout' | 'ui' | 'http';
  /** 列表检索接口总数；辅助检索确定后用来和首行 count 对齐。 */
  total?: number | null;
}

/**
 * 控件剧本会话。reset / search / runStep 由 runner 注入，
 * 控件文件不 import pages。
 */
export interface FilterWidgetSession {
  page: Page;
  field: FilterCatalogField;
  profile: DatabaseSmokeProfile;
  sample: string;
  reset(): Promise<void>;
  search(): Promise<FilterWidgetStepResult>;
  runStep(
    name: string,
    action: () => Promise<FilterWidgetStepResult>
  ): Promise<void>;
}

/** 某类筛选项控件的完整剧本（选中、搜索、重置次数由控件自己决定）。 */
export type FilterWidgetProcedure = (
  session: FilterWidgetSession
) => Promise<void>;
