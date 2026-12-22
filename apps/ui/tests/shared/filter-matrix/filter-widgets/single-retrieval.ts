import type {
  FilterWidgetApply,
  FilterWidgetProcedure
} from './types.js';

/**
 * 把「只负责选中」的 apply 包成单次检索剧本：重置 → 设值 → 搜索。
 * 已登记的简单控件保持改机制前的行为。
 */
export function defineSingleRetrieval(
  applyFn: FilterWidgetApply
): FilterWidgetProcedure {
  return async (session) => {
    await session.reset();
    await session.runStep(`逐项检索-${session.field.label}`, async () => {
      const applied = await applyFn({
        page: session.page,
        field: session.field,
        profile: session.profile,
        sample: session.sample
      });
      if (!applied.applied) {
        return {
          error:
            applied.error ??
            `未能设置筛选项：${session.field.label}(${session.field.type})`,
          kind: 'ui'
        };
      }
      return session.search();
    });
  };
}
