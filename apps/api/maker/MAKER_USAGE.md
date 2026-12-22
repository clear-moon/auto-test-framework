# OpenAPI Client 生成工具使用指南

本工具（推荐 `python -m maker.run`，兼容 `python maker/run.py`）用于清洗本地 OpenAPI JSON 并生成 API Client。
OpenAPI 规格由使用者通过外部文档平台导出后，放到 `spec_path` 指定位置（`maker/specs/` 默认不入库）。

本文档为 Maker **命令与工作流 SSOT**；项目分层与请求链见 [docs/PROJECT_ARCHITECTURE.md](../docs/PROJECT_ARCHITECTURE.md)。

## 核心技术栈

1. **Typer**：CLI 子命令与参数解析
2. **InquirerPy**：交互式多选项目
3. **Rich**：彩色终端输出
4. **openapi-python-client**：生成 `client_output_dir`（如 `tests/biz/<biz>/api/generated`）

---

## 完整工作流

```text
OpenAPI 平台导出
        │
        ▼
apps/api/maker/specs/<biz>/*.openapi.json   ← 仓库根相对 spec_path（codegen_config.yaml；不入库）
        │
        ▼
maker.run sanitize（可选；generate-client 默认自动清洗）
        │
        ▼
maker.run generate-client -b <biz>
        │
        ▼
tests/biz/<biz>/api/generated/ 或 generated/   ← client_output_dir（禁止手改）
        │
        ▼
人工补齐: services/ + api/clients/ + api/transport/ + testcases/
```

唯一配置文件：`maker/codegen/codegen_config.yaml`（每个业务线需 `spec_path`、`client_output_dir` 等）。

生成后由 `services/` → `api/clients/`（或 `client/`）→ `transport` 调用；用例层禁止直连 `generated/`。

---

## 使用指南

### 1. 环境准备

```bash
uv sync
```

### 2. 交互模式（推荐）

```bash
python -m maker.run
```

操作：方向键移动、`Space` 多选、`Enter` 确认。默认执行 `generate-client`（自动清洗 + 生成）。

### 3. 命令行模式

#### 3.0 `validate` 命令

校验 `codegen_config.yaml` 配置完整性（必需字段 `spec_path`、`client_output_dir`，及 `spec_path` 文件是否存在）：

```bash
python -m maker.run validate
```

存在 ERROR 时返回退出码 `1`。

#### 3.1 `generate-client` 命令

根据本地 OpenAPI JSON 生成 API Client。默认在生成前自动清洗。

```bash
python -m maker.run generate-client -b demo
python -m maker.run generate-client --all
python -m maker.run generate-client -b demo --no-auto-sanitize
```

输出目录由 `codegen_config.yaml` 的 `client_output_dir` 指定（如 `tests/biz/demo/api/generated`）。**禁止手改生成物**。

#### 3.2 `sanitize` 命令

仅清洗本地 OpenAPI JSON，不生成代码：

```bash
python -m maker.run sanitize -b demo
python -m maker.run sanitize --all
```

---

## 全局选项

| 选项 | 适用命令 | 说明 |
|------|----------|------|
| `--auto-sanitize` / `--no-auto-sanitize` | `generate-client` / 无参默认 | 生成前自动清洗（**默认开启**） |

**默认行为（fail-fast）**：

- 各子命令开始前自动校验 codegen 配置，ERROR 即退出
- `generate-client` 在清洗或生成失败时返回退出码 `1`

---

## 规范与原则

### Tag 与导出

导出 OpenAPI 时建议不要勾选「目录名作为标签」。OpenAPI 的 `tags` 是文档分类信息，不应直接承担代码唯一归属。

Codegen 保护：仅单个安全英文 tag 可作为生成目录；多 tag、中文 tag、空 tag 或不适合作为 Python 包名的 tag，会回退到 `operationId` 前缀分组。

### OpenAPI 清洗

部分 OpenAPI 含 Go 风格 enum（如 `pending:待处理`）或超长 enum / 重复 title。`generate-client` 默认在生成前自动清洗（`--auto-sanitize`）；也可单独执行 `sanitize -b <biz>`。

### 多前置 URL

**一前置 URL 一 `biz_key`**。一份文档若对应多个独立服务地址，应拆为多个业务线配置，各自独立 `spec_path`、`client_output_dir` 与 `api_base_url`。禁止用 `service_mapping` 在单项目内按 path 路由多 URL。

### 最佳实践

1. **不要手改生成物**：变更应来自 OpenAPI 再重新 `generate-client`。
2. **生成物不入库**：`tests/biz/*/api/generated/` 已加入 `.gitignore`。
3. **生成后人工补齐**：`services/`、`api/clients/`、`testcases/` 等不会由 maker 创建。

---

## 项目名大小写

CLI 项目名（`-b` / `-p`）**大小写不敏感**，例如 `-b DEMO` 与 `-b demo` 等价。

---

## 查看帮助

```bash
python -m maker.run --help
python -m maker.run generate-client --help
python -m maker.run validate --help
```

相关：

- [docs/PROJECT_ARCHITECTURE.md](../docs/PROJECT_ARCHITECTURE.md) — 分层与请求链
