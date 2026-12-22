/** 登录凭据（仅使用合成演示账号）。 */
export interface LoginCredentials {
  username: string;
  password: string;
}

/** 登录成功后的用户信息。 */
export interface DemoUser {
  username: string;
  displayName: string;
  role: 'admin' | 'viewer';
}

/** 一次登录尝试的业务结果。 */
export interface LoginResult {
  ok: boolean;
  user: DemoUser | null;
  message: string | null;
  landingPath: string;
}
