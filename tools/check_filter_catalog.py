"""UI 筛选项 catalog 守卫：filters.json 纯字段，且能被 UI profile 读到。

只服务 `apps/ui/tests/shared/filter-matrix/catalog/`，不扫描 API 用例。

检查项：
    1. filters.json 禁止出现 api 块（错误）
    2. 每个 catalog 库都能被 UI 侧某个库身份读到（警告）

用法（在仓根执行）：
    apps/api/.venv/Scripts/python.exe tools/check_filter_catalog.py

退出码 0 表示无错误；有错误时返回 1。警告不影响退出码。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CATALOG_ROOT = (
    REPO / "apps" / "ui" / "tests" / "shared" / "filter-matrix" / "catalog"
)
UI_PROFILES = REPO / "apps" / "ui" / "tests" / "biz"
MIRRORED = "mirrorOf"


def _library_dirs() -> dict[str, Path]:
    """列出全部 catalog 库目录。"""
    return {
        path.parent.name: path.parent
        for path in sorted(CATALOG_ROOT.glob("*/library.json"))
    }


def _read_json(path: Path) -> dict:
    """读 JSON 文件，缺失时返回空字典。"""
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _filters_path(library_dir: Path) -> Path:
    """定位单库生效的 filters.json：镜像库读源库（只跳一层）。"""
    mirror = _read_json(library_dir / "library.json").get(MIRRORED)
    if isinstance(mirror, str) and mirror:
        return CATALOG_ROOT / mirror / "filters.json"
    return library_dir / "filters.json"


def find_api_blocks(library: str, library_dir: Path) -> list[str]:
    """找出 filters.json 中残留的 api 块。"""
    data = _read_json(_filters_path(library_dir))
    hits: list[str] = []
    for field in data.get("fields", []):
        field_id = field.get("fieldId", "?")
        if "api" in field:
            hits.append(f"{library}.{field_id}")
    return hits


def ui_library_ids() -> set[str]:
    """收集 UI 侧库身份 id。"""
    ids: set[str] = set()
    if not UI_PROFILES.is_dir():
        return ids
    for path in UI_PROFILES.rglob("profiles/*.ts"):
        text = path.read_text(encoding="utf-8")
        ids.update(re.findall(r"\bid:\s*['\"]([^'\"]+)['\"]", text))
    return ids


def main() -> int:
    """执行全部检查并打印结论。"""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]

    errors: list[str] = []
    warnings: list[str] = []

    lib_dirs = _library_dirs()

    api_hits = 0
    for library, path in lib_dirs.items():
        for hit in find_api_blocks(library, path):
            api_hits += 1
            errors.append(f"filters.json 仍含 api 块：{hit}")

    ui_ids = ui_library_ids()
    for library in sorted(lib_dirs):
        if ui_ids and library not in ui_ids:
            warnings.append(f"UI 侧未见库身份：{library}")

    for line in errors:
        print(f"[错误] {line}")
    for line in warnings:
        print(f"[警告] {line}")
    print(
        f"库 {len(lib_dirs)} 个 | api 块 {api_hits} 处"
        f" | 错误 {len(errors)} 条 | 警告 {len(warnings)} 条"
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
