"""Demo 业务线数据模型（Pydantic）。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class UserProfile(BaseModel):
    """登录响应中的用户信息。"""

    id: int
    username: str
    display_name: str
    role: str


class LoginData(BaseModel):
    """登录响应 data 段。"""

    access_token: str
    token_type: str = "Bearer"
    user: UserProfile


class Item(BaseModel):
    """业务条目。"""

    id: str
    name: str
    status: Literal["active", "archived", "draft"]
    category: str
    owner: str


class ItemPage(BaseModel):
    """条目列表分页结构。"""

    items: list[Item] = Field(default_factory=list)
    total: int
    page: int
    page_size: int


class ExportTask(BaseModel):
    """导出任务结果。"""

    task_id: str
    status: str
    mode: str
    format: str
    file_name: str
    row_count: int
