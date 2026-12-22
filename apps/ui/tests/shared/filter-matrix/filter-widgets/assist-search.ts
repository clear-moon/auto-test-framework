import type { Locator, Page, Request } from '@playwright/test';
import {
  waitForBusyGone,
  waitForNextApi,
  waitForOverlayHidden,
  waitForOverlayVisible
} from '../../database-smoke/components/database/database-interactions.component.js';
import { fieldRowExists, locateFieldRow } from './locate-row.js';
import type {
  FilterWidgetProcedure,
  FilterWidgetSession,
  FilterWidgetStepResult
} from './types.js';

const ASSIST_MODAL = '.assist-quick-modal';
const GARBAGE_KEYWORD = '测试数据=-=';

/**
 * 判断 URL 是否为辅助检索查询（不含导出）。
 */
function isAssistSearchUrl(url: string, apiSeg: string): boolean {
  if (!url.includes(apiSeg)) {
    return false;
  }
  if (url.includes('assistance_export') || url.includes('assist/export')) {
    return false;
  }
  return (
    url.includes('assistance_search') || url.includes('/list/assistance')
  );
}

/**
 * 等待下一次辅助检索查询接口。
 */
function waitAssistSearchApi(
  page: Page,
  apiSeg: string
): Promise<Request | null> {
  return page
    .waitForRequest((request) => isAssistSearchUrl(request.url(), apiSeg), {
      timeout: 45_000
    })
    .then(async (request) => {
      await request.response().catch(() => null);
      return request;
    })
    .catch(() => null);
}

/**
 * 定位已打开的辅助检索弹框。
 */
function locateAssistModal(page: Page): Locator {
  return page.locator(`${ASSIST_MODAL}:visible, .ant-modal-wrap${ASSIST_MODAL}:visible`).first();
}

/**
 * 左侧树首个可见节点。
 */
function locateFirstTreeNode(modal: Locator): Locator {
  return modal.locator('.left-content .ant-tree-treenode:visible').first();
}

/**
 * 读取树节点展示名，去掉数量。
 */
async function readNodeName(node: Locator): Promise<string> {
  const title = node.locator('.title-info .title, .title').first();
  if ((await title.count()) > 0) {
    return ((await title.innerText()) ?? '').replace(/\s+/g, ' ').trim();
  }
  return ((await node.innerText()) ?? '').replace(/\s+/g, ' ').trim();
}

/**
 * 读取树节点右侧数量；没有则返回 null。
 */
async function readNodeCount(node: Locator): Promise<number | null> {
  const count = node.locator('.title-info .count, .count').first();
  if ((await count.count()) === 0) {
    return null;
  }
  const text = ((await count.innerText()) ?? '').replace(/,/g, '').trim();
  if (!text) {
    return null;
  }
  const matched = text.match(/-?\d+/);
  if (!matched) {
    return null;
  }
  return Number(matched[0]);
}

/**
 * 打开字段行「更多」辅助检索弹框，并等待查询接口。
 */
async function openAssistModal(
  session: FilterWidgetSession
): Promise<FilterWidgetStepResult & { modal?: Locator }> {
  const { page, field, profile } = session;
  const row = locateFieldRow(page, field);
  if (!(await fieldRowExists(row))) {
    return { error: `未找到筛选项：${field.label}`, kind: 'ui' };
  }
  const trigger = row
    .locator('.icon-shaixuan, .assist, .icon-text')
    .filter({ hasText: '更多' })
    .first();
  if ((await trigger.count()) === 0) {
    return { error: `未找到辅助检索入口：${field.label}`, kind: 'ui' };
  }
  const apiPromise = waitAssistSearchApi(page, profile.apiSeg);
  await trigger.click({ timeout: 5_000 });
  await waitForOverlayVisible(page, 8_000);
  const request = await apiPromise;
  if (!request) {
    return { error: `辅助检索接口无响应：${field.label}`, kind: 'timeout' };
  }
  await waitForBusyGone(page, 5_000);
  const modal = locateAssistModal(page);
  if ((await modal.count()) === 0) {
    return { error: `辅助检索弹框未打开：${field.label}`, kind: 'ui' };
  }
  await modal
    .locator('.left-content .ant-tree-treenode, .data-none')
    .first()
    .waitFor({ state: 'visible', timeout: 15_000 })
    .catch(() => undefined);
  return { modal };
}

