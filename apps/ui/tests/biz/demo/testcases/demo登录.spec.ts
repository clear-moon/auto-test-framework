import { test } from '../fixtures/demo.fixture.js';
import {
  expectLoginFailed,
  expectLoginSucceeded
} from '../assertions/demo.assertions.js';
import { DEMO_ACCOUNTS, INVALID_CREDENTIALS } from '../data/accounts.js';

test.describe('Demo 登录流程', () => {
  test('合成账号登录成功并进入记录页', async ({ authService }) => {
    const result = await authService.login(DEMO_ACCOUNTS.admin);
    expectLoginSucceeded(result, DEMO_ACCOUNTS.admin.displayName);
  });

  test('错误密码登录失败并提示错误', async ({ authService }) => {
    const result = await authService.login(INVALID_CREDENTIALS);
    expectLoginFailed(result, '账号或密码错误');
  });
});
