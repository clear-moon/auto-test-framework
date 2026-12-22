"""命名测试计划：plans/*.yaml，`python -m runner --plan <name>` 按计划跑。

计划只是把「这一轮要跑什么」从命令行记忆里落盘为 Git 资产：
文件名即计划名，字段全部映射到 runner 既有参数（paths / n / env / pytest 透传），
不引入新的执行语义。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from lib.path import BASE_DIR, PLANS_DIR

# 计划文件允许的字段；出现其余字段直接报错，避免拼写错误被静默忽略
_ALLOWED_KEYS = ("description", "env", "n", "paths", "extra")
# 必填字段
_REQUIRED_KEYS = ("paths",)


class PlanError(Exception):
    """计划缺失或格式不合法；CLI 捕获后打印原因并以退出码 2 结束。"""


@dataclass(frozen=True)
class Plan:
    """一份命名测试计划；name 为文件名去掉 .yaml。"""

    name: str
    description: str
    env: str | None
    n: int | None
    paths: tuple[str, ...]
    extra: tuple[str, ...]


def _plan_path(name: str, plans_dir: Path) -> Path:
    """把计划名解析为 yaml 文件路径；名字不允许分隔符与扩展名。"""
    if not name or "/" in name or "\\" in name or Path(name).suffix:
        raise PlanError(
            f"计划名不合法: {name!r}（应为 plans/ 下的文件名，不带 .yaml）"
        )
    return plans_dir / f"{name}.yaml"


def list_plans(plans_dir: Path | None = None) -> list[Plan]:
    """列出全部可用计划（解析失败的文件跳过，显式跑它才会报具体错误）。"""
    directory = Path(PLANS_DIR) if plans_dir is None else Path(plans_dir)
    if not directory.is_dir():
        return []
    plans: list[Plan] = []
    for path in sorted(directory.glob("*.yaml")):
        try:
            plans.append(load_plan(path.stem, plans_dir=directory))
        except PlanError:
            continue
    return plans


def load_plan(name: str, plans_dir: Path | None = None) -> Plan:
    """读取并校验一份命名计划。

    Args:
        name: 计划名（plans/ 下文件名，不含 .yaml）
        plans_dir: 计划目录；缺省用仓内约定目录（测试可注入临时目录）

    Returns:
        校验通过的 Plan

    Raises:
        PlanError: 文件不存在 / YAML 解析失败 / 字段缺失或非法
    """
    directory = Path(PLANS_DIR) if plans_dir is None else Path(plans_dir)
    path = _plan_path(name, directory)
    if not path.is_file():
        available = ", ".join(item.stem for item in sorted(directory.glob("*.yaml")))
        hint = f"可用计划: {available}" if available else "plans/ 下暂无计划文件"
        raise PlanError(f"计划不存在: {path}\n{hint}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise PlanError(f"计划 YAML 解析失败: {path}\n{exc}") from exc
    if not isinstance(raw, dict):
        raise PlanError(f"计划顶层必须是映射（键值对）: {path}")

    unknown = sorted(set(raw) - set(_ALLOWED_KEYS))
    if unknown:
        raise PlanError(f"计划含未知字段 {unknown}，允许字段: {list(_ALLOWED_KEYS)}")
    missing = [key for key in _REQUIRED_KEYS if key not in raw]
    if missing:
        raise PlanError(f"计划缺少必填字段: {missing}")

    return Plan(
        name=name,
        description=_validate_str(raw.get("description"), "description", path),
        env=_validate_str(raw.get("env"), "env", path),
        n=_validate_n(raw.get("n"), path),
        paths=_validate_paths(raw["paths"], path),
        extra=_validate_extra(raw.get("extra"), path),
    )


def _validate_str(value: Any, field: str, path: Path) -> str | None:
    """校验可选字符串字段；None / 缺省返回 None，空串视为缺省。"""
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise PlanError(f"计划字段 {field} 必须是字符串: {path}")
    return value


def _validate_n(value: Any, path: Path) -> int | None:
    """校验并行进程数 n；可省略，给定时必须是 >= 1 的整数。"""
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise PlanError(f"计划字段 n 必须是 >= 1 的整数: {path}")
    return value


def _validate_paths(value: Any, path: Path) -> tuple[str, ...]:
    """校验 paths：非空字符串列表，且每项都是存在的目录（相对 apps/api 根）。

    只收目录：与 runner 的文件发现规则一致（递归发现 test_*.py，不接受单文件）。
    """
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(item, str) and item.strip() for item in value)
    ):
        raise PlanError(f"计划字段 paths 必须是非空字符串列表: {path}")
    missing = [
        item
        for item in value
        if not (
            Path(item) if Path(item).is_absolute() else Path(BASE_DIR) / item
        ).is_dir()
    ]
    if missing:
        raise PlanError(f"计划 paths 中以下目录不存在（相对 {BASE_DIR}）: {missing}")
    return tuple(value)


def _validate_extra(value: Any, path: Path) -> tuple[str, ...]:
    """校验 extra：透传给 pytest 的额外参数，字符串列表，可省略。"""
    if value is None or value == []:
        return ()
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise PlanError(f"计划字段 extra 必须是字符串列表: {path}")
    return tuple(value)
