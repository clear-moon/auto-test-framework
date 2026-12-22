"""跑次仓测试 fixtures。"""

from __future__ import annotations

from pathlib import Path

import pytest

from lib import path as lib_path
from lib.run_warehouse import store


@pytest.fixture()
def warehouse_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """隔离 SQLite 与旁路目录。"""
    data_dir = tmp_path / "data"
    db_path = data_dir / "platform.db"
    sidecar_dir = data_dir / "sidecars"
    data_dir.mkdir(parents=True)
    sidecar_dir.mkdir(parents=True)

    monkeypatch.setattr(lib_path, "WAREHOUSE_DATA_DIR", str(data_dir))
    monkeypatch.setattr(lib_path, "WAREHOUSE_DB_PATH", str(db_path))
    monkeypatch.setattr(lib_path, "WAREHOUSE_SIDECAR_DIR", str(sidecar_dir))
    monkeypatch.setenv("AUTO_TEST_WAREHOUSE_SIDECAR_DIR", str(sidecar_dir))
    store.set_db_path(str(db_path))
    return db_path
