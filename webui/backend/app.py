# -*- coding: utf-8 -*-
"""FastAPI 组装：挂载 /api/v1 路由组 + SPA 回退。

路由按资源拆到 `routers/`，业务编排在 `services/` 与领域包；本文件只保留应用级组装、
异常映射与 SPA 静态回退。
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from . import deps, engine_adapter
from .errors import DomainError, InvalidInputError, NotFoundError, StateConflictError
from .routers import (
    auth,
    email_routing,
    find,
    history,
    jobs,
    meta,
    proxy,
    records,
    settings,
    site_probes,
    uploads,
    zone_batches,
    zone_directory,
    zone_list_removals,
    zone_removals,
    zones,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """应用生命周期内启停网站拨测定时线程；未配置时不启动。"""
    started = False
    if deps.get_config_path():
        try:
            deps.get_site_probe_scheduler().start()
            started = True
        except Exception:  # noqa: BLE001 - 定时线程失败不影响 Web 服务
            logger.exception("网站拨测定时线程启动失败")
    try:
        yield
    finally:
        if started:
            deps.reset_site_probe_scheduler()


def _validation_detail(exc: RequestValidationError) -> str:
    """把 Pydantic 校验错误压成单行中文可读信息，保持 detail 为字符串。"""
    parts: list[str] = []
    for error in exc.errors()[:3]:
        loc = ".".join(
            str(part) for part in error.get("loc", ()) if part not in {"body", "query", "path"}
        )
        message = str(error.get("msg") or "格式错误")
        parts.append(f"{loc}: {message}" if loc else message)
    return "请求参数格式错误：" + "；".join(parts or ["请求体不合法"])


def create_app(frontend: str = "") -> FastAPI:
    """构建 FastAPI 应用（测试与启动共用）。"""
    app = FastAPI(title="Cloudflare DNS WebUI", lifespan=_lifespan)

    @app.exception_handler(RequestValidationError)
    async def request_validation_error_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": _validation_detail(exc)},
        )

    def _domain_error_response(status_code: int, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": exc.detail})

    @app.exception_handler(InvalidInputError)
    async def invalid_input_error_handler(
        _request: Request, exc: InvalidInputError
    ) -> JSONResponse:
        return _domain_error_response(400, exc)

    @app.exception_handler(NotFoundError)
    async def not_found_error_handler(
        _request: Request, exc: NotFoundError
    ) -> JSONResponse:
        return _domain_error_response(404, exc)

    @app.exception_handler(StateConflictError)
    async def state_conflict_error_handler(
        _request: Request, exc: StateConflictError
    ) -> JSONResponse:
        return _domain_error_response(409, exc)

    @app.exception_handler(engine_adapter.EngineError)
    async def engine_error_handler(
        _request: Request, exc: engine_adapter.EngineError
    ) -> JSONResponse:
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    app.include_router(auth.router)
    app.include_router(meta.router)
    app.include_router(proxy.router)
    app.include_router(zone_batches.router)
    app.include_router(zone_directory.router)
    app.include_router(settings.router)
    app.include_router(zone_removals.router)
    app.include_router(zone_list_removals.router)
    app.include_router(site_probes.router)
    app.include_router(zones.router)
    app.include_router(records.router)
    app.include_router(email_routing.router)
    app.include_router(find.router)
    app.include_router(jobs.router)
    app.include_router(uploads.router)
    app.include_router(history.router)

    # ---- SPA ----
    base = os.path.abspath(frontend) if frontend else ""
    if base and os.path.isdir(base):

        @app.get("/")
        def index() -> FileResponse:
            page = os.path.join(base, "index.html")
            if not os.path.exists(page):
                raise HTTPException(status_code=500, detail="前端页面缺失")
            return FileResponse(page, media_type="text/html; charset=utf-8")

        @app.get("/{path:path}")
        def spa(path: str) -> FileResponse:
            if path.startswith("api/"):
                raise HTTPException(status_code=404, detail="接口不存在")
            candidate = os.path.abspath(os.path.join(base, path))
            if candidate.startswith(base + os.sep) and os.path.isfile(candidate):
                return FileResponse(candidate)
            return FileResponse(
                os.path.join(base, "index.html"), media_type="text/html; charset=utf-8"
            )

    return app