/**
 * 在弹框内填关键词并点搜索。
 */
async function searchInModal(
  page: Page,
  modal: Locator,
  apiSeg: string,
  keyword: string
): Promise<Request | null> {
  const input = modal
    .locator('input.key-search, input[placeholder="输入关键词"]')
    .first();
  await input.click({ timeout: 5_000 });
  await input.fill(keyword);
  const apiPromise = waitAssistSearchApi(page, apiSeg);
  await modal.locator('.search-btn').first().click({ timeout: 5_000 });
  const request = await apiPromise;
  await waitForBusyGone(page, 5_000);
  return request;
}

/**
 * 清空弹框关键词，退出搜索态并恢复全量列表。
 */
async function clearModalKeyword(modal: Locator): Promise<void> {
  const input = modal
    .locator('input.key-search, input[placeholder="输入关键词"]')
    .first();
  await input.click({ timeout: 5_000 });
  await input.fill('');
  await input.blur();
  await waitForBusyGone(modal.page(), 2_000);
  await modal
    .locator('.left-content .ant-tree-treenode, .data-none')
    .first()
    .waitFor({ state: 'visible', timeout: 10_000 })
    .catch(() => undefined);
}

/**
 * 勾选左侧树首行。
 */
async function checkFirstTreeNode(modal: Locator): Promise<boolean> {
  const node = locateFirstTreeNode(modal);
  if ((await node.count()) === 0) {
    return false;
  }
  const checkbox = node.locator('.ant-tree-checkbox').first();
  if ((await checkbox.count()) > 0) {
    await checkbox.click({ timeout: 4_000 });
  } else {
    await node.click({ timeout: 4_000 });
  }
  await waitForBusyGone(modal.page(), 1_000);
  return true;
}

/**
 * 判断导出请求是否成功（只看本次接口，不等轮询）。
 */
async function assertExportOk(request: Request): Promise<FilterWidgetStepResult> {
  const response = await request.response();
  if (!response) {
    return { error: '辅助检索导出接口无响应', kind: 'ui' };
  }
  if (!response.ok()) {
    return {
      error: `辅助检索导出 HTTP ${response.status()}`,
      kind: 'http'
    };
  }
  const body = (await response.json().catch(() => null)) as {
    code?: number | string;
    error?: string;
  } | null;
  if (body && body.code !== undefined && body.code !== 0 && body.code !== '0' && body.code !== 200) {
    return {
      error: `辅助检索导出业务码 ${String(body.code)}`,
      kind: 'ui'
    };
  }
  return {};
}

/**
 * 辅助检索弹框 7 步：有数据、正向搜索、乱值空结果、右侧回显、清空、导出、确定后检索量。
 */
