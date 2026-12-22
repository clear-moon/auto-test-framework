import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

/**
 * 从任意文件位置向上查找仓库根（同时存在 apps 与 docs 目录）。
 */
export function resolveMonorepoRoot(fromDir = path.dirname(fileURLToPath(import.meta.url))): string {
  let current = fromDir;
  while (true) {
    if (
      existsSync(path.join(current, 'apps')) &&
      existsSync(path.join(current, 'docs'))
    ) {
      return current;
    }
    const parent = path.dirname(current);
    if (parent === current) {
      throw new Error(`未找到仓库根，起点：${fromDir}`);
    }
    current = parent;
  }
}
