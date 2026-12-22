import type { LoginCredentials, LoginResult } from '../models/auth.model.js';
import type { LoginPage } from '../pages/login.page.js';

export class AuthService {
  constructor(private readonly loginPage: LoginPage) {}

  /** 打开登录页并用给定凭据完成一次登录尝试。 */
  async login(credentials: LoginCredentials): Promise<LoginResult> {
    await this.loginPage.goto();
    return this.loginPage.login(credentials);
  }
}