export const runAssistSearch: FilterWidgetProcedure = async (session) => {
  const { page, field, profile } = session;
  let modal: Locator | undefined;
  let firstName = '';
  let openedOk = false;

  await session.runStep(`逐项检索-${field.label}-辅助-有数据`, async () => {
    const opened = await openAssistModal(session);
    if (opened.error || !opened.modal) {
      return opened;
    }
    modal = opened.modal;
    const empty = modal.locator('.data-none').filter({ hasText: '暂无数据' });
    const node = locateFirstTreeNode(modal);
    if ((await empty.count()) > 0 && (await empty.first().isVisible().catch(() => false))) {
      return { error: `辅助检索显示暂无数据：${field.label}`, kind: 'ui' };
    }
    if ((await node.count()) === 0) {
      return { error: `辅助检索左侧无数据：${field.label}`, kind: 'ui' };
    }
    firstName = await readNodeName(node);
    if (!firstName) {
      return { error: `辅助检索首行无文本：${field.label}`, kind: 'ui' };
    }
    openedOk = true;
    return {};
  });

  if (!openedOk || !modal) {
    return;
  }

  await session.runStep(`逐项检索-${field.label}-辅助-正向搜索`, async () => {
    const request = await searchInModal(page, modal!, profile.apiSeg, firstName);
    if (!request) {
      return { error: `辅助检索正向搜索接口无响应：${field.label}`, kind: 'timeout' };
    }
    const empty = modal!.locator('.data-none').filter({ hasText: '暂无数据' });
    if ((await empty.count()) > 0 && (await empty.first().isVisible().catch(() => false))) {
      return { error: `辅助检索正向搜索后暂无数据：${field.label}`, kind: 'ui' };
    }
    const resultName = await readNodeName(locateFirstTreeNode(modal!));
    if (!resultName.includes(firstName)) {
      return {
        error: `辅助检索正向搜索首行未包含「${firstName}」，实际「${resultName}」`,
        kind: 'ui'
      };
    }
    return {};
  });

  await session.runStep(`逐项检索-${field.label}-辅助-乱值空结果`, async () => {
    const request = await searchInModal(
      page,
      modal!,
      profile.apiSeg,
      GARBAGE_KEYWORD
    );
    if (!request) {
      return { error: `辅助检索乱值搜索接口无响应：${field.label}`, kind: 'timeout' };
    }
    const empty = modal!.locator('.data-none').filter({ hasText: '暂无数据' });
    if ((await empty.count()) === 0 || !(await empty.first().isVisible().catch(() => false))) {
      return { error: `辅助检索乱值搜索未显示暂无数据：${field.label}`, kind: 'ui' };
    }
    return {};
  });

  await session.runStep(`逐项检索-${field.label}-辅助-右侧回显`, async () => {
    await clearModalKeyword(modal!);
    const node = locateFirstTreeNode(modal!);
    if ((await node.count()) === 0) {
      return { error: `清空关键词后左侧无数据：${field.label}`, kind: 'ui' };
    }
    firstName = await readNodeName(node);
    if (!(await checkFirstTreeNode(modal!))) {
      return { error: `未能勾选辅助检索首行：${field.label}`, kind: 'ui' };
    }
    const rightItem = modal!.locator('.right-item').filter({ hasText: firstName });
    if ((await rightItem.count()) === 0) {
      return { error: `右侧未回显「${firstName}」：${field.label}`, kind: 'ui' };
    }
    return {};
  });

  await session.runStep(`逐项检索-${field.label}-辅助-清空`, async () => {
    await modal!
      .locator('.ant-modal-footer button, .ant-modal-footer .ant-btn')
      .filter({ hasText: '清空' })
      .first()
      .click({ timeout: 5_000 });
    await waitForBusyGone(page, 1_000);
    if ((await modal!.locator('.right-item').count()) > 0) {
      return { error: `点击清空后右侧仍有数据：${field.label}`, kind: 'ui' };
    }
    return {};
  });

  await session.runStep(`逐项检索-${field.label}-辅助-导出`, async () => {
    const exportPromise = waitForNextApi(page, {
      apiSeg: profile.apiSeg,
      hints: ['assist/export', 'assistance_export'],
      waitForResponseFinished: true
    });
    await modal!.locator('.export-btn').filter({ hasText: '导出所有数据' }).click({
      timeout: 5_000
    });
    const request = await exportPromise;
    if (!request) {
      return { error: `辅助检索导出接口无响应：${field.label}`, kind: 'timeout' };
    }
    return assertExportOk(request);
  });

  await session.runStep(`逐项检索-${field.label}-辅助-确定检索`, async () => {
    const node = locateFirstTreeNode(modal!);
    if ((await node.count()) === 0) {
      return { error: `确定前左侧无数据：${field.label}`, kind: 'ui' };
    }
    const expectedCount = await readNodeCount(node);
    if (!(await checkFirstTreeNode(modal!))) {
      return { error: `确定前未能勾选首行：${field.label}`, kind: 'ui' };
    }
    await modal!
      .locator('.ant-modal-footer button, .ant-modal-footer .ant-btn')
      .filter({ hasText: '确定' })
      .first()
      .click({ timeout: 5_000 });
    await waitForOverlayHidden(page, 5_000);
    await waitForBusyGone(page, 2_000);
    const searched = await session.search();
    if (searched.error) {
      return searched;
    }
    const expected = expectedCount ?? 0;
    const actual = searched.total ?? 0;
    if (expected !== actual) {
      return {
        error: `辅助检索确定后列表总数 ${actual} 与首行数量 ${expected} 不一致：${field.label}`,
        kind: 'ui'
      };
    }
    return {};
  });
};
