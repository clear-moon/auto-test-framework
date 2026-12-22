import type { Locator, Page, Request } from '@playwright/test';

/** 可选 / 纯前端类操作的等接口短超时：未命中不失败、不吃满 45s。 */
export const API_OPTIONAL_TIMEOUT_MS = 3_000;
/** 进库、切页签 / 图表 / 透视等导航类操作的等接口短超时。 */
export const API_NAV_TIMEOUT_MS = 8_000;

/** 弹层 / 遮罩容器选择器（双 UI 形态 + 宿主下载记录面板）。 */
const OVERLAY_SELECTOR =
  '.ant-modal-wrap, .el-overlay, .ant-drawer, .export-history-container';

/** `waitForNextApi` 的匹配参数。 */
export interface WaitForNextApiOptions {
  /** 业务接口 URL 段（如 `sales_national`）。 */
  apiSeg: string;
  /** URL path 片段，命中任一即算；为空表示任意 `apiSeg` 请求。 */
  hints?: string[];
  /** 超时毫秒，默认与列表金样一致 45s。 */
  timeoutMs?: number;
  /** 是否继续等待响应体下载完成；默认响应头落地即返回。 */
  waitForResponseFinished?: boolean;
}

/** 在页面侧判断某组选择器里是否有可见元素。 */
function anyVisible(page: Page, selector: string, minOffsetHeight = 0): Promise<boolean> {
  return page.evaluate(
    ({ target, minHeight }) =>
      Array.from(document.querySelectorAll(target)).some(
        (element) =>
          element instanceof HTMLElement &&
          element.offsetHeight > minHeight &&
          getComputedStyle(element).display !== 'none' &&
          getComputedStyle(element).visibility !== 'hidden'
      ),
    { target: selector, minHeight: minOffsetHeight }
  );
}

/**
 * 注册「下一次业务接口请求」监听：调用方先拿本函数返回的 Promise，
 * 再执行 click，最后 `await` 它取命中请求。
 * 超时 / 未命中返回 null（不抛异常），由调用方转 warning / error。
 */
export function waitForNextApi(
  page: Page,
  options: WaitForNextApiOptions
): Promise<Request | null> {
  const {
    apiSeg,
    hints = [],
    timeoutMs = 45_000,
    waitForResponseFinished = false
  } = options;
  return page
    .waitForRequest(
      (request) => {
        const url = request.url();
        if (!url.includes(apiSeg)) {
          return false;
        }
        return hints.length === 0 || hints.some((hint) => url.includes(hint));
      },
      { timeout: timeoutMs }
    )
    .then(async (request) => {
      // 响应头落地即视为接口已返回，渲染收尾交给 waitForBusyGone。
      const response = await request.response().catch(() => null);
      if (waitForResponseFinished) {
        await response?.finished().catch(() => undefined);
      }
      return request;
    })
    .catch(() => null);
}

/** 等待页面加载遮罩（antd spin / Element loading）消失；当前无遮罩立即返回，超时不抛错。 */
export async function waitForBusyGone(page: Page, timeoutMs = 8_000): Promise<void> {
  const busySelector = '.ant-spin-spinning, .el-loading-mask';
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const busy = await anyVisible(page, busySelector).catch(() => false);
    if (!busy) {
      return;
    }
    await page.waitForTimeout(150);
  }
}

/** 等待任一弹层（modal / drawer / 下载记录面板）出现；已出现立即返回 true，超时返回 false。 */
export async function waitForOverlayVisible(
  page: Page,
  timeoutMs = 5_000
): Promise<boolean> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const visible = await anyVisible(page, OVERLAY_SELECTOR, 80).catch(
      () => false
    );
    if (visible) {
      return true;
    }
    await page.waitForTimeout(150);
  }
  return false;
}

/** 等待全部弹层隐藏；没有弹层立即返回，超时不抛错。 */
export async function waitForOverlayHidden(
  page: Page,
  timeoutMs = 2_000
): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const visible = await anyVisible(page, OVERLAY_SELECTOR, 80).catch(
      () => false
    );
    if (!visible) {
      return;
    }
    await page.waitForTimeout(150);
  }
}

/**
 * 数据库页面通用 DOM 交互，集中承载双 UI 形态的点击、页签和弹层能力。
 */
export class DatabaseInteractions {
  constructor(readonly page: Page) {}

  /** 等待页面加载遮罩消失（等接口 / 渲染稳定，不再当固定 sleep 使用）。 */
  async waitForUiSettle(timeout = 8_000): Promise<void> {
    await waitForBusyGone(this.page, timeout);
  }

