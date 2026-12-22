import type { DatabaseSmokeModule } from '../../../models/database-smoke.model.js';
import { runFilters } from './filters.js';
import { runList } from './list.js';
import { runAdvancedSearch } from './advanced-search.js';
import { runChart } from './chart.js';
import { runPivot } from './pivot.js';
import { runListExport } from './list-export.js';
import { runSidePanels } from './side-panels.js';
import { runDetail } from './detail.js';
import type { DatabaseSmokeModuleRunner } from './types.js';

/** 共享套件不执行数据对比；保留占位以保持模块类型完整。 */
const runCompare: DatabaseSmokeModuleRunner = async () => undefined;

/** 数据库冒烟模块执行表。 */
export const DATABASE_SMOKE_MODULE_RUNNERS: Record<
  DatabaseSmokeModule,
  DatabaseSmokeModuleRunner
> = {
  filters: runFilters,
  list: runList,
  advancedSearch: runAdvancedSearch,
  chart: runChart,
  pivot: runPivot,
  listExport: runListExport,
  sidePanels: runSidePanels,
  detail: runDetail,
  compare: runCompare
};
