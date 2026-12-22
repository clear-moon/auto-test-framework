/** 数据库冒烟模块的稳定 key 与中文展示名。 */
export const DATABASE_SMOKE_MODULES = {
  filters: { name: '筛选项' },
  list: { name: '列表与浏览维' },
  advancedSearch: { name: '高级检索' },
  chart: { name: '图表分析' },
  pivot: { name: '数据透视' },
  listExport: { name: '列表导出' },
  sidePanels: { name: '周边功能' },
  detail: { name: '详情页' },
  compare: { name: '数据对比' }
} as const;

/** 数据库冒烟模块稳定 key。 */
export type DatabaseSmokeModule = keyof typeof DATABASE_SMOKE_MODULES;

/** 返回模块中文展示名。 */
export function getDatabaseSmokeModuleName(
  module: DatabaseSmokeModule
): string {
  return DATABASE_SMOKE_MODULES[module].name;
}
