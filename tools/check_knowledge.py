"""文档链接与目录契约校验。

校验项：
1. 关键文档（根 README.md、AGENTS.md、docs/architecture/、apps 两级 AGENTS.md）
   中的 Markdown 相对链接必须真实存在。
2. 业务测试目录契约：`apps/api/tests/biz/<biz>/` 与 `apps/ui/tests/biz/<biz>/`
   下每个业务线目录必须存在 `testcases/`。

用法（在仓根执行）：
    python tools/check_knowledge.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# 参与死链检查的 Markdown 文件
LINK_CHECK_FILES = [
    REPO / "AGENTS.md",
    REPO / "README.md",
    REPO / "docs" / "architecture" / "README.md",
    REPO / "docs" / "architecture" / "api-architecture.md",
    REPO / "docs" / "architecture" / "ui-architecture.md",
    REPO / "apps" / "api" / "maker" / "MAKER_USAGE.md",
    REPO / "apps" / "ui" / "AGENTS.md",
    REPO / "apps" / "perf" / "README.md",
]

# 业务测试根目录与每个业务线目录必须具备的子目录
BIZ_ROOTS = [
    REPO / "apps" / "api" / "tests" / "biz",
    REPO / "apps" / "ui" / "tests" / "biz",
]
REQUIRED_BIZ_DIRS = ["testcases"]

# Markdown 行内链接：[text](target)；排除纯锚点与外部协议
_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
_EXTERNAL_PREFIXES = ("http://", "https://", "mailto:", "computer:", "file:", "#")


def check_biz_contract() -> list[str]:
    """校验业务线目录是否具备必需的子目录。"""
    issues: list[str] = []
    for biz_root in BIZ_ROOTS:
        if not biz_root.is_dir():
            issues.append(f"业务测试目录不存在: {biz_root.relative_to(REPO).as_posix()}")
            continue
        for biz_dir in sorted(biz_root.iterdir()):
            if not biz_dir.is_dir() or biz_dir.name.startswith("__"):
                continue
            for required in REQUIRED_BIZ_DIRS:
                if not (biz_dir / required).is_dir():
                    issues.append(
                        f"业务线缺少 {required}/: {biz_dir.relative_to(REPO).as_posix()}"
                    )
    return issues


def check_doc_links() -> list[str]:
    """校验关键 Markdown 文档中的相对链接是否存在。"""
    issues: list[str] = []
    for md in LINK_CHECK_FILES:
        if not md.is_file():
            issues.append(f"文档缺失: {md.relative_to(REPO).as_posix()}")
            continue
        for lineno, line in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
            for target in _LINK_RE.findall(line):
                target = target.split("#", 1)[0].strip()
                if not target or target.startswith(_EXTERNAL_PREFIXES):
                    continue
                if not (md.parent / target).resolve().exists():
                    issues.append(
                        f"死链: {md.relative_to(REPO).as_posix()}:{lineno} -> {target}"
                    )
    return issues


def main() -> int:
    """执行全部校验并汇总结果。"""
    issues = check_biz_contract() + check_doc_links()
    if issues:
        print("[FAIL] 文档链接与目录契约校验未通过:")
        for issue in issues:
            print(f"- {issue}")
        return 1
    print("[OK] 文档链接与业务目录契约校验通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
