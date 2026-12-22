import { test as base, expect } from '@playwright/test';
import { LoginPage } from '../pages/login.page.js';
import { RecordsPage } from '../pages/records.page.js';
import { AuthService } from '../services/auth.service.js';
import { RecordsService } from '../services/records.service.js';

type DemoFixtures = {
  authService: AuthService;
  recordsService: RecordsService;
};

export const test = base.extend<DemoFixtures>({
  /** 注入登录业务服务。 */
  authService: async ({ page }, use) => {
    await use(new AuthService(new LoginPage(page)));
  },
  /** 注入记录业务服务。 */
  recordsService: async ({ page }, use) => {
    await use(new RecordsService(new RecordsPage(page)));
  }
});

export { expect };
