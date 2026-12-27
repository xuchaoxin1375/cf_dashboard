# -*- coding: utf-8 -*-
"""运行时出口代理：保存代理列表、总开关与单项开关，重建内存代理池。

配置仅驻当前进程；重启 WebUI 后回到启动参数或直连。
代理 URL 含凭据，只在服务端保存，下发给界面时脱敏。
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import requests
from pydantic import BaseModel, Field

from .. import deps, engine_adapter

PROXY_MODES = ("round-robin", "sticky", "failover")
MAX_PROXIES = 50
PROXY_TEST_URL = "https://www.cloudflare.com/cdn-cgi/trace"
PROXY_TEST_TIMEOUT = (3.0, 5.0)
PROXY_TEST_CONCURRENCY = 4
PROXY_TEST_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36"
)


class ProxyEntryInput(BaseModel):
    """代理条目：已有条目只传 id 即可保留原地址与凭据。"""

    id: Optional[str] = None
    url: Optional[str] = None
    enabled: bool = True


class ProxySettings(BaseModel):
    """运行时出口代理配置；proxies 为空表示清空列表。"""

    enabled: bool = False
    mode: str = "round-robin"
    proxies: list[ProxyEntryInput] = Field(default_factory=list)


class ProxyEntryView(BaseModel):
    id: str
    url: str
    enabled: bool


class ProxyConfigResponse(BaseModel):
    enabled: bool
    mode: str
    proxies: list[ProxyEntryView]
    count: int
    total: int
    enabled_count: int
    active: bool
    persisted: bool


class ProxyTestRequest(BaseModel):
    entries: list[ProxyEntryInput] = Field(default_factory=list)


class ProxyTestResult(BaseModel):
    index: int
    id: str = ""
    ok: bool
    elapsed_ms: int = 0
    error: str = ""


class ProxyTestResponse(BaseModel):
    results: list[ProxyTestResult] = Field(default_factory=list)
    checked_at: str


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _classify_proxy_test_error(exc: BaseException) -> str:
    """把测试异常收敛为固定摘要，避免回显代理地址、凭据或上游原文。"""
    if isinstance(exc, requests.exceptions.ProxyError):
        return "代理连接失败"
    if isinstance(exc, requests.exceptions.SSLError):
        return "TLS 握手或证书校验失败"
    if isinstance(exc, requests.exceptions.Timeout):
        return "请求超时"
    if isinstance(exc, requests.exceptions.TooManyRedirects):
        return "重定向超过上限"
    if isinstance(exc, requests.exceptions.ConnectionError):
        return "连接失败"
    if isinstance(exc, requests.exceptions.RequestException):
        return "请求失败"
    return "请求失败"


def _probe_proxy_url(
    proxy_url: str, timeout: tuple[float, float] = PROXY_TEST_TIMEOUT
) -> tuple[bool, int, str]:
    """经指定代理访问 Cloudflare 探活地址，返回 (ok, elapsed_ms, error)。"""
    started = time.monotonic()
    session = requests.Session()
    session.trust_env = False
    try:
        response = session.get(
            PROXY_TEST_URL,
            proxies={"http": proxy_url, "https": proxy_url},
            headers={
                "Accept": "*/*",
                "User-Agent": PROXY_TEST_USER_AGENT,
            },
            timeout=timeout,
            allow_redirects=True,
            verify=True,
        )
        status_code = int(response.status_code)
        response.close()
    except (KeyboardInterrupt, SystemExit):
        raise
    except BaseException as exc:  # noqa: BLE001 - 统一转换为固定错误摘要
        elapsed = max(0, int((time.monotonic() - started) * 1000))
        return False, elapsed, _classify_proxy_test_error(exc)
    finally:
        session.close()
    elapsed = max(0, int((time.monotonic() - started) * 1000))
    if status_code == 200:
        return True, elapsed, ""
    return False, elapsed, f"探活地址返回 HTTP {status_code}"


def _validate_proxy_url(text: str) -> str:
    try:
        return engine_adapter.validate_proxy_url(text)
    except ValueError as exc:
        shown = engine_adapter.sanitize_proxy_url(text)
        raise ValueError(
            "代理地址格式错误，需为 http(s)://[user:pass@]host:port，"
            f"收到: {shown}"
        ) from exc


def proxy_payload() -> dict[str, Any]:
    """返回可下发的代理配置；proxies 中 url 已脱敏，不含 userinfo。"""
    state = deps.get_proxy_config()
    with state.lock:
        entries = [
            {
                "id": entry.id,
                "url": engine_adapter.sanitize_proxy_url(entry.url),
                "enabled": bool(entry.enabled),
            }
            for entry in state.entries
        ]
        master = bool(state.enabled)
        mode = state.mode
        enabled_count = sum(1 for entry in state.entries if entry.enabled)
        pool = deps.get_proxy_pool()
        active_count = len(getattr(pool, "urls", []) or [])
    return {
        "enabled": master,
        "mode": mode,
        "proxies": entries,
        "count": active_count,
        "total": len(entries),
        "enabled_count": enabled_count,
        "active": bool(master and active_count),
        "persisted": False,
    }


def apply_proxy_settings(
    enabled: bool,
    mode: str,
    proxies: list[dict[str, Any]],
) -> dict[str, Any]:
    """保存配置并按总开关与单项开关重建代理池。

    已有条目可只传 id 保留原地址与凭据；新增条目必须带 url。
    """
    normalized_mode = (mode or "round-robin").strip().lower()
    if normalized_mode not in PROXY_MODES:
        raise ValueError(f"不支持的代理模式: {mode}")

    state = deps.get_proxy_config()
    with state.lock:
        existing = {entry.id: entry for entry in state.entries}
        new_entries: list[deps.ProxyEntry] = []
        seen_ids: set[str] = set()
        for item in proxies or []:
            item_id = str(item.get("id") or "").strip()
            raw_url = item.get("url")
            item_enabled = bool(item.get("enabled", True))
            if item_id:
                current = existing.get(item_id)
                if current is None or item_id in seen_ids:
                    raise ValueError("代理条目不存在或重复，请刷新后重试")
                seen_ids.add(item_id)
                url = current.url
                if raw_url is not None and str(raw_url).strip():
                    url = _validate_proxy_url(str(raw_url))
                new_entries.append(
                    deps.ProxyEntry(id=current.id, url=url, enabled=item_enabled)
                )
            else:
                text = str(raw_url or "").strip()
                if not text:
                    raise ValueError("新增代理必须提供地址")
                url = _validate_proxy_url(text)
                new_id = deps.new_proxy_id()
                while new_id in existing or new_id in seen_ids:
                    new_id = deps.new_proxy_id()
                seen_ids.add(new_id)
                new_entries.append(
                    deps.ProxyEntry(id=new_id, url=url, enabled=item_enabled)
                )

        # 同地址只保留一条；任一条启用即视为启用，避免重复代理占多个槽位。
        deduped: dict[str, deps.ProxyEntry] = {}
        for entry in new_entries:
            if entry.url in deduped:
                if entry.enabled:
                    deduped[entry.url].enabled = True
            else:
                deduped[entry.url] = entry
        new_entries = list(deduped.values())
        if len(new_entries) > MAX_PROXIES:
            raise ValueError(f"代理数量最多 {MAX_PROXIES} 个，收到 {len(new_entries)} 个")

        active_urls = (
            [entry.url for entry in new_entries if entry.enabled] if enabled else []
        )
        pool = (
            engine_adapter.create_proxy_pool(active_urls, mode=normalized_mode)
            if active_urls
            else None
        )
        state.enabled = bool(enabled)
        state.mode = normalized_mode
        state.entries = new_entries
        deps.set_proxy_pool(pool)

    return proxy_payload()


def test_proxy_entries(
    entries: list[dict[str, Any]],
    probe_fn: Optional[Callable[[str], tuple[bool, int, str]]] = None,
) -> dict[str, Any]:
    """测试代理可用性；只读，不保存、不写审计、不改内存代理池。"""
    if len(entries) > MAX_PROXIES:
        raise ValueError(f"代理数量最多 {MAX_PROXIES} 个")
    if not entries:
        raise ValueError("请提供要测试的代理")

    state = deps.get_proxy_config()
    with state.lock:
        existing = {entry.id: entry.url for entry in state.entries}

    results: list[Optional[dict[str, Any]]] = [None] * len(entries)
    jobs: list[tuple[int, str, str]] = []
    for index, item in enumerate(entries):
        item_id = str(item.get("id") or "").strip()
        raw_url = item.get("url")
        url_text = str(raw_url).strip() if raw_url is not None else ""
        error = ""
        url = ""
        if item_id:
            current_url = existing.get(item_id)
            if current_url is None:
                error = "代理条目不存在"
            elif url_text:
                try:
                    url = _validate_proxy_url(url_text)
                except ValueError:
                    error = "代理地址格式错误，需为 http(s)://[user:pass@]host:port"
            else:
                url = current_url
        elif url_text:
            try:
                url = _validate_proxy_url(url_text)
            except ValueError:
                error = "代理地址格式错误，需为 http(s)://[user:pass@]host:port"
        else:
            error = "缺少代理地址"
        if error:
            results[index] = {
                "index": index,
                "id": item_id,
                "ok": False,
                "elapsed_ms": 0,
                "error": error,
            }
        else:
            jobs.append((index, item_id, url))

    worker = probe_fn or _probe_proxy_url
    if jobs:
        concurrency = max(1, min(PROXY_TEST_CONCURRENCY, len(jobs)))
        with ThreadPoolExecutor(
            max_workers=concurrency, thread_name_prefix="proxy-test"
        ) as executor:
            future_map = {
                executor.submit(worker, url): (index, item_id)
                for index, item_id, url in jobs
            }
            for future, (index, item_id) in future_map.items():
                try:
                    ok, elapsed_ms, error = future.result()
                except Exception:  # noqa: BLE001 - 单条异常不阻塞其他条目
                    ok, elapsed_ms, error = False, 0, "代理测试异常"
                results[index] = {
                    "index": index,
                    "id": item_id,
                    "ok": bool(ok),
                    "elapsed_ms": max(0, int(elapsed_ms)),
                    "error": str(error)[:200] if error else "",
                }

    return {
        "results": [result for result in results if result is not None],
        "checked_at": _iso_now(),
    }
