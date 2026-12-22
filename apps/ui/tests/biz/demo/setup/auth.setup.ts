import { mkdirSync } from 'node:fs';
import path from 'node:path';
import { test as setup } from '@playwright/test';
import {
  CORE_AUTH_COOKIE_NAMES,
  resolveSmokeAuthReuse
} from '../../../shared/auth/storage-state.js';
import { resolveTargetEnv } from '../../../shared/config/target-env.js';
import { DEMO_ENVIRONMENTS } from '../config/environments.js';
import { DEMO_ACCOUNTS } from '../data/accounts.js';
import { LoginPage } from '../pages/login.page.js';

const environment = DEMO_ENVIRONMENTS[resolveTargetEnv()];

setup('使用合成账号建立 Demo 登录态', async ({ page }) => {
  const decision = await resolveSmokeAuthReuse(
    environment.authState,
    CORE_AUTH_COOKIE_NAMES
  );
  if (decision.reuse) {
    return;
  }

  const loginPage = new LoginPage(page);
  await loginPage.goto();
  const result = await loginPage.login(DEMO_ACCOUNTS.admin);
  if (!result.ok) {
    throw new Error(`Demo 登录态建立失败：${result.message ?? '未知错误'}`);
  }

  mkdirSync(path.dirname(environment.authState), { recursive: true });
  await page.context().storageState({ path: environment.authState });
});
