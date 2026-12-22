import type {
  BrowserContext,
  Response,
  TestInfo
} from '@playwright/test';

/** 单条接口调用记录（成功与失败都记，不含请求 / 响应体）。 */
export interface CapturedApiCall {
  method: string;
  url: string;
  path: string;
  status: number;
  code: number | string | null;
  message: string | null;
  fail: boolean;
}

/** 失败接口明细：在调用记录基础上带上请求 / 响应体与用例定位信息。 */
export interface ApiFailureRecord extends CapturedApiCall {
  /** 业务线目录名，取自 `tests/biz/<biz>/`。 */
  biz: string | null;
  /** 库名，取自 `testcases/<库名>/` 或标题里的 `@db-<id>` 标签。 */
  library: string | null;
  /** 能力（模块）目录名，取自 `testcases/<库名>/<能力>/` 或 `@database-module-<key>` 标签；都没有时用 spec 文件名兜底。 */
  module: string | null;
  /** describe 层级标题，薄入口注册在共享 data 文件时用它补库名 / 能力上下文。 */
  describe: string;
  /** spec 文件绝对路径。 */
  spec: string;
  /** Playwright 用例标题。 */
  title: string;
  requestBody: unknown;
  responseBody: unknown;
}

/** 写入附件的单条失败明细（请求 / 响应体已截断并脱敏）。 */
export interface ApiFailurePayload extends Omit<
  ApiFailureRecord,
  'requestBody' | 'responseBody'
> {
  requestBody: string | null;
  responseBody: string | null;
}

/** 单条请求 / 响应体序列化后的写入上限。 */
const MAX_BODY_CHARS = 8_192;

/** 业务错误信息写入附件的上限。 */
const MAX_MESSAGE_CHARS = 240;

/** 静态资源、心跳与已知噪音接口，不纳入捕获。 */
const IGNORED_PATH = /resource|websocket|sockjs|tree$/;

/** 附件中需要脱敏的认证类字段。 */
const SENSITIVE_KEYS =
  /("(?:authorization|cookie|set-cookie)"\s*:\s*)"(?:[^"\\]|\\.)*"/gi;

/** 截断超长文本，保留头部并标注原始长度。 */
function truncate(text: string, max: number): string {
  return text.length <= max
    ? text
    : `${text.slice(0, max)}…（已截断，原始 ${text.length} 字符）`;
}

/** 抹掉序列化文本中的认证类字段值。 */
function redact(text: string): string {
  return text.replace(SENSITIVE_KEYS, '$1"[redacted]"');
}

/** 安全 stringify；遇到循环引用等异常时退化为文本描述。 */
function stringifyBody(value: unknown): string | null {
  if (value === undefined || value === null) {
    return null;
  }
  if (typeof value === 'string') {
    return value;
  }
  try {
    return JSON.stringify(value) ?? null;
  } catch {
    return String(value);
  }
}

/**
 * Context 级接口失败捕获。
 *
 * 挂在 browser context 上，因此新开标签页同样在监听范围内，不再需要按 page 重绑。
 * 只把失败（HTTP >= 400 或业务码不是 0/200）连同请求 / 响应体写入附件；
 * 成功调用仅保留轻量记录，供当前操作窗口汇总。
 */
export class ApiFailureCapture {
  private readonly pending = new Set<Promise<void>>();
  /** 当前操作窗口内的调用记录，供按操作汇总观测。 */
  private callsInWindow: CapturedApiCall[] = [];
  /** 本次用例累计的失败明细，只增不减，用例结束时挂成附件。 */
  private readonly failureRecords: ApiFailureRecord[] = [];
  private listening = false;

  private readonly onResponse = (response: Response): void => {
    const task = this.inspectResponse(response);
    this.pending.add(task);
    void task.finally(() => this.pending.delete(task));
  };

  constructor(
    private readonly context: BrowserContext,
    private readonly testInfo: TestInfo
  ) {}

  /** 开始监听 context 级响应；context 已监听时直接返回。 */
  attach(): void {
    if (this.listening) {
      return;
    }
    this.context.on('response', this.onResponse);
    this.listening = true;
  }

  /** 停止监听并等待已开始的响应解析结束。 */
  async detach(): Promise<void> {
    if (this.listening) {
      this.context.off('response', this.onResponse);
      this.listening = false;
    }
    await this.settle();
  }

  /** 清空当前操作窗口的调用记录；失败明细保留给附件。 */
  async reset(): Promise<void> {
    await this.settle();
    // 用 length=0 就地清空，避免在途解析任务写进被替换掉的旧数组。
    this.callsInWindow.length = 0;
  }

  /** 等待在途解析结束并返回当前操作窗口内的全部调用记录。 */
  async collect(): Promise<CapturedApiCall[]> {
    await this.settle();
    return [...this.callsInWindow];
  }

  /** 本次用例累计的失败明细。 */
  failures(): ApiFailureRecord[] {
    return [...this.failureRecords];
  }

  /** 构造 `api-failures.json` 内容：请求 / 响应体截断并脱敏。 */
  attachmentPayload(): ApiFailurePayload[] {
    return this.failureRecords.map((record) => ({
      ...record,
      requestBody: this.formatBody(record.requestBody),
      responseBody: this.formatBody(record.responseBody)
    }));
  }

