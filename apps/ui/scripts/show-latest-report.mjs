import { existsSync } from 'node:fs';
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import path from 'node:path';
import { readLatestRunDir } from './playwright-run-dir.mjs';

const require = createRequire(import.meta.url);

const runDir = readLatestRunDir();
if (!runDir) {
  console.error('没有最近一次 Playwright 运行目录。请先执行用例。');
  process.exit(1);
}

const reportDir = path.join(runDir, 'report');
if (!existsSync(path.join(reportDir, 'index.html'))) {
  console.error(`最近一次 HTML 报告不存在：${reportDir}`);
  process.exit(1);
}

const playwrightCli = require.resolve('@playwright/test/cli');

/**
 * 后台拉起 HTML 报告服务后立即退出，避免技能收尾一直等 show-report。
 */
const child = spawn(process.execPath, [playwrightCli, 'show-report', reportDir], {
  detached: true,
  stdio: 'ignore',
  env: { ...process.env, PW_SKIP_NEW_RUN: '1' },
  windowsHide: false
});

if (!child.pid) {
  console.error(`后台启动 show-report 失败：${reportDir}`);
  process.exit(1);
}

child.unref();
console.log('已在后台打开 HTML 报告，本命令即将退出，不必等待报告服务结束。');
console.log(`目录：${reportDir}`);
console.log(`index：${path.join(reportDir, 'index.html')}`);
process.exit(0);