  /** 等待任一弹层出现，替代操作后的固定 sleep。 */
  async waitForOverlayVisible(timeoutMs = 5_000): Promise<boolean> {
    return waitForOverlayVisible(this.page, timeoutMs);
  }

  /** 读取当前页面可见的 error toast。 */
  async collectErrorToasts(): Promise<string[]> {
    const messages = await this.page
      .locator('.el-message--error, .ant-message-error')
      .allTextContents()
      .catch(() => []);

    return messages
      .map((message) => message.replace(/\s+/g, ' ').trim())
      .filter(Boolean);
  }

  /** 关闭当前所有可见弹出层。 */
  async closeOverlays(
    dismissPattern: RegExp = /^(知道了|取消|关闭)$/
  ): Promise<void> {
    await this.page.evaluate((patternSource) => {
      const dismissMatcher = new RegExp(patternSource, 'i');
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const overlays = Array.from(
        document.querySelectorAll('.ant-modal-wrap, .el-overlay, .ant-drawer')
      ).filter(
        (overlay) =>
          overlay instanceof HTMLElement &&
          overlay.offsetHeight > 80 &&
          getComputedStyle(overlay).display !== 'none'
      );

      overlays.forEach((overlay) => {
        const button = Array.from(overlay.querySelectorAll('button')).find(
          (item) => dismissMatcher.test(normalize(item.textContent))
        );
        if (button instanceof HTMLElement) {
          ['mousedown', 'mouseup', 'click'].forEach((type) => {
            button.dispatchEvent(
              new MouseEvent(type, {
                bubbles: true,
                cancelable: true,
                view: window
              })
            );
          });
          return;
        }

        const close = overlay.querySelector(
          '.ant-modal-close, .el-dialog__headerbtn, .ant-drawer-close, .export-history .close'
        );
        if (close instanceof HTMLElement) {
          close.click();
        }
      });
    }, dismissPattern.source);
    // 等弹层真正隐藏替代 700ms 固定等待；没有弹层立即返回。
    await waitForOverlayHidden(this.page);
  }

  /** 判断页面是否存在指定文本页签。 */
  async hasTab(label: string): Promise<boolean> {
    return this.page.evaluate((target) => {
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      return Array.from(document.querySelectorAll('.tab-item')).some(
        (tab) =>
          tab instanceof HTMLElement &&
          tab.offsetHeight > 0 &&
          normalize(tab.textContent).includes(target)
      );
    }, label);
  }

  /** 点击指定文本页签。 */
  async clickTab(label: string): Promise<boolean> {
    return this.page.evaluate((target) => {
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const tab = Array.from(document.querySelectorAll('.tab-item')).find(
        (item) =>
          item instanceof HTMLElement &&
          item.offsetHeight > 0 &&
          (normalize(item.textContent) === target ||
            normalize(item.textContent).includes(target))
      );
      if (!(tab instanceof HTMLElement)) {
        return false;
      }

      ['mousedown', 'mouseup', 'click'].forEach((type) => {
        tab.dispatchEvent(
          new MouseEvent(type, {
            bubbles: true,
            cancelable: true,
            view: window
          })
        );
      });
      return true;
    }, label);
  }

  /** 判断指定精确文本的可见控件是否存在。 */
  async hasText(
    label: string,
    options: { maxWidth?: number; last?: boolean } = {}
  ): Promise<boolean> {
    const { maxWidth = 260, last = false } = options;
    return this.page.evaluate(
      ({ target, width, useLast }) => {
        const normalize = (text: string | null): string =>
          (text ?? '').replace(/\s+/g, ' ').trim();
        const hits = Array.from(
          document.querySelectorAll(
            'button,.ant-btn,.el-button,span,div,a'
          )
        ).filter((element) => {
          if (!(element instanceof HTMLElement)) {
            return false;
          }
          return (
            normalize(element.innerText || element.textContent) === target &&
            element.offsetHeight > 0 &&
            element.offsetWidth > 0 &&
            element.offsetWidth <= width
          );
        });
        const innermost = hits.filter(
          (element) =>
            !hits.some(
              (candidate) =>
                candidate !== element && element.contains(candidate)
            )
        );
        return Boolean(
          useLast ? innermost[innermost.length - 1] : innermost[0]
        );
      },
      { target: label, width: maxWidth, useLast: last }
    );
  }