  /** 解析单条响应并记录调用；失败时另存请求 / 响应体。 */
  private async inspectResponse(response: Response): Promise<void> {
    try {
      const url = new URL(response.url());
      const path = url.pathname;
      if (!/^https?:$/.test(url.protocol) || IGNORED_PATH.test(path)) {
        return;
      }

      const status = response.status();
      const isJson = (response.headers()['content-type'] ?? '').includes(
        'json'
      );
      // 非 JSON 且非错误响应不构成证据，直接跳过。
      if (!isJson && status < 400) {
        return;
      }

      let code: number | string | null = null;
      let message: string | null = null;
      let responseBody: unknown = null;

      if (isJson) {
        try {
          const body = (await response.json()) as {
            code?: number | string;
            Code?: number | string;
            message?: string;
            reason?: string;
            Message?: string;
          };
          code = body.code ?? body.Code ?? null;
          message = body.message ?? body.reason ?? body.Message ?? null;
          responseBody = body;
        } catch {
          // 响应体不是有效 JSON 时，仅按 HTTP 状态判断。
        }
      }

      const fail =
        status >= 400 ||
        (code !== null && ![0, 200].includes(Number(code)));
      const call: CapturedApiCall = {
        method: response.request().method(),
        url: url.toString(),
        path,
        status,
        code,
        message: message ? truncate(String(message), MAX_MESSAGE_CHARS) : null,
        fail
      };
      this.callsInWindow.push(call);

      if (fail) {
        this.failureRecords.push({
          ...call,
          ...this.locateTest(),
          requestBody: this.readRequestBody(response),
          responseBody
        });
      }
    } catch {
      // 无法解析 URL 或响应体时不阻断页面操作。
    }
  }

  /** 读取失败请求的 body；非 JSON 请求体退化为原文。 */
  private readRequestBody(response: Response): unknown {
    const request = response.request();
    try {
      return request.postDataJSON();
    } catch {
      return request.postData() ?? null;
    }
  }

  /** 从 spec 路径与用例标题推导业务线、库名与能力模块。 */
  private locateTest(): Pick<
    ApiFailureRecord,
    'biz' | 'library' | 'module' | 'describe' | 'spec' | 'title'
  > {
    const titlePath = this.testInfo.titlePath;
    const absolute = this.testInfo.file.replace(/\\/g, '/');
    // 薄入口把 test() 注册在共享 `data/*.ts` 里时，`testInfo.file` 指向 data 文件，
    // 真正的 spec 路径在 titlePath 首项，优先用它解析 testcases 结构。
    const reference = (titlePath[0] ?? '').replace(/\\/g, '/');
    const source = reference.includes('testcases/') ? reference : absolute;
    const segments = source.split('/');
    const absoluteSegments = absolute.split('/');
    const testcasesIndex = segments.lastIndexOf('testcases');
    const title = this.testInfo.title;
    const specFileName = segments.at(-1) ?? source;
    // 目录结构缺失时，退回用标题标签（@db-<id>、@database-module-<key>）补库名与能力。
    const tagLibrary = /@db-(\S+)/.exec(title)?.[1];
    const tagModule = /@database-module-(\S+)/.exec(title)?.[1];

    return {
      // 业务线始终取绝对路径里的 `tests/biz/<biz>/`，titlePath 首项是仓根相对路径，没有 biz 段。
      biz:
        absoluteSegments.lastIndexOf('biz') >= 0
          ? (absoluteSegments[absoluteSegments.lastIndexOf('biz') + 1] ?? null)
          : null,
      library:
        (testcasesIndex >= 0 ? segments[testcasesIndex + 1] : undefined) ??
        tagLibrary ??
        null,
      module:
        (testcasesIndex >= 0 ? segments[testcasesIndex + 2] : undefined) ??
        tagModule ??
        specFileName,
      describe: titlePath.slice(0, -1).join(' › '),
      spec: absolute,
      title
    };
  }

  /** 将 body 序列化为可写入附件的文本。 */
  private formatBody(value: unknown): string | null {
    const text = stringifyBody(value);
    return text === null ? null : truncate(redact(text), MAX_BODY_CHARS);
  }

  /** 等待当前所有响应解析任务结束，避免 JSON 读取竞态。 */
  private async settle(): Promise<void> {
    while (this.pending.size > 0) {
      await Promise.allSettled([...this.pending]);
    }
  }
}

/**
 * 挂载 context 级失败捕获，并在用例结束有失败时把明细挂成 `api-failures.json`。
 *
 * 供各业务线 base fixture 的 `{ auto: true }` fixture 调用，保证每条用例都有同一份失败附件。
 */
export async function withApiFailureCapture(
  context: BrowserContext,
  testInfo: TestInfo,
  body: (capture: ApiFailureCapture) => Promise<void>
): Promise<void> {
  const capture = new ApiFailureCapture(context, testInfo);
  capture.attach();
  try {
    await body(capture);
  } finally {
    await capture.detach();
    const failures = capture.failures();
    if (failures.length > 0) {
      await testInfo.attach('api-failures.json', {
        body: JSON.stringify(
          { count: failures.length, failures: capture.attachmentPayload() },
          null,
          2
        ),
        contentType: 'application/json'
      });
    }
  }
}
