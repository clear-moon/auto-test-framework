"""Demo 业务线条目服务：封装列表、详情、创建、导出的业务流程与响应解析。"""

from __future__ import annotations

from lib.http_transport import ApiHttpResponse
from tests.biz.demo.api.clients.demo_client import DemoClient
from tests.biz.demo.assertions.response_assertions import assert_error, assert_success
from tests.biz.demo.models.item import ExportTask, Item, ItemPage


class ItemService:
    """条目服务：用例层只调用本类，不直接发 HTTP。"""

    def __init__(self, client: DemoClient) -> None:
        self.client = client

    def list_items(
        self,
        *,
        status: str | None = None,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 10,
    ) -> ItemPage:
        """列表查询并解析为 ItemPage。"""
        resp = self.client.list_items(status=status, keyword=keyword, page=page, page_size=page_size)
        data = assert_success(resp)
        return ItemPage.model_validate(data)

    def list_items_raw(
        self,
        *,
        status: str | None = None,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 10,
    ) -> ApiHttpResponse:
        """列表查询原始响应（用于负向/错误码断言）。"""
        return self.client.list_items(status=status, keyword=keyword, page=page, page_size=page_size)

    def get_item(self, item_id: str) -> Item:
        """按 id 查询条目并解析为 Item。"""
        resp = self.client.get_item(item_id)
        data = assert_success(resp)
        return Item.model_validate(data)

    def get_item_raw(self, item_id: str) -> ApiHttpResponse:
        """按 id 查询原始响应（用于 404 等负向断言）。"""
        return self.client.get_item(item_id)

    def create_item(
        self,
        *,
        name: str,
        status: str = "draft",
        category: str = "general",
        owner: str = "demo-owner-1",
    ) -> Item:
        """创建条目并解析返回的 Item。"""
        resp = self.client.create_item(name=name, status=status, category=category, owner=owner)
        data = assert_success(resp, expected_status=201)
        return Item.model_validate(data)

    def create_item_raw(self, **kwargs) -> ApiHttpResponse:
        """创建条目原始响应（用于 400 等负向断言）。"""
        return self.client.create_item(**kwargs)

    def export_items(self, *, mode: str = "list", fmt: str = "csv") -> ExportTask:
        """发起导出并解析导出任务结果。"""
        resp = self.client.export_items(mode=mode, fmt=fmt)
        data = assert_success(resp)
        return ExportTask.model_validate(data)

    def export_items_raw(self, *, mode: str = "list", fmt: str = "csv") -> ApiHttpResponse:
        """导出原始响应（用于 400 等负向断言）。"""
        return self.client.export_items(mode=mode, fmt=fmt)


__all__ = ["ItemService", "assert_error"]
