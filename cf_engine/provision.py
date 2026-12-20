# -*- coding: utf-8 -*-
"""zone 初始化配置编排与默认记录生成。"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from .constants import PROVISION_BASIC_SECURITY, PROVISION_SPEED
from .log_bus import log_print
from .updater import CloudflareDNSUpdater


@dataclass
class ZoneProvisionOptions:
    """单个 zone 的配置选项（供 provision 编排复用）。"""

    records: list[dict] = field(default_factory=list)
    forward_email: str = ""
    ssl_mode: str = ""
    do_dns: bool = True
    do_activation: bool = True
    do_email: bool = True
    do_ssl: bool = True
    do_security: bool = True
    do_optimize: bool = True
    activation_timeout: float = 300.0
    activation_interval: float = 5.0
    on_tick: Optional[Callable[[str, float], None]] = None
    allow_multi_value: bool = False
    # 详情日志：逐条打印 DNS 记录（名/类型/内容/状态）与邮箱各步骤/所需记录。
    verbose: bool = False


def _zone_is_active(updater: CloudflareDNSUpdater, zone_id: str) -> bool:
    """查询 zone 是否已激活。

    查询失败或无状态字段时返回 True（走原逻辑，由各步骤 API 报错为准），
    避免一次查询抖动导致整站跳过。
    """
    try:
        zone = updater.get_zone(zone_id) or {}
    except Exception:  # noqa: BLE001
        return True
    status = str((zone.get("result") or {}).get("status") or "").lower()
    return status in ("", "active")


def provision_zone(
    updater: CloudflareDNSUpdater,
    zone_id: str,
    zone_name: str,
    domain: str,
    options: ZoneProvisionOptions,
) -> dict[str, str]:
    """对一个已存在的 zone 执行 DNS/激活/邮箱/SSL/安全/加速配置。

    返回状态字典(activation/record_status/email_status/ssl_status/security_status/error)。
    所有步骤均容错，单项失败不影响其它步骤。邮箱步骤要求 zone 为 active，
    未激活时记 `deferred:requires-active-zone`（待激活后重跑补配），不记 error。
    """
    result: dict[str, str] = {
        "activation": "skipped",
        "record_status": "skipped",
        "email_status": "skipped",
        "ssl_status": "skipped",
        "security_status": "skipped",
        "error": "",
    }

    if options.do_dns:
        if options.records:
            statuses: list[str] = []
            records_cache: dict = {}
            for record in options.records:
                name = str(record.get("name", "@"))
                record_type = str(record.get("type", "A"))
                content = str(record.get("content", ""))
                status, msg = updater.ensure_dns_record(
                    zone_id,
                    zone_name,
                    name,
                    record_type,
                    content,
                    proxied=bool(record.get("proxied", False)),
                    ttl=int(record.get("ttl", 1) or 1),
                    priority=record.get("priority"),
                    allow_multi=options.allow_multi_value,
                    _records_cache=records_cache,
                )
                statuses.append(f"{name}:{status}")
                if options.verbose:
                    detail = f"（{msg}）" if msg else ""
                    log_print(
                        f"      [DNS] {zone_name} {record_type} {name} -> {content} "
                        f"[{status}]{detail}"
                    )
            result["record_status"] = ";".join(statuses)
        else:
            result["record_status"] = "no-records"

    if options.do_activation:
        try:
            activated, status = updater.wait_zone_active(
                zone_id,
                timeout=options.activation_timeout,
                interval=options.activation_interval,
                on_tick=options.on_tick,
            )
            result["activation"] = "active" if activated else f"pending:{status}"
        except Exception as exc:  # noqa: BLE001
            result["activation"] = f"error:{exc}"

    if options.do_email:
        if options.forward_email:
            # Email Routing 要求 zone 为 active；pending 时硬调只会吃 403
            # (code 2009)，故先查状态，未激活则延期，待激活后重跑补配。
            if _zone_is_active(updater, zone_id):
                try:
                    status, message, records = updater.configure_email_routing(
                        zone_id, zone_name, options.forward_email
                    )
                    result["email_status"] = (
                        status if status == "ok" else f"{status}:{message}"
                    )
                    if options.verbose:
                        for item in records:
                            log_print(f"      [邮箱] {zone_name} {item}")
                        log_print(
                            f"      [邮箱] {zone_name} 结果: {status}"
                            + (f"（{message}）" if message else "")
                        )
                except Exception as exc:  # noqa: BLE001
                    result["email_status"] = f"error:{exc}"
            else:
                result["email_status"] = "deferred:requires-active-zone"
                if options.verbose:
                    log_print(
                        f"      [邮箱] {zone_name} 暂缓: zone 未激活，"
                        "待激活后由回访补配"
                    )
        else:
            result["email_status"] = "no-forward-email"

    if options.do_ssl:
        if options.ssl_mode:
            try:
                updater.update_zone_setting(zone_id, "ssl", options.ssl_mode)
                result["ssl_status"] = options.ssl_mode
            except Exception as exc:  # noqa: BLE001
                result["ssl_status"] = f"error:{exc}"
        else:
            result["ssl_status"] = "no-ssl-mode"

    if options.do_security or options.do_optimize:
        settings: dict[str, Any] = {}
        if options.do_security:
            settings.update(PROVISION_BASIC_SECURITY)
        if options.do_optimize:
            settings.update(PROVISION_SPEED)
        setting_results = updater.apply_zone_settings(zone_id, settings)
        ok = sum(1 for _s, status, _m in setting_results if status == "ok")
        errs = [f"{s}:{m}" for s, status, m in setting_results if status != "ok"]
        result["security_status"] = f"ok={ok}/{len(setting_results)}" + (
            ";errors=" + "|".join(errs) if errs else ""
        )

    return result


def build_records_for_domain(
    domain: str,
    table: dict[str, dict[str, str]],
    server_ip: str,
    proxied: bool,
    ttl: int,
) -> list[dict]:
    """按旧表格/默认 IP 生成典型记录：@ 与 www 的 A/AAAA。"""
    ip = (table.get(domain, {}) or {}).get("ip") or server_ip
    if not ip:
        return []
    record_type = "A"
    try:
        if isinstance(ipaddress.ip_address(ip), ipaddress.IPv6Address):
            record_type = "AAAA"
    except ValueError:
        record_type = "A"
    return [
        {
            "name": "@",
            "type": record_type,
            "content": ip,
            "proxied": proxied,
            "ttl": ttl,
            "priority": None,
        },
        {
            "name": "www",
            "type": record_type,
            "content": ip,
            "proxied": proxied,
            "ttl": ttl,
            "priority": None,
        },
    ]
