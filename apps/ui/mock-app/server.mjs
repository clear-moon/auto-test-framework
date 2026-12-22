import { readFileSync } from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HOST = '127.0.0.1';
const PORT = Number(process.env.MOCK_APP_PORT ?? 4173);
const PUBLIC_DIR = path.join(
  path.dirname(fileURLToPath(import.meta.url)),
  'public'
);

const LOGIN_HTML = readFileSync(path.join(PUBLIC_DIR, 'login.html'), 'utf8');
const RECORDS_HTML = readFileSync(path.join(PUBLIC_DIR, 'records.html'), 'utf8');

/** 合成演示账号（非真实账号）。 */
const USERS = [
  {
    username: 'demo_admin',
    password: 'demopassword',
    displayName: '演示管理员',
    role: 'admin'
  },
  {
    username: 'demo_viewer',
    password: 'demopassword',
    displayName: '演示访客',
    role: 'viewer'
  }
];

/** 合成演示记录种子数据。 */
const records = [
  {
    id: 'rec-1001',
    title: 'Q1 季度经营简报',
    category: '报表',
    status: 'active',
    owner: '演示管理员',
    createdAt: '2026-01-15'
  },
  {
    id: 'rec-1002',
    title: 'Q2 季度经营简报',
    category: '报表',
    status: 'active',
    owner: '演示管理员',
    createdAt: '2026-04-10'
  },
  {
    id: 'rec-1003',
    title: '年度归档清单',
    category: '文档',
    status: 'archived',
    owner: '演示访客',
    createdAt: '2025-12-28'
  },
  {
    id: 'rec-1004',
    title: '素材归档索引',
    category: '素材',
    status: 'archived',
    owner: '演示访客',
    createdAt: '2025-11-02'
  },
  {
    id: 'rec-1005',
    title: '草稿需求摘要',
    category: '文档',
    status: 'draft',
    owner: '演示管理员',
    createdAt: '2026-05-06'
  },
  {
    id: 'rec-1006',
    title: '季度素材包',
    category: '素材',
    status: 'active',
    owner: '演示访客',
    createdAt: '2026-02-20'
  }
];
let nextRecordId = 1007;

/** 会话有效期（毫秒），与 Set-Cookie 的 Max-Age 保持一致。 */
const SESSION_TTL_MS = 2 * 60 * 60 * 1000;

/** 生成无状态会话 token，服务重启后仍可校验。 */
function createSessionToken(username) {
  const payload = { u: username, exp: Date.now() + SESSION_TTL_MS };
  return Buffer.from(JSON.stringify(payload), 'utf8').toString('base64url');
}

/** 输出帖子用户信息，避免返回密码。 */
function publicUser(user) {
  return {
    username: user.username,
    displayName: user.displayName,
    role: user.role
  };
}

/** 解析请求 Cookie 头。 */
function parseCookies(request) {
  const header = request.headers.cookie ?? '';
  const result = {};
  for (const part of header.split(';')) {
    const index = part.indexOf('=');
    if (index < 0) {
      continue;
    }
    const key = part.slice(0, index).trim();
    const value = part.slice(index + 1).trim();
    if (key) {
      result[key] = decodeURIComponent(value);
    }
  }
  return result;
}

/** 根据 Cookie 解析当前登录用户。 */
function resolveSessionUser(request) {
  const token = parseCookies(request).demo_session;
  if (!token) {
    return null;
  }
  try {
    const payload = JSON.parse(
      Buffer.from(token, 'base64url').toString('utf8')
    );
    if (
      typeof payload?.u !== 'string' ||
      typeof payload?.exp !== 'number' ||
      payload.exp <= Date.now()
    ) {
      return null;
    }
    return USERS.find((user) => user.username === payload.u) ?? null;
  } catch {
    return null;
  }
}

/** 读取并解析 JSON 请求体；解析失败返回 null。 */
function readJsonBody(request) {
  return new Promise((resolve) => {
    const chunks = [];
    request.on('data', (chunk) => chunks.push(chunk));
    request.on('end', () => {
      const raw = Buffer.concat(chunks).toString('utf8');
      if (!raw) {
        resolve({});
        return;
      }
      try {
        resolve(JSON.parse(raw));
      } catch {
        resolve(null);
      }
    });
    request.on('error', () => resolve(null));
  });
}

/** 发送 JSON 响应。 */
function sendJson(response, status, payload, extraHeaders = {}) {
  const body = JSON.stringify(payload);
  response.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(body),
    'Cache-Control': 'no-store',
    ...extraHeaders
  });
  response.end(body);
}

