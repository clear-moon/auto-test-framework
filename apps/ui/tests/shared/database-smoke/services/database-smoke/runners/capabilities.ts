import type {
  DatabaseSmokeCapability,
  DatabaseSmokeCapabilityMode
} from '../../../models/database-smoke.model.js';
import type {
  DatabaseSmokeRunContext,
  OperationOutcome
} from './types.js';

/**
 * 对 unsupported 能力记录显式跳过，其他能力继续执行。
 */
export function isCapabilityEnabled(
  context: DatabaseSmokeRunContext,
  capability: DatabaseSmokeCapability,
  operation: string
): boolean {
  if (capability.mode !== 'unsupported') {
    return true;
  }

  context.addSkip({
    module: context.module,
    operation,
    reason:
      capability.reason ?? 'Profile 明确声明当前数据库不支持该能力'
  });
  return false;
}

/**
 * 根据能力模式处理必需入口缺失。
 */
export function recordMissingCapability(
  context: DatabaseSmokeRunContext,
  capability: DatabaseSmokeCapability,
  operation: string,
  message: string
): false {
  if (capability.mode === 'unsupported') {
    context.addSkip({
      module: context.module,
      operation,
      reason: message
    });
    return false;
  }

  if (capability.mode === 'optional') {
    context.addWarning({
      module: context.module,
      operation,
      message
    });
    return false;
  }

  context.addIssue({
    module: context.module,
    operation,
    kind: 'ui',
    message
  });
  return false;
}

/**
 * 将操作控件缺失转换为 Profile 对应的问题等级。
 */
export function missingOperationOutcome(
  mode: DatabaseSmokeCapabilityMode,
  message: string
): OperationOutcome {
  return mode === 'optional' ? { warning: message } : { error: message };
}
