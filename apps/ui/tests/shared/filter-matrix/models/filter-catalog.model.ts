/** 竖版筛选项控件类型。未出现在注册表中的类型禁止猜测。 */
export type FilterCatalogWidgetType =
  | 'text'
  | 'textAndTree'
  | 'unitRange'
  | 'rateRange'
  | 'enum'
  | 'enumAndTree'
  | 'enumAndAssist'
  | 'tree'
  | 'treeTagAndAssist'
  | 'enumAndCustomNumber'
  | 'dateRange'
  | 'option'
  | 'treeTag'
  | 'numberRange'
  | 'custom'
  | 'percentRange'
  | 'enumAndCustomDate'
  | 'enumAndNumberRange'
  | 'enumAndCustom'
  | 'enumAndEnumCustomNumber'
  | 'globalSearch'
  | 'entityInfo'
  | 'entityLocation'
  | 'primaryEnum'
  | 'dualEnum'
  | 'categoryTag'
  | 'firstChoiceEnum'
  | 'customStructure';

/** 层级弹框打开后检查的侧栏。 */
export type FilterCatalogHierarchySide = 'left' | 'right';

/** 字段上的附加勾选项，逐项检索默认不点。 */
export interface FilterCatalogExtraCheckbox {
  label: string;
  key: string;
  defaultChecked?: boolean;
}

/** 单库筛选项字段。产品事实，不含 Playwright。 */
export interface FilterCatalogField {
  label: string;
  fieldId?: string;
  group?: string;
  type: string;
  render?: string;
  horizontalType?: string;
  horizontalRender?: string;
  hierarchy?: FilterCatalogHierarchySide;
  mode?: 'single' | 'multiple';
  precise?: boolean;
  batch?: boolean;
  suggest?: boolean;
  extraCheckboxes?: FilterCatalogExtraCheckbox[];
  skipReason?: string;
}

/** 库级能力。精确不进字段循环。批量只认字段上的 batch 标记，不从页面硬猜。 */
export interface FilterCatalogCapabilities {
  precise?: boolean;
  batch?: boolean;
}

/** 单库筛选项清单。 */
export interface FilterCatalog {
  schemaVersion: number;
  library: string;
  name: string;
  status?: string;
  source?: {
    kind?: string;
    repo?: string;
    path?: string;
  };
  capabilities?: FilterCatalogCapabilities;
  fields: FilterCatalogField[];
}
