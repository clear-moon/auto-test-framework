"""项目 Agent skills 镜像同步工具。

`.agents/skills` 是唯一可编辑源，`.claude/skills` 是生成镜像。
默认执行只读校验；使用 `--write` 时完整重建镜像目录。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import tempfile
import uuid
from pathlib import Path


_REPO_ROOT = Path(__file__).resolve().parents[1]
_SOURCE_DIR = _REPO_ROOT / ".agents" / "skills"
_TARGET_DIR = _REPO_ROOT / ".claude" / "skills"


class SkillMirrorError(RuntimeError):
    """技能镜像路径或文件状态异常。"""


def _is_link_like(path: Path) -> bool:
    """判断路径是否为符号链接或 Windows junction。"""
    return path.is_symlink() or bool(getattr(path, "is_junction", lambda: False)())


def _assert_managed_directory(path: Path, expected: Path) -> None:
    """校验目录位于仓库内且指向预期管理路径。"""
    resolved = path.resolve()
    expected_resolved = expected.resolve()
    if resolved != expected_resolved:
        raise SkillMirrorError(f"管理路径异常: {resolved} != {expected_resolved}")
    if resolved == _REPO_ROOT or _REPO_ROOT not in resolved.parents:
        raise SkillMirrorError(f"拒绝操作仓库外路径: {resolved}")
    if os.path.lexists(path) and _is_link_like(path):
        raise SkillMirrorError(f"拒绝操作链接目录: {path}")


def _snapshot(root: Path) -> tuple[set[str], dict[str, str]]:
    """收集目录快照，返回相对目录集合和文件哈希映射。"""
    if not root.is_dir():
        raise SkillMirrorError(f"技能目录不存在: {root}")

    directories: set[str] = set()
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if _is_link_like(path):
            raise SkillMirrorError(f"技能目录不允许包含链接: {path}")
        relative = path.relative_to(root).as_posix()
        if path.is_dir():
            directories.add(relative)
        elif path.is_file():
            files[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            raise SkillMirrorError(f"不支持的文件类型: {path}")
    return directories, files


def _diff(source: Path, target: Path) -> list[str]:
    """比较源目录与镜像目录，返回差异说明。"""
    source_dirs, source_files = _snapshot(source)
    target_dirs, target_files = _snapshot(target)
    issues: list[str] = []

    only_source_dirs = sorted(source_dirs - target_dirs)
    only_target_dirs = sorted(target_dirs - source_dirs)
    if only_source_dirs:
        issues.append(f"仅源目录存在: {', '.join(only_source_dirs)}")
    if only_target_dirs:
        issues.append(f"仅镜像存在: {', '.join(only_target_dirs)}")

    only_source_files = sorted(source_files.keys() - target_files.keys())
    only_target_files = sorted(target_files.keys() - source_files.keys())
    if only_source_files:
        issues.append(f"仅源文件存在: {', '.join(only_source_files)}")
    if only_target_files:
        issues.append(f"仅镜像存在: {', '.join(only_target_files)}")

    changed_files = sorted(path for path in source_files.keys() & target_files.keys() if source_files[path] != target_files[path])
    if changed_files:
        issues.append(f"内容不一致: {', '.join(changed_files)}")

    return issues


def _write_mirror(source: Path, target: Path) -> None:
    """以源目录完整重建镜像目录。"""
    target.parent.mkdir(parents=True, exist_ok=True)
    staging_root = Path(tempfile.mkdtemp(prefix=".skills-mirror-", dir=target.parent))
    staged_target = staging_root / "skills"
    backup = target.with_name(f".skills-backup-{uuid.uuid4().hex}")
    moved_target = False

    try:
        shutil.copytree(source, staged_target)
        if os.path.lexists(target):
            target.rename(backup)
            moved_target = True
        staged_target.rename(target)
        if moved_target:
            shutil.rmtree(backup)
    except Exception:
        if moved_target and not os.path.lexists(target) and os.path.lexists(backup):
            backup.rename(target)
        raise
    finally:
        shutil.rmtree(staging_root, ignore_errors=True)


def _parse_args() -> argparse.Namespace:
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(description="同步项目 Agent skills 镜像")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="只校验镜像一致性（默认）")
    mode.add_argument("--write", action="store_true", help="按源目录重建镜像")
    return parser.parse_args()


def main() -> int:
    """执行镜像校验或同步。"""
    args = _parse_args()
    try:
        _assert_managed_directory(_SOURCE_DIR, _SOURCE_DIR)
        _assert_managed_directory(_TARGET_DIR, _TARGET_DIR)
        if args.write:
            _write_mirror(_SOURCE_DIR, _TARGET_DIR)

        issues = _diff(_SOURCE_DIR, _TARGET_DIR)
        if issues:
            print("[FAIL] Agent skills 镜像不一致:")
            for issue in issues:
                print(f"- {issue}")
            print("请运行: python tools/sync_skills.py --write")
            return 1

        _, files = _snapshot(_SOURCE_DIR)
        action = "同步" if args.write else "校验"
        print(f"[OK] Agent skills {action}完成，{len(files)} 个文件一致。")
        return 0
    except SkillMirrorError as exc:
        print(f"[ERROR] {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
