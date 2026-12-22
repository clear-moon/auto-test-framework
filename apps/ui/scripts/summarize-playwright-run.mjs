import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import {
  buildRunLayout,
  readLatestRunDir
} from './playwright-run-dir.mjs';

/** 库能力模块 key 与中文展示名。 */
const MODULE_NAMES = {
  filters: '筛选项',
  list: '列表与浏览维',
  advancedSearch: '高级检索',
  chart: '图表分析',
  pivot: '数据透视',
  listExport: '列表导出',
  sidePanels: '周边功能',
  detail: '详情页',
  compare: '数据对比'
};

/** 能力目录名到模块 key。 */
const MODULE_DIRS = {
  筛选项: 'filters',
  列表与浏览维: 'list',
  高级检索: 'advancedSearch',
  图表分析: 'chart',
  数据透视: 'pivot',
  列表导出: 'listExport',
  周边功能: 'sidePanels',
  详情页: 'detail',
  数据对比: 'compare'
};

/** stdout 里每条失败最多带出的模块问题条数。 */
const MAX_STDOUT_ISSUES = 8;

/** 错误正文截断长度。 */
const MAX_ERROR_CHARS = 500;

/**
 * 解析命令行参数。
 * @param {string[]} argv
 */
function parseArgs(argv) {
  const options = {
    elapsedMs: process.env.PW_ELAPSED_MS,
    exitCode: process.env.PW_EXIT_CODE,
    runDir: null
  };
  for (let index = 0; index < argv.length; index += 1) {
    const key = argv[index];
    const value = argv[index + 1];
    if (key === '--elapsed-ms' && value != null) {
      options.elapsedMs = value;
      index += 1;
    } else if (key === '--exit-code' && value != null) {
      options.exitCode = value;
      index += 1;
    } else if (key === '--run-dir' && value != null) {
      options.runDir = value;
      index += 1;
    }
  }
  return options;
}

/**
 * 把毫秒格式化成精确中文耗时。
 * @param {number | null} ms
 */
function formatDuration(ms) {
  if (ms == null || Number.isNaN(ms)) {
    return '未知';
  }
  const seconds = ms / 1000;
  const minutes = Math.floor(seconds / 60);
  const remain = seconds - minutes * 60;
  const precise = `${seconds.toFixed(3)} 秒`;
  if (minutes <= 0) {
    return precise;
  }
  return `${precise}（${minutes} 分 ${remain.toFixed(3)} 秒）`;
}

/**
 * 截断超长文本。
 * @param {string} text
 * @param {number} max
 */
function truncate(text, max) {
  if (!text || text.length <= max) {
    return text ?? '';
  }
  return `${text.slice(0, max)}…（已截断，原始 ${text.length} 字符）`;
}

/**
 * 读取 JSON；失败时返回错误而不抛出。
 * @param {string} filePath
 */
function tryReadJson(filePath) {
  if (!filePath || !existsSync(filePath)) {
    return { value: null, error: `文件不存在：${filePath ?? '未提供路径'}` };
  }
  try {
    return {
      value: JSON.parse(readFileSync(filePath, 'utf8')),
      error: null
    };
  } catch (error) {
    return {
      value: null,
      error: `解析 JSON 失败：${filePath}：${
        error instanceof Error ? error.message : String(error)
      }`
    };
  }
}

/**
 * 递归展开 Playwright JSON reporter 的 suite。
 * @param {unknown[]} suites
 * @param {string[]} parents
 * @param {object[]} output
 */
function collectJsonSpecs(suites, parents = [], output = []) {
  for (const suite of suites ?? []) {
    const nextParents = suite.title ? [...parents, suite.title] : [...parents];
    for (const spec of suite.specs ?? []) {
      output.push({ suiteTitles: nextParents, spec });
    }
    collectJsonSpecs(suite.suites, nextParents, output);
  }
  return output;
}

/**
 * 从标签或路径解析库能力模块 key。
 * @param {string[]} tags
 * @param {string | null} file
 * @param {string} title
 */
function resolveModule(tags, file, title) {
  const tag = (tags ?? []).find((item) =>
    /^@database-module-[a-z]+$/i.test(item)
  );
  const fromTag = tag?.slice('@database-module-'.length);
  if (fromTag && Object.hasOwn(MODULE_NAMES, fromTag)) {
    return fromTag;
  }
  const normalized = (file ?? '').replaceAll('\\', '/');
  for (const [dirName, key] of Object.entries(MODULE_DIRS)) {
    if (normalized.includes(`/testcases/`) && normalized.includes(`/${dirName}/`)) {
      return key;
    }
  }
  const fromTitle = Object.entries(MODULE_NAMES).find(([, name]) =>
    title.includes(name)
  )?.[0];
  return fromTitle ?? null;
}

