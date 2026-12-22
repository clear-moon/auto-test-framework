"""Demo 业务线条目详情与创建用例。

测试目标：验证条目详情查询、不存在条目的 404、创建条目成功与参数校验失败。
测试步骤：
1. 取列表第一条并查询详情，校验字段一致；
2. 查询不存在的 id，期望 404 与业务 code=404；
3. 数据驱动创建不同状态/分类的条目，校验返回与再次查询结果一致；
4. 创建时缺少 name，期望 400 与业务 code=400。
"""

from __future__ import annotations

import uuid

import pytest

from tests.biz.demo.data.items import CREATE_ITEM_CASES
from tests.biz.demo.assertions.response_assertions import assert_error
from tests.biz.demo.services.item_service import ItemService


@pytest.mark.smoke
def test_查询条目详情与列表第一条一致(demo_client):
    """列表第一条的详情字段与列表返回一致。"""
    service = ItemService(demo_client)
    first = service.list_items().items[0]
    detail = service.get_item(first.id)
    assert detail.id == first.id
    assert detail.name == first.name
    assert detail.status == first.status
    assert detail.category == first.category


def test_查询不存在条目返回404(demo_client):
    """不存在的条目 id 返回 HTTP 404 与业务 code=404。"""
    resp = ItemService(demo_client).get_item_raw("item-not-exist")
    assert_error(resp, expected_status=404, expected_code=404, message_contains="item not found")


@pytest.mark.parametrize(
    "case",
    CREATE_ITEM_CASES,
    ids=[case["case_id"] for case in CREATE_ITEM_CASES],
)
def test_创建条目成功并可查询(demo_client, case):
    """按数据集创建条目：返回 201，且随后可按 id 查到相同内容。"""
    service = ItemService(demo_client)
    unique_name = f"{case['name_prefix']} {uuid.uuid4().hex[:8]}"
    created = service.create_item(
        name=unique_name,
        status=case["status"],
        category=case["category"],
    )
    assert created.id
    assert created.name == unique_name
    assert created.status == case["status"]
    assert created.category == case["category"]

    fetched = service.get_item(created.id)
    assert fetched.model_dump() == created.model_dump()


def test_创建条目缺少名称返回400(demo_client):
    """name 为空时返回 HTTP 400 与业务 code=400。"""
    resp = ItemService(demo_client).create_item_raw(name="   ")
    assert_error(resp, expected_status=400, expected_code=400, message_contains="name is required")


def test_未登录创建条目返回401():
    """不带 token 调用创建接口返回 401。"""
    from tests.biz.demo.api.clients.demo_client import DemoClient

    resp = DemoClient().create_item(name="unauthorized item")
    assert_error(resp, expected_status=401, expected_code=401, message_contains="unauthorized")
