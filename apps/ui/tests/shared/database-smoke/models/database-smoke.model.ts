import type { DatabaseExportMode } from './database-export-matrix.model.js';
import type { DatabaseSmokeModule } from './database-smoke.modules.js';

export type { DatabaseSmokeModule } from './database-smoke.modules.js';

/** 数据库冒烟页面使用的界面语言。 */
export type DatabaseSmokeLocale = 'zh-CN' | 'en-US';

/** 数据库能力声明模式。 */
export type DatabaseSmokeCapabilityMode =
  | 'required'
  | 'optional'
  | 'unsupported';

/** 列表内部视图。 */
export interface DatabaseSmokeListView {
  label: string;
  endpoint: string;
}

/** 数据库冒烟问题类型。 */
export type DatabaseSmokeIssueKind =
  | 'http'
  | 'business'
  | 'toast'
  | 'ui'
  | 'timeout';

/** 单项数据库冒烟能力声明。 */
export interface DatabaseSmokeCapability {
  mode: DatabaseSmokeCapabilityMode;
  reason?: string;
  tabs?: readonly string[];
  views?: readonly DatabaseSmokeListView[];
  requiredOperations?: readonly string[];
  optionalOperations?: readonly string[];
  unsupportedOperations?: readonly string[];
}

/** 数据库公共冒烟能力声明。 */
export interface DatabaseSmokeCapabilities {
  filters: DatabaseSmokeCapability;
  list: DatabaseSmokeCapability;
  browse: DatabaseSmokeCapability;
  advancedSearch: DatabaseSmokeCapability;
  chart: DatabaseSmokeCapability;
  pivot: DatabaseSmokeCapability;
  listExport: DatabaseSmokeCapability;
  sidePanels: DatabaseSmokeCapability;
  detail: DatabaseSmokeCapability;
  downloadRecord: DatabaseSmokeCapability;
}

/** 筛选项样本值匹配规则。 */
export interface DatabaseSmokeSampleRule {
  pattern: RegExp;
  value: string;
}

/** 数据库冒烟样本值配置。 */
export interface DatabaseSmokeSampleValues {
  sampleRules: readonly DatabaseSmokeSampleRule[];
  fallback: string;
  advancedSearch: string;
  range: {
    min: string;
    max: string;
  };
}

/** 图表分析深层下钻覆盖配置。 */
export interface DatabaseSmokeAnalysisCoverage {
  chartDetailTitles: readonly string[];
  maxChartDetails?: number;
}

/** 单个数据库的 UI 冒烟配置。 */
export interface DatabaseSmokeProfile {
  id: string;
  name: string;
  family?: string;
  locale?: DatabaseSmokeLocale;
  pageTitle: string;
  documentTitle?: string;
  path: string;
  apiSeg: string;
  listEndpoint: string;
  /** 库级前置校验：要求落地 URL 包含 `/table/<expectedTableId>`。需要校验的库才填。 */
  expectedTableId?: number;
  capabilities: DatabaseSmokeCapabilities;
  /**
   * 列表导出弹层模式。缺省视为 `['list', 'custom']`。
   * 仅列表数据、无自定义页签的库显式声明 `['list']`。
   */
  exportModes?: readonly DatabaseExportMode[];
  sampleValues: DatabaseSmokeSampleValues;
  optionalFilters?: readonly string[];
  /** 筛选项模块抽样：每种类型最多执行个数（默认 1）。 */
  maxFiltersPerKind?: number;
  maxSortableColumns?: number;
  maxBrowseSubTableColumns?: number;
  analysisCoverage?: DatabaseSmokeAnalysisCoverage;
  timeoutMs?: number;
}

/** 冒烟过程中记录的单次接口调用观测。 */
export interface DatabaseApiObservation {
  profileId: string;
  apiSeg: string;
  module: DatabaseSmokeModule;
  operation: string;
  method: string;
  path: string;
  status: number;
  code: number | string | null;
  message: string | null;
  success: boolean;
}

/** 会令正式冒烟用例失败的问题。 */
export interface DatabaseSmokeIssue {
  module: DatabaseSmokeModule;
  operation: string;
  kind: DatabaseSmokeIssueKind;
  message: string;
  path?: string;
  status?: number;
  code?: number | string | null;
}

/** 不令用例失败，但需要人工关注的可选覆盖项。 */
export interface DatabaseSmokeWarning {
  module: DatabaseSmokeModule;
  operation: string;
  message: string;
}

/** 明确不纳入当前冒烟范围的能力。 */
export interface DatabaseSmokeSkip {
  module: DatabaseSmokeModule;
  operation: string;
  reason: string;
}

/** 单相冒烟执行报告。 */
export interface DatabaseSmokeReport {
  module: DatabaseSmokeModule;
  profileId: string;
  operations: number;
  issues: DatabaseSmokeIssue[];
  warnings: DatabaseSmokeWarning[];
  skipped: DatabaseSmokeSkip[];
  observedApis: DatabaseApiObservation[];
}