  /** 按精确文本点击宽度受控的可见控件。 */
  async clickText(
    label: string,
    options: { maxWidth?: number; last?: boolean } = {}
  ): Promise<boolean> {
    const { maxWidth = 260, last = false } = options;
    return this.page.evaluate(
      ({ target, width, useLast }) => {
        const normalize = (text: string | null): string =>
          (text ?? '').replace(/\s+/g, ' ').trim();
        const hits = Array.from(
          document.querySelectorAll(
            'button,.ant-btn,.el-button,span,div,a'
          )
        ).filter((element) => {
          if (!(element instanceof HTMLElement)) {
            return false;
          }
          return (
            normalize(element.innerText || element.textContent) === target &&
            element.offsetHeight > 0 &&
            element.offsetWidth > 0 &&
            element.offsetWidth <= width
          );
        });
        const innermost = hits.filter(
          (element) =>
            !hits.some(
              (candidate) =>
                candidate !== element && element.contains(candidate)
            )
        );
        const targetElement = useLast
          ? innermost[innermost.length - 1]
          : innermost[0];
        if (!(targetElement instanceof HTMLElement)) {
          return false;
        }
        const interactiveTarget =
          targetElement.closest(
            'button,a,[role="button"],.ant-btn,.el-button'
          ) ?? targetElement;

        ['mousedown', 'mouseup', 'click'].forEach((type) => {
          interactiveTarget.dispatchEvent(
            new MouseEvent(type, {
              bubbles: true,
              cancelable: true,
              view: window
            })
          );
        });
        return true;
      },
      { target: label, width: maxWidth, useLast: last }
    );
  }

  /**
   * 点击会调用 window.open 的控件，并返回目标 URL。
   */
  async clickAndCaptureOpenUrl(locator: Locator): Promise<string | null> {
    await this.page.evaluate(() => {
      const target = window as typeof window & {
        __databaseSmokeOpenUrls?: string[];
        __databaseSmokeOriginalOpen?: typeof window.open;
      };
      target.__databaseSmokeOpenUrls = [];
      target.__databaseSmokeOriginalOpen = window.open;
      window.open = ((url?: string | URL) => {
        target.__databaseSmokeOpenUrls?.push(String(url ?? ''));
        return null;
      }) as typeof window.open;
    });

    try {
      await locator.evaluate((element) => {
        ['mousedown', 'mouseup', 'click'].forEach((type) => {
          element.dispatchEvent(
            new MouseEvent(type, {
              bubbles: true,
              cancelable: true,
              view: window
            })
          );
        });
      });
      await this.page.waitForTimeout(1_000);
      const openedUrl = await this.page.evaluate(() => {
        const target = window as typeof window & {
          __databaseSmokeOpenUrls?: string[];
        };
        return (
          target.__databaseSmokeOpenUrls?.find((item) => Boolean(item)) ?? null
        );
      });
      return openedUrl
        ? new URL(openedUrl, this.page.url()).toString()
        : null;
    } finally {
      await this.page.evaluate(() => {
        const target = window as typeof window & {
          __databaseSmokeOpenUrls?: string[];
          __databaseSmokeOriginalOpen?: typeof window.open;
        };
        if (target.__databaseSmokeOriginalOpen) {
          window.open = target.__databaseSmokeOriginalOpen;
        }
        delete target.__databaseSmokeOpenUrls;
        delete target.__databaseSmokeOriginalOpen;
      });
    }
  }

  /** 在可见弹层内点击指定确认按钮。 */
  async confirmVisibleOverlay(
    pattern: RegExp,
    containerText?: string
  ): Promise<boolean> {
    return this.page.evaluate(({ patternSource, patternFlags, targetText }) => {
      const matcher = new RegExp(patternSource, patternFlags);
      const normalize = (text: string | null): string =>
        (text ?? '').replace(/\s+/g, ' ').trim();
      const overlay = Array.from(
        document.querySelectorAll(
          '.ant-modal-wrap, .el-overlay, .ant-drawer'
        )
      ).find(
        (item) =>
          item instanceof HTMLElement &&
          item.offsetHeight > 80 &&
          getComputedStyle(item).display !== 'none' &&
          (!targetText || normalize(item.textContent).includes(targetText))
      );
      if (!(overlay instanceof HTMLElement)) {
        return false;
      }

      const buttons = Array.from(
        overlay.querySelectorAll('button, .ant-btn, .el-button, span, div')
      ).filter((item) => {
        if (!(item instanceof HTMLElement)) {
          return false;
        }
        return (
          matcher.test(normalize(item.innerText || item.textContent)) &&
          item.offsetHeight > 0 &&
          item.offsetWidth < 180
        );
      });
      const button = buttons[buttons.length - 1];
      if (!(button instanceof HTMLElement)) {
        return false;
      }

      ['mousedown', 'mouseup', 'click'].forEach((type) => {
        button.dispatchEvent(
          new MouseEvent(type, {
            bubbles: true,
            cancelable: true,
            view: window
          })
        );
      });
      return true;
    }, {
      patternSource: pattern.source,
      patternFlags: pattern.flags,
      targetText: containerText
    });
  }
}
