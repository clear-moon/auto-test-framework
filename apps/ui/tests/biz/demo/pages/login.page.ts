import { expect, type Locator, type Page } from '@playwright/test';
import type {
  DemoUser,
  LoginCredentials,
  LoginResult
} from '../models/auth.model.js';

export class LoginPage {
  readonly usernameInput: Locator;
  readonly passwordInput: Locator;
  readonly submitButton: Locator;
  readonly errorMessage: Locator;

  constructor(readonly page: Page) {
    this.usernameInput = page.getByLabel('账号');
    this.passwordInput = page.getByLabel('密码');
    this.submitButton = page.getByRole('button', { name: '登录' });
    this.errorMessage = page.getByTestId('login-error');
  }

  /** 打开登录页并校验表单已渲染。 */
  async goto(): Promise<void> {
    await this.page.goto('/login');
    await expect(this.submitButton).toBeVisible();
  }

  /** 填写账号与密码。 */
  async fillCredentials(credentials: LoginCredentials): Promise<void> {
    await this.usernameInput.fill(credentials.username);
    await this.passwordInput.fill(credentials.password);
  }

  /** 提交登录并等待跳转或错误提示，返回登录业务结果。 */
  async login(credentials: LoginCredentials): Promise<LoginResult> {
    await this.fillCredentials(credentials);
    const responsePromise = this.page.waitForResponse(
      (response) =>
        response.url().includes('/api/auth/login') &&
        response.request().method() === 'POST'
    );
    await this.submitButton.click();
    const response = await responsePromise;

    if (response.ok()) {
      await this.page.waitForURL(/\/records$/);
      const user = (await this.page.evaluate(async () => {
        const meResponse = await fetch('/api/auth/me');
        const payload = (await meResponse.json()) as { user?: DemoUser };
        return payload.user ?? null;
      })) as DemoUser | null;
      return {
        ok: true,
        user,
        message: null,
        landingPath: new URL(this.page.url()).pathname
      };
    }

    await expect(this.errorMessage).toBeVisible();
    return {
      ok: false,
      user: null,
      message: (await this.errorMessage.innerText()).trim(),
      landingPath: new URL(this.page.url()).pathname
    };
  }
}
