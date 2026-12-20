# -*- coding: utf-8 -*-
"""服务端分页模型与分页辅助。"""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """分页响应公共字段；领域响应模型可继承并补充额外字段。"""

    total: int
    page: int
    per_page: int
    items: list[T]


def paginate(items: list[Any], page: int, per_page: int) -> dict[str, Any]:
    """服务端分页：每页 1~200 条，页码从 1 开始。"""
    per_page = max(1, min(200, per_page))
    page = max(1, page)
    total = len(items)
    start = (page - 1) * per_page
    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "items": items[start : start + per_page],
    }
