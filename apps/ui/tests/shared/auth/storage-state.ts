import fs from 'node:fs/promises';

/** storageState 中的 Cookie 最小结构。 */
interface StorageStateCookie {
  name?: string;
  expires?: number;
}

/** storageState 复用校验结果。 */
export interface StorageStateInspection {
  reusable: boolean;
  reason: string;
  missingCookies: string[];
  expiringCookies: string[];
}

/** 冒烟运行中记录的登录态结果。 */
export interface SmokeAuthResult {
  mode: 'reused' | 'refreshed';
  reason: string;
  checkedAt: string;
}

/** Demo 业务线的核心用户认证 Cookie。 */
export const CORE_AUTH_COOKIE_NAMES = [
  'demo_session'
] as const;

/** 登录态复用决策。 */
export interface SmokeAuthReuseDecision {
  reuse: boolean;
  result: SmokeAuthResult;
  inspection: StorageStateInspection | null;
}

/**
 * 校验 storageState 是否可安全复用：认证 Cookie 必须存在，
 * 且剩余有效期不得低于指定安全窗口。
 */
export async function inspectStorageState(
  authFile: string,
  requiredCookieNames: readonly string[],
  minRemainingMs = 10 * 60 * 1_000
): Promise<StorageStateInspection> {
  let parsed: { cookies?: StorageStateCookie[] };
  try {
    parsed = JSON.parse(await fs.readFile(authFile, 'utf8')) as {
      cookies?: StorageStateCookie[];
    };
  } catch (error) {
    return {
      reusable: false,
      reason: `登录态文件不可读取或解析：${
        error instanceof Error ? error.message : String(error)
      }`,
      missingCookies: [...requiredCookieNames],
      expiringCookies: []
    };
  }

  if (!Array.isArray(parsed.cookies)) {
    return {
      reusable: false,
      reason: '登录态文件缺少 cookies 数组',
      missingCookies: [...requiredCookieNames],
      expiringCookies: []
    };
  }

  const now = Date.now();
  const missingCookies: string[] = [];
  const expiringCookies: string[] = [];

  for (const name of requiredCookieNames) {
    const matches = parsed.cookies.filter((cookie) => cookie.name === name);
    if (matches.length === 0) {
      missingCookies.push(name);
      continue;
    }

    const hasUsableExpiry = matches.some((cookie) => {
      const expires = Number(cookie.expires);
      return (
        Number.isFinite(expires) &&
        expires * 1_000 > now + minRemainingMs
      );
    });
    if (!hasUsableExpiry) {
      expiringCookies.push(name);
    }
  }

  if (missingCookies.length > 0 || expiringCookies.length > 0) {
    const details = [
      missingCookies.length > 0
        ? `缺少 Cookie：${missingCookies.join(', ')}`
        : null,
      expiringCookies.length > 0
        ? `Cookie 已过期或剩余不足 10 分钟：${expiringCookies.join(', ')}`
        : null
    ]
      .filter(Boolean)
      .join('；');
    return {
      reusable: false,
      reason: details,
      missingCookies,
      expiringCookies
    };
  }

  return {
    reusable: true,
    reason: '认证 Cookie 完整且有效期余量充足',
    missingCookies: [],
    expiringCookies: []
  };
}

/**
 * 根据 `DB_SMOKE_REUSE_AUTH` 环境和 storageState 校验结果决定是否跳过登录。
 * 默认启用复用，仅当值为 `0` 时强制重新登录。
 */
export async function resolveSmokeAuthReuse(
  authFile: string,
  requiredCookieNames: readonly string[] = CORE_AUTH_COOKIE_NAMES
): Promise<SmokeAuthReuseDecision> {
  if (process.env.DB_SMOKE_REUSE_AUTH === '0') {
    return {
      reuse: false,
      result: {
        mode: 'refreshed',
        reason: '已显式禁用登录态复用',
        checkedAt: new Date().toISOString()
      },
      inspection: null
    };
  }

  const inspection = await inspectStorageState(authFile, requiredCookieNames);
  return {
    reuse: inspection.reusable,
    result: {
      mode: inspection.reusable ? 'reused' : 'refreshed',
      reason: inspection.reusable
        ? inspection.reason
        : `登录态不满足复用条件，已重新登录：${inspection.reason}`,
      checkedAt: new Date().toISOString()
    },
    inspection
  };
}

/** 将登录态复用结果写入本次运行目录。 */
export async function writeSmokeAuthResult(
  resultPath: string | undefined,
  result: SmokeAuthResult
): Promise<void> {
  if (!resultPath) {
    return;
  }
  await fs.writeFile(resultPath, `${JSON.stringify(result, null, 2)}\n`, 'utf8');
}
