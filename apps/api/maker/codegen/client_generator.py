"""通过 openapi-python-client 生成 API Client。"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional

from rich.console import Console

from maker.codegen.openapi_preprocess import write_preprocessed_spec
from maker.config_loader import (
    OPENAPI_PYTHON_CLIENT_CONFIG,
    load_codegen_config,
    resolve_client_output_dir,
    resolve_spec_path,
)
from maker.config_utils import normalize_biz_names
from maker.console import emit_error, emit_success, emit_warning
from maker.results import GenerateResult


def _resolve_openapi_python_client() -> list[str]:
    """
    解析 openapi-python-client 可执行入口。

    优先同环境 CLI；找不到则回退到 `python -m openapi_python_client`。
    """
    exe = shutil.which("openapi-python-client")
    if exe:
        return [exe]
    return [sys.executable, "-m", "openapi_python_client"]


def generate_clients_for_bizs(
    biz_names: Optional[List[str]] = None,
    *,
    console: Optional[Console] = None,
    auto_sanitize_done: bool = False,
) -> GenerateResult:
    """
    为指定业务线生成 openapi-python-client 客户端。

    Args:
        biz_names: 业务线名列表；None 表示配置中全部业务线。
        console: Rich Console。
        auto_sanitize_done: 调用方是否已完成清洗（仅用于日志提示）。

    Returns:
        GenerateResult: 成功/失败业务线列表。
    """
    console = console or Console()
    config = load_codegen_config()
    bizs = config.get("bizs", {}) or {}

    if biz_names is None:
        targets = list(bizs.keys())
    else:
        targets, invalid = normalize_biz_names(biz_names, bizs)
        for name in invalid:
            emit_error(console, f"未知业务线: {name}")
        if invalid and not targets:
            return GenerateResult(success=[], failed=list(invalid))

    cli = _resolve_openapi_python_client()
    success: list[str] = []
    failed: list[str] = []

    for name in targets:
        data = bizs.get(name) or {}
        spec_path = data.get("spec_path")
        output_dir = data.get("client_output_dir")
        if not spec_path or not output_dir:
            emit_error(
                console,
                f"业务线 '{name}' 缺少 generate-client 必需配置: spec_path / client_output_dir",
            )
            failed.append(name)
            continue

        spec = resolve_spec_path(spec_path)
        out = resolve_client_output_dir(output_dir)
        if not spec.exists():
            emit_error(console, f"业务线 '{name}' 的 spec_path 不存在: {spec}")
            failed.append(name)
            continue

        out.parent.mkdir(parents=True, exist_ok=True)
        console.print(f"[cyan]生成 Client: {name}[/cyan] → {out}")
        if not auto_sanitize_done:
            emit_warning(console, f"业务线 '{name}' 建议先 sanitize 再 generate-client")

        with tempfile.TemporaryDirectory(prefix=f"opc_{name}_") as tmp:
            preprocessed = Path(tmp) / f"{name}.openapi.preprocessed.json"
            try:
                change_count = write_preprocessed_spec(spec, preprocessed)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                emit_error(console, f"业务线 '{name}' OpenAPI 预处理失败: {exc}")
                failed.append(name)
                continue

            if change_count:
                console.print(
                    f"[yellow]预处理 OpenAPI：剥离/缩短 {change_count} 处过长 enum/schema 名[/yellow]"
                )

            cmd = [
                *cli,
                "generate",
                "--path",
                str(preprocessed),
                "--output-path",
                str(out),
                "--meta",
                "none",
                "--overwrite",
            ]
            if OPENAPI_PYTHON_CLIENT_CONFIG.exists():
                cmd.extend(["--config", str(OPENAPI_PYTHON_CLIENT_CONFIG)])

            try:
                completed = subprocess.run(cmd, check=False, capture_output=True, text=True)
            except OSError as exc:
                emit_error(console, f"业务线 '{name}' 启动 openapi-python-client 失败: {exc}")
                failed.append(name)
                continue

        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            emit_error(console, f"业务线 '{name}' Client 生成失败 (exit={completed.returncode})")
            if detail:
                console.print(detail)
            failed.append(name)
            continue

        init_file = out / "__init__.py"
        if not init_file.exists():
            init_file.write_text('"""OpenAPI 生成的 API Client（禁止手改）。"""\n', encoding="utf-8")

        emit_success(console, f"业务线 '{name}' Client 生成成功: {out}")
        if completed.stdout.strip():
            console.print(completed.stdout.strip())
        success.append(name)

    return GenerateResult(success=success, failed=failed)
