"""把跑次 id 写进 allure-results，供归档按文件确定归属。"""

from __future__ import annotations

import os
from pathlib import Path

RUN_ID_FILENAME = ".run_id"
ENV_PROP_FILENAME = "environment.properties"
ENV_PROP_KEY = "run.id"


def results_dir(explicit: Path | str | None = None) -> Path:
    """解析当前 allure-results 目录。

    优先 ``explicit``，其次环境变量 ``AUTO_TEST_ALLURE_RESULTS_DIR``，
    最后才用 ``lib.path.ALLURE_RESULTS_DIR``。测试与并行跑次靠前两者隔离。
    """
    if explicit is not None:
        return Path(explicit)
    override = (os.environ.get("AUTO_TEST_ALLURE_RESULTS_DIR") or "").strip()
    if override:
        return Path(override)
    from lib.path import ALLURE_RESULTS_DIR

    return Path(ALLURE_RESULTS_DIR)


def write_run_id(run_id: str, dest: Path | str | None = None) -> Path:
    """把 run_id 写入 ``.run_id``，并 upsert 到 ``environment.properties``。

    参数：
        run_id: 跑次仓 id。
        dest: 结果目录；缺省走 ``results_dir()``。
    返回：
        ``.run_id`` 路径。
    """
    rid = (run_id or "").strip()
    if not rid:
        raise ValueError("run_id 不能为空")
    directory = results_dir(dest)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = directory / RUN_ID_FILENAME
    stamp.write_text(rid + "\n", encoding="utf-8")
    _upsert_env_property(directory / ENV_PROP_FILENAME, ENV_PROP_KEY, rid)
    return stamp


def read_run_id(dest: Path | str | None = None) -> str | None:
    """从 ``.run_id`` 或 ``environment.properties`` 的 ``run.id`` 读取跑次 id。"""
    directory = results_dir(dest)
    stamp = directory / RUN_ID_FILENAME
    if stamp.is_file():
        try:
            text = stamp.read_text(encoding="utf-8").strip()
        except OSError:
            text = ""
        if text:
            return text.splitlines()[0].strip() or None
    env_path = directory / ENV_PROP_FILENAME
    if not env_path.is_file():
        return None
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    prefix = ENV_PROP_KEY + "="
    for line in lines:
        if line.startswith(prefix):
            value = line.split("=", 1)[1].strip()
            if value:
                return value
    return None


def _upsert_env_property(path: Path, key: str, value: str) -> None:
    """在 properties 文件中写入或覆盖指定键，保留其它行。"""
    prefix = key + "="
    lines: list[str] = []
    if path.is_file():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
    lines = [line for line in lines if not line.startswith(prefix)]
    lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
