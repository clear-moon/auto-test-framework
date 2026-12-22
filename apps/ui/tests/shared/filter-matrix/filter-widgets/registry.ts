import type { FilterCatalogWidgetType } from '../models/filter-catalog.model.js';
import { applyDateRange } from './date-range.js';
import { applyEnum } from './enum.js';
import { applyEnumAndCustomNumber } from './enum-and-custom-number.js';
import { runEnumAndTree } from './enum-and-tree.js';
import { runEnumAndAssist } from './enum-and-assist.js';
import { runEnumAndEnumCustomNumber } from './enum-and-enum-custom-number.js';
import { runTreeTagAndAssist } from './tree-tag-and-assist.js';
import { applyFirstChoice } from './first-choice.js';
import { applyNumberRange } from './number-range.js';
import { applyOption } from './option.js';
import { applyPercentRange } from './percent-range.js';
import { applyRateRange } from './rate-range.js';
import { applyText } from './text.js';
import { runTextAndTree } from './text-and-tree.js';
import { applyTree, runTree } from './tree.js';
import { applyTreeTag } from './tree-tag.js';
import { applyUnitRange } from './unit-range.js';
import { defineSingleRetrieval } from './single-retrieval.js';
import { defineSkipProcedure } from './skip.js';
import type { FilterWidgetProcedure } from './types.js';

/** 已登记的竖版控件剧本。未登记类型禁止猜测。 */
export const FILTER_WIDGET_PROCEDURES: Record<
  FilterCatalogWidgetType,
  FilterWidgetProcedure
> = {
  text: defineSingleRetrieval(applyText),
  textAndTree: runTextAndTree,
  unitRange: defineSingleRetrieval(applyUnitRange),
  rateRange: defineSingleRetrieval(applyRateRange),
  enum: defineSingleRetrieval(applyEnum),
  enumAndTree: runEnumAndTree,
  enumAndAssist: runEnumAndAssist,
  tree: runTree,
  enumAndCustomNumber: defineSingleRetrieval(applyEnumAndCustomNumber),
  dateRange: defineSingleRetrieval(applyDateRange),
  option: defineSingleRetrieval(applyOption),
  treeTag: defineSingleRetrieval(applyTreeTag),
  treeTagAndAssist: runTreeTagAndAssist,
  numberRange: defineSingleRetrieval(applyNumberRange),
  custom: defineSkipProcedure('custom 暂不覆盖'),
  percentRange: defineSingleRetrieval(applyPercentRange),
  enumAndCustomDate: defineSingleRetrieval(applyEnum),
  enumAndNumberRange: defineSingleRetrieval(applyEnum),
  enumAndCustom: defineSingleRetrieval(applyEnum),
  enumAndEnumCustomNumber: runEnumAndEnumCustomNumber,
  globalSearch: defineSingleRetrieval(applyText),
  entityInfo: defineSingleRetrieval(applyText),
  entityLocation: defineSingleRetrieval(applyTree),
  primaryEnum: defineSingleRetrieval(applyEnum),
  dualEnum: defineSingleRetrieval(applyEnum),
  categoryTag: defineSingleRetrieval(applyTreeTag),
  firstChoiceEnum: defineSingleRetrieval(applyFirstChoice),
  customStructure: defineSkipProcedure('customStructure 暂不覆盖')
};

/**
 * 按 catalog 字段类型取剧本；未登记返回 undefined。
 */
export function resolveFilterWidgetProcedure(
  type: string
): FilterWidgetProcedure | undefined {
  return FILTER_WIDGET_PROCEDURES[type as FilterCatalogWidgetType];
}
