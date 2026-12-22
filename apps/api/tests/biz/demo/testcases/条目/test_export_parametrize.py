"""Demo 业务线导出用例（数据驱动 + 负向参数校验）。

测试目标：验证导出接口在不同 mode / format 组合下返回的任务结构，以及非法参数的 400 响应。
测试步骤：
1. 数据驱动遍历 data/items.py 中的 EXPORT_CASES，调用 POST /api/items/export；
2. 校验 task_id / status / file_name / row_count；
3. 传入非法 mode / format，期望 400 与业务 code=400。
"""

from __future__ import annotations

import pytest

from tests.biz.demo.api.clients.demo_client import DemoClient
from tests.biz.demo.assertions.response_assertions import assert_error
from tests.biz.demo.data.items import EXPORT_CASES
from tests.biz.demo.services.item_service import ItemService


@pytest.mark.smoke
@pytest.mark.parametrize(
    "case",
    EXPORT_CASES,
    ids=[case["case_id"] for case in EXPORT_CASES],
)
def test_导出任务按参数返回文件信息(demo_client, case):
    """不同导出模式与格式返回对应文件名与行数。"""
    task = ItemService(demo_client).export_items(mode=case["mode"], fmt=case["format"])
    assert task.task_id.startswith("exp-")
    assert task.status == "completed"
    assert task.mode == case["mode"]
    assert task.format == case["format"]
    assert task.file_name == case["expect_file"]
    assert task.row_count >= 12


def test_导出任务编号自增(demo_client):
    """连续两次导出返回不同的 task_id。"""
    service = ItemService(demo_client)
    first = service.export_items(mode="list", fmt="csv")
    second = service.export_items(mode="list", fmt="csv")
    assert first.task_id != second.task_id


@pytest.mark.parametrize(
    "payload,message",
    [
        ({"mode": "unknown", "format": "csv"}, "mode must be list or custom"),
        ({"mode": "list", "format": "pdf"}, "format must be csv or xlsx"),
    ],
    ids=["invalid-mode", "invalid-format"],
)
def test_导出非法参数返回400(demo_client, payload, message):
    """非法 mode / format 返回 HTTP 400 与业务 code=400。"""
    resp = ItemService(demo_client).export_items_raw(mode=payload["mode"], fmt=payload["format"])
    assert_error(resp, expected_status=400, expected_code=400, message_contains=message)


def test_未登录导出返回401():
    """不带 token 调用导出接口返回 401。"""
    resp = DemoClient().export_items()
    assert_error(resp, expected_status=401, expected_code=401, message_contains="unauthorized")
