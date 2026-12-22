import { defineConfig, devices, type ReporterDescription } from '@playwright/test';
import { existsSync } from 'node:fs';
import { resolvePlaywrightRunLayout } from './scripts/playwright-run-dir.mjs';
import { DEMO_ENVIRONMENTS } from './tests/biz/demo/config/environments.js';
import { resolveTargetEnv } from './tests/shared/config/target-env.js';

const targetEnv = resolveTargetEnv();
const demo = DEMO_ENVIRONMENTS[targetEnv];
const runLayout = resolvePlaywrightRunLayout();
const reuseAuthRequested = process.env.DB_SMOKE_REUSE_AUTH !== '0';
const reusableAuthState = (authState: string): string | undefined =>
  reuseAuthRequested && existsSync(authState) ? authState : undefined;

const reporters: ReporterDescription[] = [
  [
    'html',
    {
      // 不自动弹报告：由 npm run report:e2e 后台打开
      open: 'never',
      outputFolder: runLayout.reportDir
    }
  ],
  ['list'],
  ['json', { outputFile: runLayout.resultsJson }]
];
if (process.env.CI) {
  reporters.splice(1, 0, ['github']);
}

/** 本地演示站（mock-app/server.mjs），local 环境测试前自动拉起；已运行时复用。 */
const webServer =
  targetEnv === 'local'
    ? {
        command: 'node mock-app/server.mjs',
        url: `${demo.baseURL}/health`,
        reuseExistingServer: !process.env.CI,
        timeout: 30_000
      }
    : undefined;

export default defineConfig({
  testDir: './tests/biz',
  testMatch: ['**/*.spec.ts', '**/*.setup.ts'],
  outputDir: runLayout.outputDir,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: 1,
  timeout: 60_000,
  expect: {
    timeout: 8_000
  },
  reporter: reporters,
  use: {
    ...devices['Desktop Chrome'],
    headless: process.env.HEADED !== '1',
    actionTimeout: 12_000,
    navigationTimeout: 30_000,
    trace: process.env.CI ? 'on-first-retry' : 'on',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai'
  },
  webServer,
  projects: [
    {
      name: 'demo-setup',
      testMatch: /demo[\\/]setup[\\/].*\.setup\.ts/,
      use: {
        ...devices['Desktop Chrome'],
        baseURL: demo.baseURL,
        storageState: reusableAuthState(demo.authState)
      }
    },
    {
      name: 'demo-chromium',
      testMatch: /demo[\\/]testcases[\\/].*\.spec\.ts/,
      testIgnore: /登录\.spec\.ts/,
      dependencies: ['demo-setup'],
      use: {
        ...devices['Desktop Chrome'],
        baseURL: demo.baseURL,
        storageState: demo.authState
      }
    },
    {
      name: 'demo-login',
      testMatch: /demo[\\/]testcases[\\/].*登录\.spec\.ts/,
      use: {
        ...devices['Desktop Chrome'],
        baseURL: demo.baseURL,
        storageState: undefined
      }
    }
  ]
});
