"""Demo 业务线条目列表与筛选用例（数据驱动）。

测试目标：验证条目列表的分页、状态筛选、关键字筛选与组合筛选无结果的返回结构。
测试步骤：
1. 不传筛选条件查询列表，校验分页字段与条目字段；
2. 按状态 / 关键字筛选，校验返回项全部满足条件且总数符合预期；
3. 数据驱动遍历 data/items.py 中的 LIST_FILTER_CASES；
4. 组合条件无命中时，返回空列表且 total=0。
"""

from __future__ import annotations

import pytest

from tests.biz.demo.data.items import LIST_FILTER_CASES
from tests.biz.demo.services.item_service import ItemService


@pytest.mark.smoke
def test_默认分页查询返回列表与总数(demo_client):
    """默认查询 page=1 / page_size=10，返回条目列表与总数。"""
    page = ItemService(demo_client).list_items()
    assert page.page == 1
    assert page.page_size == 10
    assert page.total >= 12
    assert len(page.items) == 10
    first = page.items[0]
    assert first.id and first.name and first.status in ("active", "archived", "draft")


def test_列表分页第二页(demo_client):
    """page_size=5 时第二页返回剩余条目，且与第一页无重叠。"""
    service = ItemService(demo_client)
    first_page = service.list_items(page=1, page_size=5)
    second_page = service.list_items(page=2, page_size=5)
    assert len(first_page.items) == 5
    assert len(second_page.items) == 5
    assert second_page.page == 2
    first_ids = {item.id for item in first_page.items}
    assert first_ids.isdisjoint({item.id for item in second_page.items})


@pytest.mark.parametrize(
    "case",
    LIST_FILTER_CASES,
    ids=[case["case_id"] for case in LIST_FILTER_CASES],
)
def test_筛选条件返回结果全部命中(demo_client, case):
    """按状态或关键字筛选，返回的每一条都必须满足条件且总数满足下限。"""
    service = ItemService(demo_client)
    page = service.list_items(
        status=case.get("status"),
        keyword=case.get("keyword"),
        page_size=50,
    )
    assert page.total >= case.get("expect_min_total", 1), f"case={case['case_id']} total={page.total}"
    assert len(page.items) == page.total
    for item in page.items:
        if case.get("expect_all_status"):
            assert item.status == case["expect_all_status"]
        if case.get("expect_keyword"):
            needle = case["expect_keyword"].lower()
            assert needle in item.name.lower() or needle in item.category.lower()


def test_关键字无命中返回空列表(demo_client):
    """关键字无命中时返回空列表、total=0。"""
    page = ItemService(demo_client).list_items(keyword="no-such-keyword-xyz")
    assert page.total == 0
    assert page.items == []


def test_状态与关键字组合筛选(demo_client):
    """同时指定状态与关键字时取交集。"""
    page = ItemService(demo_client).list_items(status="active", keyword="alpha", page_size=50)
    assert page.total >= 2
    for item in page.items:
        assert item.status == "active"
        assert "alpha" in item.name.lower()
