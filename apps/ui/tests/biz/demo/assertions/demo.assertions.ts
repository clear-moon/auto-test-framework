import { expect } from '@playwright/test';
import type { LoginResult } from '../models/auth.model.js';
import type { RecordListSnapshot } from '../models/record.model.js';

/** 断言登录成功并进入记录页。 */
export function expectLoginSucceeded(
  result: LoginResult,
  expectedDisplayName: string
): void {
  expect(result.ok).toBe(true);
  expect(result.message).toBeNull();
  expect(result.user?.displayName).toBe(expectedDisplayName);
  expect(result.landingPath).toBe('/records');
}

/** 断言登录失败并展示错误提示。 */
export function expectLoginFailed(
  result: LoginResult,
  expectedMessage: string
): void {
  expect(result.ok).toBe(false);
  expect(result.user).toBeNull();
  expect(result.message).toContain(expectedMessage);
}

/** 断言列表快照的当前用户、总数与标题集合。 */
export function expectRecordSearchResult(
  snapshot: RecordListSnapshot,
  expected: { currentUser: string; expectedTitles: readonly string[] }
): void {
  expect(snapshot.currentUser).toBe(expected.currentUser);
  expect(snapshot.total).toBe(expected.expectedTitles.length);
  expect(snapshot.rows.map((row) => row.title)).toEqual([
    ...expected.expectedTitles
  ]);
}

/** 断言新建记录后列表总数增加且新记录出现在首行。 */
export function expectRecordCreated(
  snapshot: RecordListSnapshot,
  expected: {
    currentUser: string;
    title: string;
    category: string;
    owner: string;
    previousTotal: number;
  }
): void {
  expect(snapshot.currentUser).toBe(expected.currentUser);
  expect(snapshot.total).toBe(expected.previousTotal + 1);
  expect(snapshot.rows).toHaveLength(expected.previousTotal + 1);
  expect(snapshot.rows[0]).toEqual({
    title: expected.title,
    category: expected.category,
    status: '启用',
    owner: expected.owner
  });
}
