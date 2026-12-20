# -*- coding: utf-8 -*-
"""领域异常：服务层只表达业务失败，由应用层统一映射为 HTTP 响应。

FastAPI 仍是唯一 Web 框架；服务层与领域模块不直接依赖 FastAPI 类型或
HTTPException，便于独立测试与后续复用。
"""

from __future__ import annotations


class DomainError(Exception):
    """领域业务错误基类，detail 为面向用户的中文说明。"""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class InvalidInputError(DomainError):
    """请求内容或业务参数无效，应用层映射为 400。"""


class NotFoundError(DomainError):
    """目标资源不存在，应用层映射为 404。"""


class StateConflictError(DomainError):
    """当前状态不允许该操作，应用层映射为 409。"""
