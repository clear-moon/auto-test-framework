import {
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  rmSync,
  writeFileSync
} from 'node:fs';
import os from 'node:os';
import path from 'node:path';

/** Playwright 统一运行产物根目录（仓库级产物收口目录，相对 apps/ui 解析）。 */
export const PLAYWRIGHT_RUNS_ROOT = '../../.artifacts/ui/playwright-runs';

/** 磁盘上最多保留的历史跑次。 */
export const KEEP_RUNS = 3;

const LATEST_FILE = 'latest.txt';
const ACTIVE_FILE = '.active-run';

/**
 * 生成适合目录名且可按时间排序的运行时间戳。
 * @param {Date} [date]
 */
export function formatRunTimestamp(date = new Date()) {
  const pad = (value, length = 2) => String(value).padStart(length, '0');
  return [
    date.getFullYear(),
    pad(date.getMonth() + 1),
    pad(date.getDate()),
    '-',
    pad(date.getHours()),
    pad(date.getMinutes()),
    pad(date.getSeconds()),
    '-',
    pad(date.getMilliseconds(), 3)
  ].join('');
}

/**
 * 列出产物根下的跑次目录名（升序）。
 * @param {string} [root]
 */
export function listRunDirs(root = PLAYWRIGHT_RUNS_ROOT) {
  if (!existsSync(root)) {
    return [];
  }
  return readdirSync(root, { withFileTypes: true })
    .filter((entry) => entry.isDirectory() && !entry.name.startsWith('.'))
    .map((entry) => entry.name)
    .sort();
}

/**
 * 删除超出保留数量的最旧跑次。
 * @param {string} [root]
 * @param {number} [keep]
 */
export function pruneOldRuns(root = PLAYWRIGHT_RUNS_ROOT, keep = KEEP_RUNS) {
  const dirs = listRunDirs(root);
  const extra = dirs.length - keep;
  if (extra <= 0) {
    return [];
  }
  const removed = dirs.slice(0, extra);
  for (const name of removed) {
    rmSync(path.join(root, name), { recursive: true, force: true });
  }
  return removed;
}

/**
 * 读取最近一次跑次的绝对路径；没有则返回 null。
 * @param {string} [root]
 */
export function readLatestRunDir(root = PLAYWRIGHT_RUNS_ROOT) {
  const file = path.join(root, LATEST_FILE);
  if (!existsSync(file)) {
    return null;
  }
  const value = readFileSync(file, 'utf8').trim();
  return value ? path.resolve(value) : null;
}

/**
 * 组装单次跑次的三个标准产物路径。
 * @param {string} runDir
 */
export function buildRunLayout(runDir) {
  const resolved = path.resolve(runDir);
  return {
    runDir: resolved,
    reportDir: path.join(resolved, 'report'),
    outputDir: path.join(resolved, 'test-results'),
    resultsJson: path.join(resolved, 'results.json')
  };
}

/**
 * 判断当前进程只是查报告或列用例，不应新建跑次目录。
 */
function shouldSkipNewRun() {
  return (
    process.env.PW_SKIP_NEW_RUN === '1' ||
    process.argv.includes('--list') ||
    process.argv.includes('show-report')
  );
}

/**
 * 复用已有跑次目录，并写入环境变量供后续加载共用。
 * @param {string} runDir
 */
function reuseRunDir(runDir) {
  const resolved = path.resolve(runDir);
  mkdirSync(resolved, { recursive: true });
  process.env.PW_RUN_DIR = resolved;
  return buildRunLayout(resolved);
}

/**
 * 解析本次 Playwright 产物目录：所有入口共用。
 * 主进程新建时间戳目录并只留最近 3 次；worker 复用主进程写入的目录。
 */
export function resolvePlaywrightRunLayout() {
  const root = path.resolve(PLAYWRIGHT_RUNS_ROOT);

  if (shouldSkipNewRun()) {
    const latest = readLatestRunDir(root);
    if (latest && existsSync(latest)) {
      return buildRunLayout(latest);
    }
    return buildRunLayout(path.join(os.tmpdir(), 'pw-skip-run'));
  }

  mkdirSync(root, { recursive: true });

  if (process.env.PW_RUN_DIR) {
    return reuseRunDir(process.env.PW_RUN_DIR);
  }

  const isWorker = process.env.PLAYWRIGHT_WORKER_INDEX != null;
  const activeFile = path.join(root, ACTIVE_FILE);
  if (isWorker && existsSync(activeFile)) {
    const activeDir = readFileSync(activeFile, 'utf8').trim();
    if (activeDir && existsSync(activeDir)) {
      return reuseRunDir(activeDir);
    }
  }

  const runDir = path.join(root, formatRunTimestamp());
  mkdirSync(runDir, { recursive: true });
  process.env.PW_RUN_DIR = runDir;
  writeFileSync(activeFile, `${runDir}\n`, 'utf8');
  writeFileSync(path.join(root, LATEST_FILE), `${runDir}\n`, 'utf8');
  pruneOldRuns(root, KEEP_RUNS);
  return buildRunLayout(runDir);
}
