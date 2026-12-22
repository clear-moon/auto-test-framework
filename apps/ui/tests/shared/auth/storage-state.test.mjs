import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import {
  inspectStorageState,
  resolveSmokeAuthReuse
} from './storage-state.ts';

const requiredCookies = ['demo_session', 'user', 'userUuid'];

/** 创建临时 storageState 测试文件。 */
async function writeState(directory, name, value) {
  const file = path.join(directory, name);
  await fs.writeFile(file, typeof value === 'string' ? value : JSON.stringify(value));
  return file;
}

/** 构造指定剩余时间的认证 Cookie。 */
function cookie(name, remainingMs) {
  return {
    name,
    expires: Math.floor((Date.now() + remainingMs) / 1_000)
  };
}

test('有效登录态允许复用', async (t) => {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'auth-state-'));
  t.after(() => fs.rm(directory, { recursive: true, force: true }));
  const file = await writeState(directory, 'valid.json', {
    cookies: requiredCookies.map((name) => cookie(name, 60 * 60 * 1_000)),
    origins: []
  });

  const result = await inspectStorageState(file, requiredCookies);
  assert.equal(result.reusable, true);
});

test('缺少认证 Cookie 时不允许复用', async (t) => {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'auth-state-'));
  t.after(() => fs.rm(directory, { recursive: true, force: true }));
  const file = await writeState(directory, 'missing.json', {
    cookies: requiredCookies
      .filter((name) => name !== 'userUuid')
      .map((name) => cookie(name, 60 * 60 * 1_000)),
    origins: []
  });

  const result = await inspectStorageState(file, requiredCookies);
  assert.equal(result.reusable, false);
  assert.deepEqual(result.missingCookies, ['userUuid']);
});

test('Cookie 即将过期时不允许复用', async (t) => {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'auth-state-'));
  t.after(() => fs.rm(directory, { recursive: true, force: true }));
  const file = await writeState(directory, 'expiring.json', {
    cookies: requiredCookies.map((name) =>
      cookie(name, name === 'demo_session' ? 60 * 1_000 : 60 * 60 * 1_000)
    ),
    origins: []
  });

  const result = await inspectStorageState(file, requiredCookies);
  assert.equal(result.reusable, false);
  assert.deepEqual(result.expiringCookies, ['demo_session']);
});

test('损坏的登录态文件不允许复用', async (t) => {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'auth-state-'));
  t.after(() => fs.rm(directory, { recursive: true, force: true }));
  const file = await writeState(directory, 'broken.json', '{not-json');

  const result = await inspectStorageState(file, requiredCookies);
  assert.equal(result.reusable, false);
});

test('默认复用有效登录态', async (t) => {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'auth-state-'));
  const previousValue = process.env.DB_SMOKE_REUSE_AUTH;
  delete process.env.DB_SMOKE_REUSE_AUTH;
  t.after(async () => {
    if (previousValue === undefined) {
      delete process.env.DB_SMOKE_REUSE_AUTH;
    } else {
      process.env.DB_SMOKE_REUSE_AUTH = previousValue;
    }
    await fs.rm(directory, { recursive: true, force: true });
  });
  const file = await writeState(directory, 'valid.json', {
    cookies: requiredCookies.map((name) => cookie(name, 60 * 60 * 1_000)),
    origins: []
  });

  const decision = await resolveSmokeAuthReuse(file, requiredCookies);
  assert.equal(decision.reuse, true);
  assert.equal(decision.result.mode, 'reused');
});

test('显式禁用登录态复用时强制重新登录', async (t) => {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'auth-state-'));
  const previousValue = process.env.DB_SMOKE_REUSE_AUTH;
  process.env.DB_SMOKE_REUSE_AUTH = '0';
  t.after(async () => {
    if (previousValue === undefined) {
      delete process.env.DB_SMOKE_REUSE_AUTH;
    } else {
      process.env.DB_SMOKE_REUSE_AUTH = previousValue;
    }
    await fs.rm(directory, { recursive: true, force: true });
  });
  const file = await writeState(directory, 'valid.json', {
    cookies: requiredCookies.map((name) => cookie(name, 60 * 60 * 1_000)),
    origins: []
  });

  const decision = await resolveSmokeAuthReuse(file, requiredCookies);
  assert.equal(decision.reuse, false);
  assert.equal(decision.result.mode, 'refreshed');
  assert.equal(decision.result.reason, '已显式禁用登录态复用');
});