/**
 * 从标签或路径解析 profileId。
 * @param {string[]} tags
 * @param {string | null} file
 */
function resolveProfileId(tags, file) {
  const tag = (tags ?? []).find((item) => /^@db-[a-z0-9-]+$/i.test(item));
  if (tag) {
    return tag.slice(4);
  }
  const match = (file ?? '')
    .replaceAll('\\', '/')
    .match(/\/testcases\/([^/]+)\//);
  return match?.[1] ?? null;
}

/**
 * 判断是否为登录 / setup 前置用例。
 * @param {{ file?: string, projectName?: string, title: string }} item
 */
function isSetupCase(item) {
  const file = (item.file ?? '').replaceAll('\\', '/');
  const project = item.projectName ?? '';
  return (
    /\/setup\//.test(file) ||
    /-setup$/i.test(project) ||
    /登录态|storageState/i.test(item.title)
  );
}

/**
 * 把 Playwright test.status 映射成报告用结果词。
 * @param {string} status
 */
function mapCaseStatus(status) {
  if (status === 'expected') {
    return 'passed';
  }
  if (status === 'unexpected') {
    return 'failed';
  }
  if (status === 'flaky' || status === 'skipped') {
    return status;
  }
  return status ?? 'unknown';
}

/**
 * 解码 Playwright JSON 附件中的 inline body。
 * @param {{ body?: string, contentType?: string, name?: string }} attachment
 */
function decodeAttachmentJson(attachment) {
  if (!attachment?.body) {
    return null;
  }
  try {
    const text = Buffer.from(attachment.body, 'base64').toString('utf8');
    return JSON.parse(text);
  } catch {
    return null;
  }
}

/**
 * 压缩模块 JSON 报告，避免把 observedApis 整包打进 stdout。
 * @param {object} report
 */
function summarizeModuleReport(report) {
  const issues = Array.isArray(report?.issues) ? report.issues : [];
  const warnings = Array.isArray(report?.warnings) ? report.warnings : [];
  const skipped = Array.isArray(report?.skipped) ? report.skipped : [];
  const observedApis = Array.isArray(report?.observedApis)
    ? report.observedApis
    : [];
  return {
    profileId: report?.profileId ?? null,
    module: report?.module ?? null,
    moduleName: MODULE_NAMES[report?.module] ?? report?.module ?? null,
    operations: report?.operations ?? 0,
    issueCount: issues.length,
    warningCount: warnings.length,
    skippedCount: skipped.length,
    failedApiCallCount: observedApis.filter((item) => item?.success === false)
      .length,
    issues: issues.map((item) => ({
      operation: item?.operation ?? '',
      kind: item?.kind ?? '',
      message: item?.message ?? '',
      path: item?.path ?? null,
      status: item?.status ?? null,
      code: item?.code ?? null
    })),
    durationMs: null
  };
}

/**
 * 压缩 api-failures.json 附件。
 * @param {unknown} payload
 */
function summarizeApiFailures(payload) {
  const records = Array.isArray(payload) ? payload : [];
  return records.map((item) => ({
    method: item?.method ?? '',
    path: item?.path ?? '',
    status: item?.status ?? null,
    code: item?.code ?? null,
    message: item?.message ?? null,
    requestBody: item?.requestBody ?? null,
    responseBody: item?.responseBody ?? null,
    library: item?.library ?? null,
    module: item?.module ?? null
  }));
}

/**
 * 解析单条 Playwright 用例及其附件。
 * @param {object} spec
 * @param {string[]} suiteTitles
 * @param {string} runDir
 */
function buildCase(spec, suiteTitles, runDir) {
  const title = [...suiteTitles, spec.title].filter(Boolean).join(' › ');
  const tags = spec.tags ?? [];
  const file = spec.file ?? null;
  const module = resolveModule(tags, file, title);
  const cases = [];

  for (const test of spec.tests ?? []) {
    const attempts = (test.results ?? []).map((result) => {
      const errors = (result.errors ?? [])
        .map((error) => error.message)
        .filter(Boolean);
      if (errors.length === 0 && result.error?.message) {
        errors.unshift(result.error.message);
      }

      const attachments = (result.attachments ?? []).map((attachment) => {
        const absPath = attachment.path
          ? path.resolve(runDir, attachment.path)
          : null;
        const json =
          /json/i.test(attachment.contentType ?? '') ||
          /\.json$/i.test(attachment.name ?? '')
            ? decodeAttachmentJson(attachment)
            : null;
        return {
          name: attachment.name,
          contentType: attachment.contentType,
          path: absPath,
          json
        };
      });

      return {
        retry: result.retry ?? 0,
        status: result.status ?? 'unknown',
        durationMs: result.duration ?? 0,
        errors,
        attachments
      };
    });

    const latest = attempts[attempts.length - 1] ?? null;
    const durationMs = attempts.reduce(
      (total, attempt) => total + (attempt.durationMs ?? 0),
      0
    );
    const moduleReports = [];
    const apiFailures = [];
    const screenshots = [];
    let trace = null;
    let video = null;

    for (const attempt of attempts) {
      for (const attachment of attempt.attachments) {
        if (attachment.name === 'api-failures.json' && attachment.json) {
          apiFailures.push(...summarizeApiFailures(attachment.json));
        } else if (
          attachment.json &&
          typeof attachment.json === 'object' &&
          (attachment.json.profileId || attachment.json.module)
        ) {
          moduleReports.push(summarizeModuleReport(attachment.json));
        } else if (attachment.name === 'screenshot' && attachment.path) {
          screenshots.push(attachment.path);
        } else if (attachment.name === 'trace' && attachment.path) {
          trace = attachment.path;
        } else if (attachment.name === 'video' && attachment.path) {
          video = attachment.path;
        }
      }
    }

    cases.push({
      title,
      file,
      projectName: test.projectName ?? null,
      tags,
      module,
      profileId:
        moduleReports[0]?.profileId ?? resolveProfileId(tags, file),
      status: mapCaseStatus(test.status),
      durationMs,
      errors: (latest?.errors ?? []).map((item) =>
        truncate(String(item).replace(/\u001b\[[0-9;]*m/g, ''), MAX_ERROR_CHARS)
      ),
      screenshots,
      trace,
      video,
      apiFailures,
      moduleReports
    });
  }
  return cases;
}

/**
 * 渲染 run-details.md 正文。
 * @param {object} summary
 */
function renderRunDetails(summary) {
  const lines = [
    '# 耗时与模块明细',
    '',
    '## 耗时统计',
    '',
    `- 实际总耗时：${formatDuration(summary.timing.wallClockMs)}`,
    `- 实际耗时统计口径：${summary.timing.wallClockSource}`,
    `- 前置 / 登录耗时：${formatDuration(summary.timing.setupMs)}`,
    `- 用例执行耗时：${formatDuration(summary.timing.playwrightMs)}`,
    '- 分模块 / 分用例耗时：'
  ];

  for (const item of summary.cases) {
    const label = item.module
      ? `${item.profileId ?? 'unknown'} / ${MODULE_NAMES[item.module] ?? item.module}`
      : item.title;
    lines.push(
      `  - \`${label}\`：${formatDuration(item.durationMs)}，结果 \`${item.status}\``
    );
  }

  lines.push(`- 耗时来源：${summary.timing.sources.join('；')}`, '');
  lines.push('## 模块 / 用例明细（按库或用例组）', '');

  const groups = new Map();
  for (const item of summary.cases) {
    const key = isSetupCase(item)
      ? '前置 / 登录'
      : item.profileId ?? item.file ?? '未分组';
    const group = groups.get(key) ?? [];
    group.push(item);
    groups.set(key, group);
  }

  for (const [groupName, items] of groups) {
    lines.push(`### ${groupName}`, '');
    for (const item of items) {
      const moduleName =
        MODULE_NAMES[item.module] ?? item.module ?? item.title;
      const report = item.moduleReports[0];
      lines.push(`- \`${moduleName}\`：`);
      lines.push(`  - 结果：${item.status}`);
      lines.push(`  - 耗时：${formatDuration(item.durationMs)}`);
      if (report) {
        lines.push(`  - 操作数：${report.operations}`);
        lines.push(`  - 问题数：${report.issueCount}`);
        lines.push(`  - 警告数：${report.warningCount}`);
        lines.push(`  - 跳过数：${report.skippedCount}`);
        lines.push(`  - 失败接口调用数：${report.failedApiCallCount}`);
        for (const issue of report.issues) {
          lines.push(
            `  - 问题：${issue.operation} / ${issue.kind} / ${issue.message}`
          );
        }
      } else {
        lines.push('  - 操作数：不适用');
        lines.push('  - 问题数：不适用');
        lines.push('  - 警告数：不适用');
        lines.push('  - 跳过数：不适用');
        lines.push(`  - 失败接口调用数：${item.apiFailures.length}`);
      }
      if (item.errors.length > 0) {
        lines.push(`  - 错误：${item.errors[0].replaceAll('\n', ' ')}`);
      }
    }
    lines.push('');
  }

  return `${lines.join('\n')}\n`;
}

/**
 * 构造给智能体读的精简 stdout JSON。
 * @param {object} summary
 */
function buildStdoutPayload(summary) {
  return {
    ok: summary.ok,
    error: summary.error,
    runDir: summary.artifacts.runDir,
    exitCode: summary.exitCode,
    stats: summary.stats,
    timing: {
      wallClockMs: summary.timing.wallClockMs,
      wallClockSource: summary.timing.wallClockSource,
      playwrightMs: summary.timing.playwrightMs,
      setupMs: summary.timing.setupMs
    },
    artifacts: {
      report: summary.artifacts.report,
      testResults: summary.artifacts.testResults,
      resultsJson: summary.artifacts.resultsJson,
      runDetails: summary.artifacts.runDetails
    },
    cases: summary.cases.map((item) => ({
      title: item.title,
      file: item.file,
      profileId: item.profileId,
      module: item.module,
      moduleName: MODULE_NAMES[item.module] ?? null,
      status: item.status,
      durationMs: item.durationMs
    })),
    failures: summary.cases
      .filter((item) => item.status === 'failed' || item.status === 'flaky')
      .map((item) => ({
        title: item.title,
        file: item.file,
        profileId: item.profileId,
        module: item.module,
        moduleName: MODULE_NAMES[item.module] ?? null,
        status: item.status,
        durationMs: item.durationMs,
        error: item.errors[0] ?? null,
        screenshots: item.screenshots,
        trace: item.trace,
        video: item.video,
        apiFailures: item.apiFailures,
        issues: (item.moduleReports[0]?.issues ?? []).slice(
          0,
          MAX_STDOUT_ISSUES
        ),
        issueCount: item.moduleReports[0]?.issueCount ?? 0,
        operations: item.moduleReports[0]?.operations ?? null
      }))
  };
}

/**
 * 汇总最近一次 Playwright 跑次：写 run-details.md，并向 stdout 打精简 JSON。
 */
function main() {
  const options = parseArgs(process.argv.slice(2));
  const runDir = options.runDir
    ? path.resolve(options.runDir)
    : readLatestRunDir();
  if (!runDir) {
    process.stdout.write(
      `${JSON.stringify(
        {
          ok: false,
          error: '没有最近一次 Playwright 运行目录。请先执行用例。'
        },
        null,
        2
      )}\n`
    );
    process.exit(1);
  }

  const layout = buildRunLayout(runDir);
  const parsed = tryReadJson(layout.resultsJson);
  const elapsedMs = options.elapsedMs != null ? Number(options.elapsedMs) : null;
  const exitCode =
    options.exitCode == null || options.exitCode === ''
      ? null
      : Number(options.exitCode);

  const cases = [];
  if (parsed.value) {
    for (const { suiteTitles, spec } of collectJsonSpecs(
      parsed.value.suites
    )) {
      cases.push(...buildCase(spec, suiteTitles, runDir));
    }
  }

  const setupMs = cases
    .filter((item) => isSetupCase(item))
    .reduce((total, item) => total + item.durationMs, 0);
  const playwrightMs = parsed.value?.stats?.duration ?? null;
  const wallClockMs =
    elapsedMs != null && !Number.isNaN(elapsedMs) ? elapsedMs : playwrightMs;
  const wallClockSource =
    elapsedMs != null && !Number.isNaN(elapsedMs)
      ? '命令外包 Stopwatch（PW_ELAPSED_MS / --elapsed-ms）'
      : 'Playwright stats.duration（未提供墙钟，回退）';

  const summary = {
    ok: !parsed.error,
    error: parsed.error,
    exitCode: Number.isNaN(exitCode) ? null : exitCode,
    stats: {
      expected: parsed.value?.stats?.expected ?? 0,
      unexpected: parsed.value?.stats?.unexpected ?? 0,
      flaky: parsed.value?.stats?.flaky ?? 0,
      skipped: parsed.value?.stats?.skipped ?? 0
    },
    timing: {
      wallClockMs,
      wallClockSource,
      playwrightMs,
      setupMs,
      sources: [
        wallClockSource,
        'Playwright JSON reporter：stats.duration 与 results[].duration',
        `运行目录：${runDir}`
      ]
    },
    artifacts: {
      runDir,
      report: path.join(layout.reportDir, 'index.html'),
      testResults: layout.outputDir,
      resultsJson: layout.resultsJson,
      runDetails: path.join(runDir, 'run-details.md')
    },
    cases
  };

  if (!parsed.error) {
    writeFileSync(summary.artifacts.runDetails, renderRunDetails(summary), 'utf8');
  }

  process.stdout.write(`${JSON.stringify(buildStdoutPayload(summary), null, 2)}\n`);
  process.exit(parsed.error ? 1 : 0);
}

main();
