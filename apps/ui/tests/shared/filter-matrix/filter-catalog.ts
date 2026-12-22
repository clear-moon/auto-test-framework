import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import type {
  FilterCatalog,
  FilterCatalogField
} from './models/filter-catalog.model.js';

/** 筛选项 catalog 所属业务线。Demo 只有一条演示线。 */
export type FilterCatalogBiz = 'demo';

/** profile.id 到 catalog 目录名的别名表（示例为空；按需扩展）。 */
const CATALOG_FILE_ALIASES: Record<string, string> = {};

/** 本文件旁的 catalog 根目录，只服务 UI 筛选项矩阵。 */
const CATALOG_ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), 'catalog');

/** 单库目录里的 library.json 元数据；mirrorOf 指向字段一致的源库。 */
interface FilterCatalogLibraryMeta {
  library?: string;
  name?: string;
  status?: string;
  source?: FilterCatalog['source'];
  mirrorOf?: string;
}

/**
 * 把 profile.id 或 alias 解析成 catalog 目录名。
 */
export function resolveCatalogFileName(library: string): string {
  return CATALOG_FILE_ALIASES[library] ?? library;
}

/** 解析指定库的 catalog 目录。 */
function resolveFilterCatalogDir(library: string): string {
  return path.join(CATALOG_ROOT, resolveCatalogFileName(library));
}

/** 读单库 library.json；缺失时返回 null，由调用方记失败。 */
function readLibraryMeta(dir: string): FilterCatalogLibraryMeta | null {
  const metaPath = path.join(dir, 'library.json');
  if (!existsSync(metaPath)) {
    return null;
  }
  return JSON.parse(readFileSync(metaPath, 'utf8')) as FilterCatalogLibraryMeta;
}

/** 解析镜像库 filters.json 所在目录；无 mirrorOf 时即本库目录。 */
function resolveFilterLibraryDir(library: string): string {
  const dir = resolveFilterCatalogDir(library);
  const meta = readLibraryMeta(dir);
  return meta?.mirrorOf === undefined
    ? dir
    : path.join(path.dirname(dir), meta.mirrorOf);
}

/**
 * 从 tests/shared/filter-matrix/catalog/<library>/filters.json 读取筛选项清单。
 * 镜像库（library.json 写 mirrorOf）跟随源库；文件不存在时返回 null，
 * 由 runner 记失败，禁止回退 DOM 猜类型。
 */
export function loadFilterCatalog(
  _biz: FilterCatalogBiz,
  library: string
): FilterCatalog | null {
  const dir = resolveFilterCatalogDir(library);
  const meta = readLibraryMeta(dir);
  if (!meta) {
    return null;
  }
  const filtersPath = path.join(resolveFilterLibraryDir(library), 'filters.json');
  if (!existsSync(filtersPath)) {
    throw new Error(`筛选项 catalog 缺少 filters.json：${filtersPath}`);
  }
  const raw = JSON.parse(readFileSync(filtersPath, 'utf8')) as FilterCatalog;
  if (!Array.isArray(raw.fields) || raw.fields.length === 0) {
    throw new Error(`筛选项 catalog 缺少 fields：${filtersPath}`);
  }
  return {
    schemaVersion: raw.schemaVersion ?? 1,
    library: meta.library ?? raw.library ?? resolveCatalogFileName(library),
    name: meta.name ?? raw.name ?? resolveCatalogFileName(library),
    status: meta.status,
    source: meta.source,
    capabilities: raw.capabilities,
    fields: raw.fields
  };
}

/**
 * 读取指定库的筛选项字段清单。
 * 供 spec 在收集期做参数化；catalog 缺失时立即抛出明确错误。
 */
export function listFilterFields(
  biz: FilterCatalogBiz,
  library: string
): FilterCatalogField[] {
  const catalog = loadFilterCatalog(biz, library);
  if (!catalog) {
    throw new Error(
      `未找到筛选项 catalog：${resolveFilterCatalogPath(biz, library)}`
    );
  }
  return catalog.fields;
}

/** 解析指定库的 catalog 绝对路径（镜像库指向源库 filters.json）。 */
export function resolveFilterCatalogPath(
  _biz: FilterCatalogBiz,
  library: string
): string {
  return path.join(resolveFilterLibraryDir(library), 'filters.json');
}

/** 按 profile.locale 解析 catalog 业务线（Demo 统一返回 demo）。 */
export function resolveFilterCatalogBiz(
  _locale: string | undefined
): FilterCatalogBiz {
  return 'demo';
}
