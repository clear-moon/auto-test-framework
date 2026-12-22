import type { Locator, Page } from '@playwright/test';
import type { FilterCatalogField } from '../models/filter-catalog.model.js';

/** 当前库 catalog 字段，供同名 label 按 fieldId 取 nth。 */
let activeCatalogFields: readonly FilterCatalogField[] = [];

const ROW_SELECTOR =
  '.filter-container .search-grid-item, .search-grid-item, .filter-item';

/**
 * 记下本轮逐项检索的 catalog 字段，供同名筛选项定位。
 */
export function setActiveFilterCatalog(
  fields: readonly FilterCatalogField[]
): void {
  activeCatalogFields = fields;
}

/**
 * 同名 label 在 catalog 中的序号。有 group 时先按分组收窄。
 */
function resolveSameLabelIndex(field: FilterCatalogField): number {
  const matches = activeCatalogFields.filter((item) => {
    if (item.label !== field.label) {
      return false;
    }
    if (field.group && item.group && item.group !== field.group) {
      return false;
    }
    return true;
  });
  if (matches.length === 0) {
    return 0;
  }
  const key = field.fieldId ?? field.label;
  const index = matches.findIndex(
    (item) => (item.fieldId ?? item.label) === key
  );
  return index >= 0 ? index : 0;
}

/**
 * 按字段中文名定位竖版筛选项行。同名时按 catalog fieldId 顺序取 nth。
 */
export function locateFieldRow(page: Page, field: FilterCatalogField): Locator {
  const hasLabel = {
    has: page.locator(`.label-text[title="${field.label}"]`)
  };
  const index = resolveSameLabelIndex(field);
  const all = page.locator(ROW_SELECTOR).filter(hasLabel);
  if (!field.group) {
    return all.nth(index);
  }
  const grouped = page
    .locator('.filter-group')
    .filter({
      has: page.locator('.group-title').filter({ hasText: field.group })
    })
    .locator('.search-grid-item, .filter-item')
    .filter(hasLabel);
  return grouped.or(all).nth(index);
}

/**
 * 判断行是否已渲染且可见。
 */
export async function fieldRowExists(row: Locator): Promise<boolean> {
  return (await row.count()) > 0 && (await row.isVisible().catch(() => false));
}
