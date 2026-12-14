# -*- coding: utf-8 -*-
"""zone 解析与短 TTL 缓存。

Cloudflare 的 zone 列表在首屏会被账号切换、域名过滤、统计多处读取；
缓存 30 秒可减少重复 API 调用，创建/删除 zone 后由调用方失效。
"""

from __future__ import annotations

import time
from threading import Lock
from typing import Any, Optional

from fastapi import HTTPException

from .. import engine_adapter

_CACHE_TTL = 30.0
_cache: dict[str, tuple[float, list[dict]]] = {}
_lock = Lock()

MAX_BATCH_CREATE = 50


def _cache_key(account: dict) -> str:
    return str(account.get("name") or account.get("email") or "unknown")


def get_zones(account: dict) -> list[dict]:
    """读取账号 zone 列表；30 秒内命中缓存，失败不缓存。"""
    key = _cache_key(account)
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit is not None and now - hit[0] < _CACHE_TTL:
            return list(hit[1])
    zones = engine_adapter.get_zones(account)
    with _lock:
        _cache[key] = (time.monotonic(), list(zones))
    return list(zones)


def invalidate(account: Optional[str] = None) -> None:
    """失效单个账号或全部 zone 缓存。"""
    with _lock:
        if account is None:
            _cache.clear()
        else:
            _cache.pop(account, None)


def resolve_zone(account: dict, zone: str) -> tuple[str, str]:
    """在账号内按域名精确匹配 zone；不存在返回 404。"""
    try:
        all_zones = get_zones(account)
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    for item in all_zones:
        if str(item.get("name", "")).lower() == zone.strip().lower():
            return str(item.get("id", "")), str(item.get("name", zone))
    raise HTTPException(status_code=404, detail=f"域名不在该账号中: {zone}")


def _zone_snapshot(zone: dict) -> dict[str, Any]:
    """提取界面需要的 zone 字段，保留 Cloudflare 分配的 nameservers。"""
    return {
        "zone_id": str(zone.get("id") or ""),
        "zone_status": str(zone.get("status") or ""),
        "nameservers": [
            str(item)
            for item in (zone.get("name_servers") or [])
            if str(item).strip()
        ],
    }


def _empty_snapshot() -> dict[str, Any]:
    return {"zone_id": "", "zone_status": "", "nameservers": []}


def batch_create_zones(
    account: dict,
    domains: list[str],
    skip_existing: bool = True,
) -> dict[str, Any]:
    """在指定账号下批量创建 zone；只建 zone，不写 DNS 记录。

    已存在的域名默认跳过；关闭 skip_existing 时记为失败。单个域名失败不会
    中断后续域名，结果按输入顺序返回，便于在页面直接展示 nameservers。
    """
    mod = engine_adapter.engine()
    account_name = str(account.get("name") or account.get("email") or "unknown")
    try:
        updater = engine_adapter.build_updater(account)
    except Exception as exc:  # noqa: BLE001 - 构造客户端失败统一映射 502
        raise engine_adapter.EngineError(f"构建账号客户端失败: {exc}") from exc
    try:
        existing = {
            str(zone.get("name") or "").lower(): zone
            for zone in updater.get_all_zones()
            if str(zone.get("name") or "").strip()
        }
    except Exception as exc:  # noqa: BLE001 - 读取失败时不做任何写入
        raise engine_adapter.EngineError(f"读取账号域名失败: {exc}") from exc

    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    created = skipped = failed = 0
    for raw in domains:
        text = str(raw or "").strip()
        if not text:
            continue
        domain = mod.get_main_domain_name_from_str(text)
        if not domain:
            failed += 1
            results.append(
                {
                    "domain": text,
                    "status": "error",
                    "message": "域名格式无效，请填写根域名，例如 example.com",
                    **_empty_snapshot(),
                }
            )
            continue
        if domain in seen:
            skipped += 1
            results.append(
                {
                    "domain": domain,
                    "status": "skipped",
                    "message": "列表内重复，已跳过",
                    **_empty_snapshot(),
                }
            )
            continue
        seen.add(domain)
        if domain in existing:
            zone = existing[domain]
            if skip_existing:
                skipped += 1
                results.append(
                    {
                        "domain": domain,
                        "status": "skipped",
                        "message": "域名已在该账号中，已跳过",
                        **_zone_snapshot(zone),
                    }
                )
            else:
                failed += 1
                results.append(
                    {
                        "domain": domain,
                        "status": "error",
                        "message": "域名已在该账号中",
                        **_zone_snapshot(zone),
                    }
                )
            continue
        try:
            response = updater.create_zone(domain)
            zone = (response or {}).get("result") or {}
            existing[domain] = zone
            created += 1
            results.append(
                {
                    "domain": domain,
                    "status": "created",
                    "message": "已创建；请在注册商把 NS 改为下方地址",
                    **_zone_snapshot(zone),
                }
            )
        except Exception as exc:  # noqa: BLE001 - 单域失败继续处理后续域名
            failed += 1
            results.append(
                {
                    "domain": domain,
                    "status": "error",
                    "message": str(exc) or "创建失败",
                    **_empty_snapshot(),
                }
            )
    if created:
        invalidate(account_name)
    return {
        "account": account_name,
        "results": results,
        "created": created,
        "skipped": skipped,
        "failed": failed,
        "total": len(results),
    }
