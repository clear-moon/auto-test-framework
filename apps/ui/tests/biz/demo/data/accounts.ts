import type { LoginCredentials } from '../models/auth.model.js';

/** 合成演示账号（与 mock-app/server.mjs 保持一致）。 */
export interface DemoAccount extends LoginCredentials {
  readonly displayName: string;
  readonly role: 'admin' | 'viewer';
}

export const DEMO_ACCOUNTS = {
  admin: {
    username: 'demo_admin',
    password: 'demopassword',
    displayName: '演示管理员',
    role: 'admin'
  },
  viewer: {
    username: 'demo_viewer',
    password: 'demopassword',
    displayName: '演示访客',
    role: 'viewer'
  }
} as const satisfies Record<string, DemoAccount>;

export const INVALID_CREDENTIALS: LoginCredentials = {
  username: DEMO_ACCOUNTS.admin.username,
  password: 'wrongpassword'
};