/** 发送 HTML 响应。 */
function sendHtml(response, status, html) {
  response.writeHead(status, {
    'Content-Type': 'text/html; charset=utf-8',
    'Content-Length': Buffer.byteLength(html),
    'Cache-Control': 'no-store'
  });
  response.end(html);
}

/** 重定向到指定路径。 */
function redirect(response, location, headers = {}) {
  response.writeHead(302, { Location: location, ...headers });
  response.end();
}

/** 生成登录 Cookie 响应头。 */
function sessionCookie(token) {
  return `demo_session=${token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=7200`;
}

/** 处理单个 HTTP 请求。 */
async function handleRequest(request, response) {
  const url = new URL(request.url ?? '/', `http://${HOST}:${PORT}`);
  const { pathname, searchParams } = url;
  const method = request.method ?? 'GET';

  if (method === 'GET' && pathname === '/health') {
    sendJson(response, 200, { ok: true, service: 'demo-mock-app' });
    return;
  }

  if (method === 'GET' && pathname === '/') {
    redirect(response, '/records');
    return;
  }

  if (method === 'GET' && pathname === '/login') {
    if (resolveSessionUser(request)) {
      redirect(response, '/records');
      return;
    }
    sendHtml(response, 200, LOGIN_HTML);
    return;
  }

  if (method === 'GET' && pathname === '/records') {
    if (!resolveSessionUser(request)) {
      redirect(response, '/login');
      return;
    }
    sendHtml(response, 200, RECORDS_HTML);
    return;
  }

  if (method === 'POST' && pathname === '/api/auth/login') {
    const body = await readJsonBody(request);
    const username = typeof body?.username === 'string' ? body.username.trim() : '';
    const password = typeof body?.password === 'string' ? body.password : '';
    const user = USERS.find(
      (item) => item.username === username && item.password === password
    );
    if (!user) {
      sendJson(response, 401, { ok: false, message: '账号或密码错误' });
      return;
    }
    const token = createSessionToken(user.username);
    sendJson(
      response,
      200,
      { ok: true, user: publicUser(user) },
      { 'Set-Cookie': sessionCookie(token) }
    );
    return;
  }

  if (method === 'POST' && pathname === '/api/auth/logout') {
    sendJson(
      response,
      200,
      { ok: true },
      { 'Set-Cookie': 'demo_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0' }
    );
    return;
  }

  if (method === 'GET' && pathname === '/api/auth/me') {
    const user = resolveSessionUser(request);
    if (!user) {
      sendJson(response, 401, { ok: false, message: '未登录' });
      return;
    }
    sendJson(response, 200, { ok: true, user: publicUser(user) });
    return;
  }

  if (pathname === '/api/records') {
    const user = resolveSessionUser(request);
    if (!user) {
      sendJson(response, 401, { ok: false, message: '未登录' });
      return;
    }

    if (method === 'GET') {
      const keyword = (searchParams.get('keyword') ?? '').trim().toLowerCase();
      const status = (searchParams.get('status') ?? '').trim();
      const items = records.filter((record) => {
        const matchesKeyword =
          !keyword || record.title.toLowerCase().includes(keyword);
        const matchesStatus = !status || status === 'all' || record.status === status;
        return matchesKeyword && matchesStatus;
      });
      sendJson(response, 200, { ok: true, total: items.length, items });
      return;
    }

    if (method === 'POST') {
      const body = await readJsonBody(request);
      const title = typeof body?.title === 'string' ? body.title.trim() : '';
      if (!title) {
        sendJson(response, 400, { ok: false, message: '标题不能为空' });
        return;
      }
      const category =
        typeof body?.category === 'string' && body.category.trim()
          ? body.category.trim()
          : '文档';
      const owner =
        typeof body?.owner === 'string' && body.owner.trim()
          ? body.owner.trim()
          : user.displayName;
      const record = {
        id: `rec-${nextRecordId}`,
        title,
        category,
        status: 'active',
        owner,
        createdAt: new Date().toISOString().slice(0, 10)
      };
      nextRecordId += 1;
      records.unshift(record);
      sendJson(response, 201, { ok: true, record });
      return;
    }
  }

  sendJson(response, 404, { ok: false, message: 'Not Found' });
}

const server = http.createServer((request, response) => {
  handleRequest(request, response).catch((error) => {
    console.error('mock-app request failed:', error);
    if (!response.headersSent) {
      sendJson(response, 500, { ok: false, message: 'Internal Error' });
    } else {
      response.end();
    }
  });
});

server.on('error', (error) => {
  console.error(`mock-app 启动失败：${error.message}`);
  process.exit(1);
});

server.listen(PORT, HOST, () => {
  console.log(`Demo mock-app listening on http://${HOST}:${PORT}`);
});
