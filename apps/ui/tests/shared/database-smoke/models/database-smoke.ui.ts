import type { DatabaseSmokeLocale } from './database-smoke.model.js';

/** 共享 公共功能模块 引擎定位页面时需要切换的业务文案。 */
export interface DatabaseSmokeUiText {
  searchButtonLabel: string;
  searchButtonPattern: RegExp;
  resetLabels: readonly string[];
  clearLabels: readonly string[];
  emptyOptionPrefixes: readonly string[];
  advancedAcknowledgement?: string;
  inputPrefixes: readonly string[];
  browseTabPattern: RegExp;
  rowActionPattern: RegExp;
  overlayExportPattern: RegExp;
  overlayDismissPattern: RegExp;
  confirmButtonPattern: RegExp;
  listExportButtonLabels: readonly string[];
  listExportButtonPattern: RegExp;
  exportAcknowledgement?: string;
  exportConfirmPattern: RegExp;
  /** 导出弹层标题候选，命中任一即可（英文环境与接口回填文案可能不一致）。 */
  exportDialogTitles: readonly string[];
  /** 导出弹层模式页签文案：list=列表数据、custom=自定义。 */
  exportExportModeLabels: {
    list: readonly string[];
    custom: readonly string[];
  };
  /** 导出弹层内「可选维度 / 可选字段」全选框文案。 */
  exportSelectionHeaderPattern: RegExp;
  chartExportLabel: string;
  chartExportConfirmPattern: RegExp;
  downloadRecordLabel: string;
  pivotConfirmLabel: string;
  pivotDetailLabel: string;
  pivotExportLabel: string;
  detailSafeActionPattern: RegExp;
}

const ZH_CN_TEXT: DatabaseSmokeUiText = {
  searchButtonLabel: '搜索',
  searchButtonPattern: /搜 索|搜索/,
  resetLabels: ['重置'],
  clearLabels: ['清空'],
  emptyOptionPrefixes: ['不限'],
  advancedAcknowledgement: '我已知晓，不再提示',
  inputPrefixes: ['输入'],
  browseTabPattern: /浏览/,
  rowActionPattern: /^(排名|更多|展开|收起)$/,
  overlayExportPattern: /导出/,
  overlayDismissPattern: /^(知道了|取消|关闭)$/,
  confirmButtonPattern: /^(确认|确定)$/,
  listExportButtonLabels: ['导出'],
  listExportButtonPattern: /^导出$/,
  exportAcknowledgement: '我已知晓，不再提示',
  exportConfirmPattern: /^确定$/,
  exportDialogTitles: ['导出数据'],
  exportExportModeLabels: {
    list: ['列表数据'],
    custom: ['自定义']
  },
  exportSelectionHeaderPattern: /^可选(?:维度|字段)/,
  chartExportLabel: '可视化导出',
  chartExportConfirmPattern: /确定|确认|导出|生成|下载/,
  downloadRecordLabel: '下载记录',
  pivotConfirmLabel: '确定',
  pivotDetailLabel: '透视详情',
  pivotExportLabel: '导出透视表',
  detailSafeActionPattern: /^(来源|关联信息|更多|展开|收起|表格|图表|分析|全部)$/
};

const EN_US_TEXT: DatabaseSmokeUiText = {
  searchButtonLabel: 'Search',
  searchButtonPattern: /^Search$/i,
  resetLabels: ['Reset'],
  clearLabels: ['Clear'],
  emptyOptionPrefixes: ['Any'],
  inputPrefixes: ['Enter'],
  browseTabPattern: /Browse by/i,
  rowActionPattern: /^(More|Expand|Collapse|Ranking|View Details)$/i,
  overlayExportPattern: /Export/i,
  overlayDismissPattern: /^(OK|Cancel|Close|Got it|Got it\. No more\.)$/i,
  confirmButtonPattern: /^(OK|Confirm|Apply)$/i,
  listExportButtonLabels: ['Exporting', 'Export'],
  listExportButtonPattern: /^(Exporting|Export)$/i,
  exportAcknowledgement: 'Got it. No more.',
  exportConfirmPattern: /^(Export|Confirm|OK|Yes)$/i,
  // 弹层标题由接口 / 前端配置回填，英文环境可能仍下发中文，故中英并列兜底。
  exportDialogTitles: ['Export data', '导出数据'],
  exportExportModeLabels: {
    list: ['List Data', 'List data', '列表数据'],
    custom: ['Customize', 'Custom', '自定义']
  },
  exportSelectionHeaderPattern: /^(?:可选(?:维度|字段)|Optional (?:Dimensions|Fields))/i,
  chartExportLabel: 'Export Visualization',
  chartExportConfirmPattern: /Export|Confirm|Generate|Download|OK/i,
  downloadRecordLabel: 'Downloads',
  pivotConfirmLabel: 'OK',
  pivotDetailLabel: 'View Details',
  pivotExportLabel: 'Export Pivot Table',
  detailSafeActionPattern: /^(Source|Related|More|Expand|Collapse|Chart|Table|Analysis|All)$/i
};

const DATABASE_SMOKE_UI_TEXT: Record<DatabaseSmokeLocale, DatabaseSmokeUiText> = {
  'zh-CN': ZH_CN_TEXT,
  'en-US': EN_US_TEXT
};

/** 读取指定语言的数据库页面定位文案。 */
export function getDatabaseSmokeUiText(
  locale: DatabaseSmokeLocale = 'zh-CN'
): DatabaseSmokeUiText {
  return DATABASE_SMOKE_UI_TEXT[locale];
}
