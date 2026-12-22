import path from 'node:path';
import { fileURLToPath } from 'node:url';
import type { TargetEnv } from '../../../shared/config/target-env.js';

/** Demo 业务线单环境配置。 */
export interface DemoEnvironment {
  /** 被测站点入口。 */
  readonly baseURL: string;
  /** 登录态 storageState 的绝对路径。 */
  readonly authState: string;
}

/** apps/ui 目录绝对路径，供登录态路径解析。 */
const UI_ROOT = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  '../../../..'
);
const AUTH_STATE = path.join(UI_ROOT, 'playwright', '.auth', 'demo.json');

/** Demo 业务线环境表：local 走本地 mock 服务，test/prod 为占位示例。 */
export const DEMO_ENVIRONMENTS: Record<TargetEnv, DemoEnvironment> = {
  local: { baseURL: 'http://127.0.0.1:4173', authState: AUTH_STATE },
  test: { baseURL: 'https://demo-test.example.invalid', authState: AUTH_STATE },
  prod: { baseURL: 'https://demo.example.invalid', authState: AUTH_STATE }
};
