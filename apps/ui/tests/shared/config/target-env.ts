/** 支持的部署环境标识。 */
export type TargetEnv = 'local' | 'test' | 'prod';

const TARGET_ENVS: readonly TargetEnv[] = ['local', 'test', 'prod'];

/**
 * 解析当前测试目标环境，默认 local。
 * 全仓库唯一允许读取 process.env.TEST_ENV 的入口。
 */
export function resolveTargetEnv(): TargetEnv {
  const raw = process.env.TEST_ENV ?? 'local';
  if ((TARGET_ENVS as readonly string[]).includes(raw)) {
    return raw as TargetEnv;
  }

  throw new Error(
    `无效的 TEST_ENV="${raw}"，可选值：${TARGET_ENVS.join(', ')}`
  );
}
