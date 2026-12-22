import type {
  DatabaseApiObservation,
  DatabaseSmokeIssue,
  DatabaseSmokeModule,
  DatabaseSmokeProfile
} from '../../models/database-smoke.model.js';
import type {
  ApiFailureCapture,
  CapturedApiCall
} from '../../../network/api-failure-capture.js';

/**
 * 数据库冒烟的接口观测适配器。
 *
 * 监听统一交给共享的 context 级 `ApiFailureCapture`，本类只做两件事：
 * 按当前库的 `apiSeg` 过滤出业务接口，并为每个操作补上 module 与 operation。
 */
export class ApiErrorMonitor {
  constructor(
    private readonly capture: ApiFailureCapture,
    private readonly profile: DatabaseSmokeProfile
  ) {}

  /** 捕获已由共享 fixture 在 context 级挂载，这里只保证监听开启。 */
  attach(): void {
    this.capture.attach();
  }

  /** 等待在途响应解析结束；监听生命周期归 fixture，不在这里摘除。 */
  async detach(): Promise<void> {
    await this.capture.collect();
  }

  /** 清空当前操作开始前累积的接口记录。 */
  async reset(): Promise<void> {
    await this.capture.reset();
  }

  /** 收集当前操作产生的失败接口。 */
  async collectIssues(
    module: DatabaseSmokeModule,
    operation: string
  ): Promise<DatabaseSmokeIssue[]> {
    const calls = await this.collectProfileCalls();
    return calls
      .filter((item) => item.fail)
      .map((item) => ({
        module,
        operation,
        kind: item.status >= 400 ? 'http' : 'business',
        message: item.message ?? `接口异常：${item.path}`,
        path: this.normalizePath(item.path),
        status: item.status,
        code: item.code
      }));
  }

  /** 收集当前操作产生的全部接口调用观测。 */
  async collectObservations(
    module: DatabaseSmokeModule,
    operation: string
  ): Promise<DatabaseApiObservation[]> {
    const calls = await this.collectProfileCalls();
    return calls.map((item) => ({
      profileId: this.profile.id,
      apiSeg: this.profile.apiSeg,
      module,
      operation,
      method: item.method,
      path: this.normalizePath(item.path),
      status: item.status,
      code: item.code,
      message: item.message,
      success: !item.fail
    }));
  }

  /** 从共享捕获里筛出属于当前库的接口调用。 */
  private async collectProfileCalls(): Promise<CapturedApiCall[]> {
    const calls = await this.capture.collect();
    const recordSeg = `/demo/records/${this.profile.apiSeg}/`;
    return calls.filter(
      (call) =>
        // 用 includes：部分接口路径带 `/v1` 前缀，不能按开头匹配。
        call.path.includes(recordSeg) ||
        call.path.includes('/external/catalog/')
    );
  }

  /**
   * 将接口路径压缩为稳定、易读的路径。
   */
  private normalizePath(path: string): string {
    const prefix = `/v1/demo/records/${this.profile.apiSeg}/`;
    return path.startsWith(prefix)
      ? `API:${path.slice(prefix.length)}`
      : path;
  }
}
