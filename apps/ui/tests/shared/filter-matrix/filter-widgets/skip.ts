import type { FilterWidgetProcedure } from './types.js';

/**
 * 登记为 skip 的控件类型：只记 warning，不搜索、不算失败。
 */
export function defineSkipProcedure(reason: string): FilterWidgetProcedure {
  return async (session) => {
    await session.runStep(`逐项检索-${session.field.label}`, async () => ({
      warning: reason
    }));
  };
}
