/** Playwright 单次跑次产物布局。 */
export interface PlaywrightRunLayout {
  runDir: string;
  reportDir: string;
  outputDir: string;
  resultsJson: string;
}

export const PLAYWRIGHT_RUNS_ROOT: string;
export const KEEP_RUNS: number;

export function formatRunTimestamp(date?: Date): string;
export function listRunDirs(root?: string): string[];
export function pruneOldRuns(root?: string, keep?: number): string[];
export function readLatestRunDir(root?: string): string | null;
export function buildRunLayout(runDir: string): PlaywrightRunLayout;
export function resolvePlaywrightRunLayout(): PlaywrightRunLayout;
