# -*- coding: utf-8 -*-
"""浏览器验收共享 mock 状态、固定样本与 API 路由。"""

from __future__ import annotations

import copy
import csv
import io
import json
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

from . import fixtures_data as data


def build_fixtures() -> SimpleNamespace:
    ACCOUNTS = copy.deepcopy(data.ACCOUNTS)
    ZONES = copy.deepcopy(data.ZONES)
    RECORDS = copy.deepcopy(data.RECORDS)
    JOB = copy.deepcopy(data.JOB)
    PREVIEW_JOB = copy.deepcopy(data.PREVIEW_JOB)
    PREVIEW_RESULTS = copy.deepcopy(data.PREVIEW_RESULTS)
    HISTORY = copy.deepcopy(data.HISTORY)
    AUDIT = copy.deepcopy(data.AUDIT)
    META = copy.deepcopy(data.META)
    EMAIL_ADDRESSES = copy.deepcopy(data.EMAIL_ADDRESSES)
    EMAIL_STATUS = copy.deepcopy(data.EMAIL_STATUS)
    DETAIL_CSV_FIELDNAMES = list(data.DETAIL_CSV_FIELDNAMES)
    OFFLINE_EMAIL_NOTE = data.OFFLINE_EMAIL_NOTE
    DETAIL_EXPORTED_AT = data.DETAIL_EXPORTED_AT
    errors: list[str] = []
    expected_resource_errors = {"remaining": 0}
    email_addresses = [copy.deepcopy(item) for item in EMAIL_ADDRESSES]
    email_status = copy.deepcopy(EMAIL_STATUS)
    email_control = {
        "account_email": "",
        "auto_verify_account_email": False,
        "fail_settings_remaining": 0,
        "fail_disable_remaining": 0,
        "rule_seq": 100,
        "requests": [],
    }
    data_requests: list[tuple[str, str]] = []
    hold_paths: set[str] = set()
    held_routes: dict[str, list] = {}

    def release_held(path: str, body: dict) -> None:
        """放行被挂起的路由并返回固定 JSON，用于验证加载中界面。"""
        hold_paths.discard(path)
        for held in held_routes.pop(path, []):
            held.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(body),
            )

    job_posts: list[dict] = []
    extra_jobs: list[dict] = []
    record_posts: list[dict] = []
    bulk_update_posts: list[dict] = []
    find_batch_posts: list[dict] = []
    find_batch_preview_posts: list[str] = []
    find_batch_continue_posts: list[int] = []
    find_batch_cancel_posts: list[int] = []
    find_batch_state = {
        "scenario": "normal",
        "next_scenario": "normal",
        "polls": 0,
        "domains": ["example.com"],
        "duplicate_total": 0,
        "invalid_total": 0,
        "stop_on_first": True,
        "continued": False,
        "scan_id": "fb-9001",
    }
    records_failures = {"remaining": 0}
    records_state = {
        "mode": "default",
        "selection_requests": [],
        "selection_fail_remaining": 0,
        "rows_by_mode": {
            "limit": [
                {
                    "id": f"lim-{i:04d}",
                    "type": "A",
                    "name": f"limit-{i:03d}.example.com",
                    "content": f"198.51.100.{i % 250}",
                    "ttl": 1,
                    "proxied": True,
                    "comment": "",
                    "priority": None,
                }
                for i in range(201)
            ],
            "server": [
                {
                    "id": f"srv-{i:04d}",
                    "type": "A",
                    "name": f"server-{i:03d}.example.com",
                    "content": f"198.51.100.{i % 250}",
                    "ttl": 1,
                    "proxied": True,
                    "comment": "",
                    "priority": None,
                }
                for i in range(620)
            ],
        },
    }

    def filter_state_records(rows: list[dict], query: dict) -> list[dict]:
        wanted_type = (query.get("type", ["ALL"])[0] or "ALL").upper()
        keyword = (query.get("search", [""])[0] or "").strip().lower()
        proxy_want = (query.get("proxied", ["all"])[0] or "all").lower()
        result: list[dict] = []
        for row in rows:
            if wanted_type not in {"", "ALL"} and str(row.get("type", "")).upper() != wanted_type:
                continue
            if proxy_want in {"true", "1", "proxied", "on"} and not row.get("proxied"):
                continue
            if proxy_want in {"false", "0", "dns", "off"} and row.get("proxied"):
                continue
            if (
                keyword
                and keyword not in str(row.get("name", "")).lower()
                and keyword not in str(row.get("content", "")).lower()
            ):
                continue
            result.append(row)
        return result

    activation_requests: list[dict] = []
    activation_failures = {"remaining": 0}
    zone_delete_requests: list[dict] = []
    zone_delete_fail_zones: set[str] = set()
    directory_requests: list[tuple[str, str, dict]] = []
    directory_state = {
        "revision": 4,
        "sync": None,
        "counter": 0,
        "zone_map": {},
        "mode": "normal",
        "account_state": {},
    }
    directory_match_state: dict = {
        "requests": [],
        "mode": "ok",
        "response": None,
    }
    zone_directory_settings = {
        "auto_sync_enabled": False,
        "auto_sync_interval_minutes": 60,
        "sync_account_workers": 8,
        "sync_request_interval": 0.5,
        "updated_at": "",
        "get_failures": 0,
        "put_failures": 0,
        "requests": [],
    }
    meta_state = json.loads(json.dumps(META))
    proxy_state = {
        "enabled": False,
        "mode": "round-robin",
        "proxies": [],
        "count": 0,
        "total": 0,
        "enabled_count": 0,
        "active": False,
        "persisted": False,
    }
    proxy_seq = {"n": 0}

    def find_preview_body(text: str) -> dict:
        domains: list[str] = []
        seen: set[str] = set()
        duplicate_total = 0
        invalid_total = 0
        invalid_items: list[dict] = []
        source = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
        lines = source.split("\n")
        first_idx = next(
            (index for index, line in enumerate(lines) if line.strip()), None
        )
        column = -1
        if first_idx is not None:
            header = [cell.strip().lower() for cell in lines[first_idx].split(",")]
            if "domain" in header:
                column = header.index("domain")
            elif "zone" in header:
                column = header.index("zone")
        entries: list[tuple[int, str, str]] = []
        if column >= 0 and first_idx is not None:
            for offset, row in enumerate(
                lines[first_idx + 1 :], start=first_idx + 2
            ):
                if not row.strip():
                    continue
                cells = row.split(",")
                entries.append(
                    (
                        offset,
                        row,
                        cells[column] if column < len(cells) else "",
                    )
                )
        else:
            for line_no, raw_line in enumerate(lines, start=1):
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                entries.append((line_no, line, line))
        for line_no, raw_line, raw_value in entries:
            value = str(raw_value or "").strip()
            md_link = re.search(r"\((https?://[^)]+)\)", value)
            if md_link:
                value = md_link.group(1)
            value = value.strip("[]()<>\"'")
            value = re.sub(
                r"^[a-z][a-z0-9+.-]*://", "", value, flags=re.IGNORECASE
            )
            value = (
                value.split("/")[0]
                .split("?")[0]
                .split("#")[0]
                .lower()
                .strip(".")
            )
            if value.startswith("www."):
                value = value[4:]
            if value.startswith("*."):
                value = value[2:]
            if not re.fullmatch(
                r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
                r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",
                value,
            ):
                invalid_total += 1
                if len(invalid_items) < 200:
                    invalid_items.append(
                        {
                            "line": line_no,
                            "raw": raw_line[:200],
                            "reason": "缺少域名"
                            if not str(raw_value or "").strip()
                            else "域名格式无效",
                        }
                    )
                continue
            if value in seen:
                duplicate_total += 1
                continue
            seen.add(value)
            domains.append(value)
        return {
            "domains_total": len(domains),
            "duplicate_total": duplicate_total,
            "invalid_total": invalid_total,
            "invalid_items": invalid_items,
            "preview_domains": domains[:200],
            "_domains": domains[:200],
        }

    def find_hit_row(account: str, domain: str) -> dict:
        return {
            "account": account,
            "zone": domain,
            "zone_id": "z1" if domain == "example.com" else "z2",
            "status": "active",
            "elapsed_ms": 1400,
            "nameservers": ["ns1.example.com", "ns2.example.com"],
        }

    def find_domain_snapshot(
        index: int,
        domain: str,
        *,
        status: str = "pending",
        checked: int = 0,
        hits: int = 0,
        misses: int = 0,
        failed: int = 0,
        stopped_early: bool = False,
        results: list | None = None,
        errors: list | None = None,
        missed_accounts: list | None = None,
        unchecked_accounts: list | None = None,
        in_flight: list | None = None,
        accounts_total: int = 2,
    ) -> dict:
        result_rows = list(results or [])
        error_rows = list(errors or [])
        missed = list(missed_accounts or [])
        if unchecked_accounts is None:
            checked_names = (
                {row["account"] for row in result_rows}
                | set(missed)
                | {row["account"] for row in error_rows}
            )
            unchecked_accounts = [
                f"t{account_index}"
                for account_index in range(1, accounts_total + 1)
                if f"t{account_index}" not in checked_names
            ]
        return {
            "index": index,
            "domain": domain,
            "status": status,
            "stopped_early": stopped_early,
            "stop_reason": "first_hit"
            if stopped_early
            else ("cancelled" if status == "cancelled" else ""),
            "total": accounts_total,
            "checked": checked,
            "unchecked": max(0, accounts_total - checked),
            "hits": hits,
            "misses": misses,
            "failed": failed,
            "results": result_rows,
            "errors": error_rows,
            "missed_accounts": missed,
            "unchecked_accounts": list(unchecked_accounts),
            "in_flight": list(in_flight or []),
            "started_at": "2026-11-16T10:00:00+00:00"
            if status != "pending"
            else "",
            "finished_at": "2026-11-16T10:00:02+00:00"
            if status in {"done", "partial", "failed", "cancelled"}
            else "",
            "elapsed_ms": 2000 if status != "pending" else 0,
            "complete": accounts_total > 0
            and checked >= accounts_total
            and not stopped_early
            and status in {"done", "partial", "failed"},
        }

    def find_batch_body(
        status: str,
        *,
        domains: list[str] | None = None,
        domains_rows: list[dict] | None = None,
    ) -> dict:
        state = find_batch_state
        domain_names = list(domains or state["domains"] or ["example.com"])
        rows = (
            list(domains_rows)
            if domains_rows is not None
            else [
                find_domain_snapshot(index, domain)
                for index, domain in enumerate(domain_names)
            ]
        )
        accounts_total = 2
        total = len(rows) * accounts_total
        checked = sum(row["checked"] for row in rows)
        hits = sum(row["hits"] for row in rows)
        misses = sum(row["misses"] for row in rows)
        failed = sum(row["failed"] for row in rows)
        unchecked = max(0, total - checked)
        stopped_early = any(row["stopped_early"] for row in rows)
        in_flight = [
            {"domain": row["domain"], "account": account}
            for row in rows
            for account in row["in_flight"]
        ]
        events = [
            {
                "ts": "2026-11-16T10:00:00+00:00",
                "level": "info",
                "account": "",
                "domain": "",
                "message": f"开始查找 {len(rows)} 个域名 × {accounts_total} 个账号（找到第一个就停止）",
            },
            {
                "ts": "2026-11-16T10:00:01+00:00",
                "level": "success",
                "account": "t1",
                "domain": domain_names[0],
                "message": f"找到 {domain_names[0]}（active）",
            },
            {
                "ts": "2026-11-16T10:00:02+00:00",
                "level": "warning" if status == "cancelled" else "success",
                "account": "",
                "domain": "",
                "message": "查找已取消"
                if status == "cancelled"
                else "查找结束：命中 1 个域名（1 个账号）",
            },
        ]
        return {
            "scan_id": state.get("scan_id", "fb-9001"),
            "status": status,
            "stop_on_first": bool(state.get("stop_on_first", True)),
            "stopped_early": stopped_early,
            "stop_reason": "cancelled"
            if status == "cancelled"
            else ("first_hit" if stopped_early else ""),
            "domains_total": len(rows),
            "domains_completed": sum(
                1
                for row in rows
                if row["status"] in {"done", "partial", "failed", "cancelled"}
            ),
            "accounts_total": accounts_total,
            "total": total,
            "checked": checked,
            "unchecked": unchecked,
            "hits": hits,
            "misses": misses,
            "failed": failed,
            "domains": rows,
            "events": events,
            "in_flight": in_flight,
            "duplicate_total": state.get("duplicate_total", 0),
            "invalid_total": state.get("invalid_total", 0),
            "params": {
                "speed": "eco",
                "account_workers": 2,
                "request_interval": 0.5,
                "max_retries": 5,
            },
            "can_cancel": status in {"pending", "running"},
            "can_continue": status in {"done", "partial", "failed", "cancelled"}
            and unchecked > 0,
            "started_at": "2026-11-16T10:00:00+00:00",
            "finished_at": ""
            if status in {"pending", "running", "cancelling"}
            else "2026-11-16T10:00:02+00:00",
            "elapsed_ms": 2000,
            "complete": total > 0
            and checked >= total
            and not stopped_early
            and status in {"done", "partial", "failed"},
        }

    def find_running_snapshot() -> dict:
        domains = list(find_batch_state["domains"])
        rows: list[dict] = []
        for index, domain in enumerate(domains):
            if index == 0:
                rows.append(
                    find_domain_snapshot(
                        index,
                        domain,
                        status="running",
                        checked=0,
                        in_flight=["t1"],
                    )
                )
            else:
                rows.append(
                    find_domain_snapshot(index, domain, status="pending")
                )
        return find_batch_body("running", domains=domains, domains_rows=rows)

    def find_final_snapshot() -> dict:
        domains = list(find_batch_state["domains"])
        rows: list[dict] = []
        for index, domain in enumerate(domains):
            if domain == "example.com":
                rows.append(
                    find_domain_snapshot(
                        index,
                        domain,
                        status="done",
                        checked=1,
                        hits=1,
                        missed_accounts=[],
                        stopped_early=True,
                        results=[find_hit_row("t1", domain)],
                        unchecked_accounts=["t2"],
                    )
                )
            else:
                rows.append(
                    find_domain_snapshot(
                        index,
                        domain,
                        status="done",
                        checked=2,
                        misses=2,
                        missed_accounts=["t1", "t2"],
                        unchecked_accounts=[],
                    )
                )
        return find_batch_body("done", domains=domains, domains_rows=rows)

    def find_continued_snapshot() -> dict:
        domains = list(find_batch_state["domains"])
        rows: list[dict] = []
        for index, domain in enumerate(domains):
            if domain == "example.com":
                rows.append(
                    find_domain_snapshot(
                        index,
                        domain,
                        status="done",
                        checked=2,
                        hits=1,
                        misses=1,
                        results=[find_hit_row("t1", domain)],
                        missed_accounts=["t2"],
                        unchecked_accounts=[],
                    )
                )
            else:
                rows.append(
                    find_domain_snapshot(
                        index,
                        domain,
                        status="done",
                        checked=2,
                        misses=2,
                        missed_accounts=["t1", "t2"],
                        unchecked_accounts=[],
                    )
                )
        body = find_batch_body("done", domains=domains, domains_rows=rows)
        body["stop_on_first"] = False
        body["complete"] = True
        return body

    def find_cancelled_snapshot() -> dict:
        domains = list(find_batch_state["domains"])
        rows: list[dict] = []
        for index, domain in enumerate(domains):
            if index == 0:
                rows.append(
                    find_domain_snapshot(
                        index,
                        domain,
                        status="cancelled",
                        checked=1,
                        misses=1,
                        missed_accounts=["t1"],
                        unchecked_accounts=["t2"],
                    )
                )
            else:
                rows.append(
                    find_domain_snapshot(
                        index,
                        domain,
                        status="cancelled",
                        checked=0,
                        unchecked_accounts=["t1", "t2"],
                    )
                )
        return find_batch_body("cancelled", domains=domains, domains_rows=rows)

    zone_batch_state = {
        "seq": 0,
        "tasks": {},
        "scenario": "normal",
        "missing": set(),
        "actions": [],
    }
    moved_state = {
        "seq": 0,
        "tasks": {},
        "missing": set(),
        "actions": [],
        "confirm_payloads": [],
        "cancels": [],
        "scenario": "normal",
    }
    list_state = {
        "seq": 0,
        "tasks": {},
        "missing": set(),
        "actions": [],
        "confirm_payloads": [],
        "cancels": [],
        "previews": [],
    }

    def zb_iso(offset: float = 0.0) -> str:
        return (datetime.now(timezone.utc) + timedelta(seconds=offset)).isoformat(
            timespec="milliseconds"
        )

    def zb_item(index: int, domain: str, **patch) -> dict:
        item = {
            "index": index,
            "domain": domain,
            "status": "queued",
            "message": "",
            "zone_id": "",
            "zone_status": "",
            "nameservers": [],
            "retryable": False,
            "error_kind": "",
            "attempts": 0,
            "retry_delay": 0.0,
            "retry_until": "",
            "retry_kind": "",
            "started_at": "",
            "finished_at": "",
            "elapsed_ms": 0,
        }
        item.update(patch)
        return item

    def zb_event(task: dict, level: str, message: str, domain: str = "") -> None:
        task["events"].append(
            {"ts": zb_iso(), "level": level, "domain": domain, "message": message}
        )

    def zb_counts(items: list[dict]) -> dict:
        return {
            "created": sum(1 for it in items if it["status"] == "created"),
            "skipped": sum(1 for it in items if it["status"] == "skipped"),
            "failed": sum(1 for it in items if it["status"] == "error"),
            "cancelled": sum(1 for it in items if it["status"] == "cancelled"),
            "queued": sum(1 for it in items if it["status"] == "queued"),
            "retrying": sum(1 for it in items if it["status"] == "retrying"),
            "retryable_failed": sum(
                1 for it in items if it["status"] == "error" and it["retryable"]
            ),
            "processed": sum(
                1
                for it in items
                if it["status"] in {"created", "skipped", "error", "cancelled"}
            ),
        }

    def zb_assign_zone(item: dict, *, create: bool = False) -> None:
        domain = item["domain"]
        zone = next((z for z in ZONES["items"] if z["name"] == domain), None)
        if zone is None and create:
            zone = {
                "name": domain,
                "status": "pending",
                "id": f"z{len(ZONES['items']) + 1}",
                "name_servers": [f"ns1.{domain}", f"ns2.{domain}"],
            }
            ZONES["items"].append(zone)
            ZONES["total"] = len(ZONES["items"])
        if zone is not None:
            item["zone_id"] = zone["id"]
            item["zone_status"] = zone["status"]
            item["nameservers"] = list(zone.get("name_servers") or [])

    def zb_snapshot(task: dict) -> dict:
        items = task["items"]
        counts = zb_counts(items)
        status = task["status"]
        terminal = status in {"done", "partial", "failed", "cancelled"}
        return {
            "batch_id": task["batch_id"],
            "account": task["account"],
            "status": status,
            "phase": task["phase"],
            "params": dict(task["params"]),
            "skip_existing": task["skip_existing"],
            "total": len(items),
            **counts,
            "in_flight": [
                it["domain"]
                for it in items
                if it["status"] in {"in_flight", "retrying"}
            ],
            "can_cancel": status in {"pending", "running"},
            "can_continue": terminal
            and any(it["status"] in {"queued", "cancelled"} for it in items),
            "can_retry": terminal
            and any(it["status"] == "error" and it["retryable"] for it in items),
            "items": [
                {**it, "nameservers": list(it["nameservers"])} for it in items
            ],
            "events": [dict(event) for event in task["events"]],
            "error": task["error"],
            "started_at": task["started_at"],
            "finished_at": task["finished_at"],
            "elapsed_ms": task["elapsed_ms"],
            "run_seq": task["run_seq"],
            "create_total": task["create_total"],
            "create_done": task["create_done"],
            "create_elapsed_ms": task["create_elapsed_ms"],
        }

    def zb_reset_item(item: dict) -> None:
        item.update(
            status="queued",
            message="",
            zone_id="",
            zone_status="",
            nameservers=[],
            retryable=False,
            error_kind="",
            attempts=0,
            retry_delay=0.0,
            retry_until="",
            retry_kind="",
            started_at="",
            finished_at="",
            elapsed_ms=0,
        )

    def zb_finish_task(task: dict, status: str, summary: str) -> None:
        counts = zb_counts(task["items"])
        task["status"] = status
        task["phase"] = "finished"
        task["finished_at"] = zb_iso()
        level = (
            "success"
            if status == "done"
            else ("error" if status == "failed" else "warning")
        )
        zb_event(task, level, summary)
        task["_last_counts"] = counts

    def zb_progress(task: dict) -> None:
        if task["status"] in {"done", "partial", "failed", "cancelled"}:
            return
        items = task["items"]
        scenario = task["_scenario"]
        if task["_cancel_requested"]:
            for it in items:
                if it["status"] == "queued":
                    it.update(
                        status="cancelled",
                        message="任务已取消，未执行",
                        started_at="",
                        finished_at=zb_iso(),
                    )
                elif it["status"] in {"in_flight", "retrying"}:
                    it.update(
                        status="cancelled",
                        message="已取消：请求未完成",
                        retryable=False,
                        retry_delay=0.0,
                        retry_until="",
                        retry_kind="",
                        finished_at=zb_iso(),
                    )
            counts = zb_counts(items)
            task["create_done"] = task["create_total"]
            zb_finish_task(
                task,
                "cancelled",
                f"任务已取消：创建 {counts['created']}，跳过 {counts['skipped']}，"
                f"失败 {counts['failed']}，已取消 {counts['cancelled']}；已创建的域名保留在账号中",
            )
            return

        if scenario == "hold":
            if task["_continued"]:
                for it in items:
                    if it["status"] == "queued":
                        zb_assign_zone(it, create=True)
                        it.update(
                            status="created",
                            message="已创建；请在注册商把 NS 改为下方地址",
                            started_at=zb_iso(),
                            finished_at=zb_iso(),
                            elapsed_ms=800,
                        )
                        zb_event(
                            task,
                            "success",
                            f"已创建（Zone {it['zone_id']}，状态 pending）",
                            it["domain"],
                        )
                counts = zb_counts(items)
                task["run_seq"] += 1
                task["elapsed_ms"] += 900
                task["create_total"] = 1
                task["create_done"] = 1
                task["create_elapsed_ms"] = 800
                zb_finish_task(
                    task,
                    "done" if counts["failed"] == 0 else "partial",
                    f"建域完成：创建 {counts['created']}，跳过 {counts['skipped']}，失败 0",
                )
                return
            if not task["_started"]:
                task["_started"] = True
                task["status"] = "running"
                task["phase"] = "creating"
                task["run_seq"] = 1
                task["started_at"] = zb_iso()
                params = task["params"]
                zb_event(
                    task,
                    "info",
                    f"开始创建 {len(items)} 个域名（并发 {params['workers']}，"
                    f"间隔 {params['interval']:g} 秒，最大重试 {params['max_retries']} 次）",
                )
                zb_event(task, "info", "正在读取账号已有域名，预判已存在项…")
                first_done = False
                for it in items:
                    if it["status"] != "queued":
                        continue
                    if not first_done:
                        first_done = True
                        zb_assign_zone(it, create=True)
                        it.update(
                            status="created",
                            message="已创建；请在注册商把 NS 改为下方地址",
                            started_at=zb_iso(),
                            finished_at=zb_iso(),
                            elapsed_ms=1100,
                        )
                        zb_event(
                            task,
                            "success",
                            f"已创建（Zone {it['zone_id']}，状态 pending）",
                            it["domain"],
                        )
                    else:
                        it.update(
                            status="retrying",
                            message="触发 Cloudflare 限流：2 秒后重试（第 1/5 次）",
                            retryable=True,
                            attempts=1,
                            retry_delay=2.0,
                            retry_until=zb_iso(2),
                            retry_kind="rate_limit",
                            started_at=zb_iso(),
                            elapsed_ms=1400,
                        )
                        zb_event(
                            task,
                            "warning",
                            "触发 Cloudflare 限流，2 秒后重试（第 1/5 次）",
                            it["domain"],
                        )
                task["create_total"] = 2
                task["create_done"] = 1
                task["create_elapsed_ms"] = 1400
                task["elapsed_ms"] = 2400
            return

        if scenario == "retry":
            if task["_retry_requested"]:
                task["_retry_requested"] = False
                for it in items:
                    if it["status"] == "queued":
                        if it["domain"].startswith("rate"):
                            zb_assign_zone(it, create=True)
                            it.update(
                                status="created",
                                message="已创建；请在注册商把 NS 改为下方地址",
                                started_at=zb_iso(),
                                finished_at=zb_iso(),
                                elapsed_ms=900,
                            )
                            zb_event(
                                task,
                                "success",
                                f"已创建（Zone {it['zone_id']}，状态 pending）",
                                it["domain"],
                            )
                        else:
                            it.update(
                                status="error",
                                message="HTTP 400, API 请求失败: invalid domain request",
                                error_kind="manual",
                                retryable=False,
                                started_at=zb_iso(),
                                finished_at=zb_iso(),
                                elapsed_ms=400,
                            )
                counts = zb_counts(items)
                task["run_seq"] += 1
                task["elapsed_ms"] = task["elapsed_ms"] + 700
                task["create_total"] = counts["created"] + counts["failed"]
                task["create_done"] = task["create_total"]
                task["create_elapsed_ms"] = 700
                status = (
                    "done"
                    if counts["failed"] == 0
                    else ("partial" if counts["created"] + counts["skipped"] > 0 else "failed")
                )
                zb_finish_task(
                    task,
                    status,
                    f"建域部分完成：创建 {counts['created']}，跳过 {counts['skipped']}，"
                    f"失败 {counts['failed']}；其中 {counts['retryable_failed']} 项可重试",
                )
                return
            if not task["_started"]:
                task["_started"] = True
                task["status"] = "running"
                task["phase"] = "creating"
                task["run_seq"] = 1
                task["started_at"] = zb_iso()
                for index, it in enumerate(items):
                    if index == 0:
                        it.update(
                            status="error",
                            message="HTTP 429: rate limit exceeded",
                            retryable=True,
                            error_kind="rate_limit",
                            attempts=5,
                            started_at=zb_iso(),
                            finished_at=zb_iso(),
                            elapsed_ms=4200,
                        )
                        zb_event(
                            task,
                            "warning",
                            "触发 Cloudflare 限流，2.0 秒后重试（第 1/5 次）",
                            it["domain"],
                        )
                    else:
                        it.update(
                            status="error",
                            message="HTTP 400, API 请求失败: invalid domain request",
                            error_kind="manual",
                            retryable=False,
                            started_at=zb_iso(),
                            finished_at=zb_iso(),
                            elapsed_ms=400,
                        )
                counts = zb_counts(items)
                task["elapsed_ms"] = 4600
                task["create_total"] = len(items)
                task["create_done"] = len(items)
                task["create_elapsed_ms"] = 4500
                zb_finish_task(
                    task,
                    "failed",
                    f"建域失败：创建 {counts['created']}，跳过 {counts['skipped']}，失败 {counts['failed']}",
                )
            return

        # normal 场景：预检并创建，直接收敛到终态供结果页断言。
        if not task["_started"]:
            task["_started"] = True
            task["status"] = "running"
            task["phase"] = "checking_existing"
            task["run_seq"] = 1
            task["started_at"] = zb_iso()
            params = task["params"]
            zb_event(
                task,
                "info",
                f"开始创建 {len(items)} 个域名（并发 {params['workers']}，"
                f"间隔 {params['interval']:g} 秒，最大重试 {params['max_retries']} 次）",
            )
            existing = {z["name"]: z for z in ZONES["items"]}
            created_count = 0
            for it in items:
                if it["status"] != "queued":
                    continue
                if it["domain"] in existing:
                    zone = existing[it["domain"]]
                    if task["skip_existing"]:
                        it.update(
                            status="skipped",
                            message="域名已在该账号中，已跳过",
                            zone_id=zone["id"],
                            zone_status=zone["status"],
                            nameservers=list(zone.get("name_servers") or []),
                            started_at="",
                            finished_at=zb_iso(),
                        )
                        zb_event(task, "info", "已存在，已跳过", it["domain"])
                    else:
                        it.update(
                            status="error",
                            message="域名已在该账号中",
                            error_kind="already_exists",
                            retryable=False,
                            zone_id=zone["id"],
                            zone_status=zone["status"],
                            nameservers=list(zone.get("name_servers") or []),
                            started_at="",
                            finished_at=zb_iso(),
                        )
                        zb_event(task, "error", "域名已在该账号中", it["domain"])
                else:
                    created_count += 1
                    zb_assign_zone(it, create=True)
                    it.update(
                        status="created",
                        message="已创建；请在注册商把 NS 改为下方地址",
                        started_at=zb_iso(),
                        finished_at=zb_iso(),
                        elapsed_ms=1100,
                    )
                    zb_event(
                        task,
                        "success",
                        f"已创建（Zone {it['zone_id']}，状态 pending）",
                        it["domain"],
                    )
            counts = zb_counts(items)
            if counts["failed"] > 0 and counts["created"] + counts["skipped"] == 0:
                status = "failed"
            elif counts["failed"] > 0:
                status = "partial"
            else:
                status = "done"
            task["elapsed_ms"] = 1400
            task["create_total"] = created_count
            task["create_done"] = created_count
            task["create_elapsed_ms"] = 1100
            summary = (
                f"建域完成：创建 {counts['created']}，跳过 {counts['skipped']}，失败 0"
                if status == "done"
                else f"建域部分完成：创建 {counts['created']}，跳过 {counts['skipped']}，失败 {counts['failed']}"
            )
            zb_finish_task(task, status, summary)

    def zb_api(method: str, path: str, request) -> tuple[int, dict]:
        prefix = "/api/v1/zones/batch-tasks"
        tail = path[len(prefix):].strip("/")
        parts = [part for part in tail.split("/") if part]
        batch_id = parts[0] if parts else ""
        action = parts[1] if len(parts) > 1 else ""
        if method == "POST" and not parts:
            payload = json.loads(request.post_data or "{}")
            scenario = zone_batch_state["scenario"]
            zone_batch_state["scenario"] = "normal"
            zone_batch_state["seq"] += 1
            batch_id = f"zb-{zone_batch_state['seq']:04d}"
            items: list[dict] = []
            seen: set[str] = set()
            for raw in payload.get("domains") or []:
                domain = str(raw).strip().lower()
                if not domain or domain in seen:
                    continue
                seen.add(domain)
                items.append(zb_item(len(items), domain))
            task = {
                "batch_id": batch_id,
                "account": str(payload.get("account") or "t1"),
                "params": {
                    "workers": int(payload.get("workers", 2)),
                    "interval": float(payload.get("interval", 0.5)),
                    "max_retries": int(payload.get("max_retries", 5)),
                },
                "skip_existing": bool(payload.get("skip_existing", True)),
                "items": items,
                "events": [],
                "status": "pending",
                "phase": "queued",
                "error": "",
                "started_at": "",
                "finished_at": "",
                "elapsed_ms": 0,
                "run_seq": 0,
                "create_total": 0,
                "create_done": 0,
                "create_elapsed_ms": 0,
                "_scenario": scenario,
                "_started": False,
                "_cancel_requested": False,
                "_retry_requested": False,
                "_continued": False,
            }
            zb_event(task, "info", f"任务已创建，共 {len(items)} 个域名")
            zone_batch_state["tasks"][batch_id] = task
            return 200, zb_snapshot(task)
        if not batch_id or batch_id in zone_batch_state["missing"]:
            return 404, {"detail": f"批量建域任务不存在: {batch_id}"}
        task = zone_batch_state["tasks"].get(batch_id)
        if task is None:
            return 404, {"detail": f"批量建域任务不存在: {batch_id}"}
        if method == "GET" and not action:
            zb_progress(task)
            return 200, zb_snapshot(task)
        if method == "POST" and action in {"cancel", "continue", "retry"}:
            zone_batch_state["actions"].append((batch_id, action))
            items = task["items"]
            if action == "cancel":
                if task["status"] not in {"pending", "running", "cancelling"}:
                    return 409, {"detail": "任务已结束，不能取消"}
                if task["status"] != "cancelling":
                    task["_cancel_requested"] = True
                    task["status"] = "cancelling"
                    task["phase"] = "cancelling"
                    zb_event(
                        task,
                        "warning",
                        "已请求取消，等待进行中的请求返回；已创建的域名会保留",
                    )
                return 200, zb_snapshot(task)
            if action == "continue":
                if task["status"] in {"pending", "running", "cancelling"}:
                    return 409, {"detail": "任务仍在运行，不能继续"}
                targets = [
                    it for it in items if it["status"] in {"queued", "cancelled"}
                ]
                if not targets:
                    return 409, {"detail": "没有未处理的域名"}
                for it in targets:
                    zb_reset_item(it)
                task.update(
                    status="pending",
                    phase="queued",
                    error="",
                    finished_at="",
                    create_total=0,
                    create_done=0,
                    create_elapsed_ms=0,
                    _cancel_requested=False,
                    _retry_requested=False,
                    _continued=True,
                    _started=True,
                )
                params = task["params"]
                zb_event(
                    task,
                    "info",
                    f"继续处理剩余 {len(targets)} 个域名（并发 {params['workers']}，"
                    f"间隔 {params['interval']:g} 秒，最大重试 {params['max_retries']} 次）",
                )
                return 200, zb_snapshot(task)
            if task["status"] in {"pending", "running", "cancelling"}:
                return 409, {"detail": "任务仍在运行，不能重试"}
            targets = [
                it
                for it in items
                if it["status"] == "error" and it["retryable"]
            ]
            if not targets:
                return 409, {"detail": "没有可重试的失败项"}
            for it in targets:
                zb_reset_item(it)
            task.update(
                status="pending",
                phase="queued",
                error="",
                finished_at="",
                create_total=0,
                create_done=0,
                create_elapsed_ms=0,
                _retry_requested=True,
                _cancel_requested=False,
            )
            params = task["params"]
            zb_event(
                task,
                "info",
                f"重试 {len(targets)} 个可重试失败项（并发 {params['workers']}，"
                f"间隔 {params['interval']:g} 秒，最大重试 {params['max_retries']} 次）",
            )
            return 200, zb_snapshot(task)
        return 404, {"detail": f"not mocked: {method} {path}"}

    def moved_item(
        index: int, account: str, zone_name: str, zone_id: str, **patch
    ) -> dict:
        item = {
            "index": index,
            "account": account,
            "zone": zone_name,
            "zone_id": zone_id,
            "zone_status": "moved",
            "status": "available",
            "message": "",
            "retryable": False,
            "error_kind": "",
            "attempts": 0,
            "retry_delay": 0.0,
            "retry_until": "",
            "retry_kind": "",
            "started_at": "",
            "finished_at": "",
            "elapsed_ms": 0,
        }
        item.update(patch)
        return item

    def moved_event(
        task: dict, level: str, message: str, account: str = "", zone_name: str = ""
    ) -> None:
        task["events"].append(
            {
                "ts": zb_iso(),
                "level": level,
                "account": account,
                "zone": zone_name,
                "message": message,
            }
        )

    def moved_account_scan(account: str, status: str = "pending", **patch) -> dict:
        row = {
            "account": account,
            "status": status,
            "zones_total": 0,
            "moved_total": 0,
            "error": "",
            "started_at": "",
            "finished_at": "",
            "elapsed_ms": 0,
        }
        row.update(patch)
        return row

    def moved_counts(items: list[dict]) -> dict:
        in_flight = [
            f"{it['account']}/{it['zone']}"
            for it in items
            if it["status"] in {"in_flight", "retrying"}
        ]
        return {
            "available": sum(1 for it in items if it["status"] == "available"),
            "queued": sum(1 for it in items if it["status"] == "queued"),
            "removed": sum(1 for it in items if it["status"] == "removed"),
            "skipped": sum(1 for it in items if it["status"] == "skipped"),
            "failed": sum(1 for it in items if it["status"] == "error"),
            "cancelled": sum(1 for it in items if it["status"] == "cancelled"),
            "retryable_failed": sum(
                1 for it in items if it["status"] == "error" and it["retryable"]
            ),
            "retrying": sum(1 for it in items if it["status"] == "retrying"),
            "in_flight": in_flight,
            "processed": sum(
                1
                for it in items
                if it["status"] in {"removed", "skipped", "error", "cancelled"}
            ),
        }

    def moved_snapshot(task: dict) -> dict:
        items = [dict(it) for it in task["items"]]
        counts = moved_counts(items)
        terminal = task["status"] in {"done", "partial", "failed", "cancelled"}
        return {
            "task_id": task["task_id"],
            "status": task["status"],
            "scope": task["scope"],
            "account": task["account"],
            "params": dict(task["params"]),
            "accounts_total": task["accounts_total"],
            "accounts_scanned": task["accounts_scanned"],
            "current_account": task["current_account"],
            "total": len(items),
            **counts,
            "can_confirm": task["status"] == "awaiting_confirm"
            and counts["available"] > 0,
            "can_cancel": task["status"]
            in {"pending", "scanning", "awaiting_confirm", "deleting"},
            "can_retry": terminal
            and any(it["status"] == "error" and it["retryable"] for it in items),
            "items": items,
            "account_scans": [dict(row) for row in task["account_scans"]],
            "account_errors": [dict(row) for row in task["account_errors"]],
            "events": [dict(row) for row in task["events"]],
            "error": task["error"],
            "started_at": task["started_at"],
            "finished_at": task["finished_at"],
            "elapsed_ms": task["elapsed_ms"],
            "run_seq": task["run_seq"],
        }

    def moved_preview(task: dict) -> None:
        if task.get("_scenario") == "stress":
            task["items"] = [
                moved_item(
                    index,
                    f"t{index % 3 + 1}",
                    f"stress-{index + 1:02d}.example.com",
                    f"zs{index + 1:02d}",
                )
                for index in range(30)
            ]
            task["status"] = "awaiting_confirm"
            task["accounts_scanned"] = task["accounts_total"]
            task["current_account"] = ""
            task["account_scans"] = [
                moved_account_scan(
                    f"t{index + 1}",
                    "done",
                    zones_total=12,
                    moved_total=10,
                    started_at=zb_iso(-1),
                    finished_at=zb_iso(),
                    elapsed_ms=400,
                )
                for index in range(3)
            ]
            task["account_errors"] = []
            task["elapsed_ms"] = 1200
            moved_event(task, "success", "扫描完成：发现 30 个待迁移域名，等待确认")
            return
        if task.get("scope") == "account":
            task["items"] = [
                moved_item(0, "t1", "moved-a.example.com", "za1"),
                moved_item(1, "t1", "flip-a.example.com", "za2"),
            ]
            task["status"] = "awaiting_confirm"
            task["accounts_scanned"] = 1
            task["current_account"] = ""
            task["account_scans"] = [
                moved_account_scan(
                    "t1",
                    "done",
                    zones_total=5,
                    moved_total=2,
                    started_at=zb_iso(-1),
                    finished_at=zb_iso(),
                    elapsed_ms=500,
                )
            ]
            task["account_errors"] = []
            task["elapsed_ms"] = 900
            moved_event(task, "success", "扫描完成：发现 2 个待迁移域名，等待确认")
            return
        task["items"] = [
            moved_item(0, "t1", "moved-a.example.com", "za1"),
            moved_item(1, "t1", "flip-a.example.com", "za2"),
            moved_item(2, "t2", "moved-b.example.net", "zb1"),
        ]
        task["status"] = "awaiting_confirm"
        task["accounts_scanned"] = 3
        task["current_account"] = ""
        task["account_scans"] = [
            moved_account_scan(
                "t1",
                "done",
                zones_total=4,
                moved_total=2,
                started_at=zb_iso(-1),
                finished_at=zb_iso(),
                elapsed_ms=420,
            ),
            moved_account_scan(
                "t2",
                "done",
                zones_total=2,
                moved_total=1,
                started_at=zb_iso(-1),
                finished_at=zb_iso(),
                elapsed_ms=380,
            ),
            moved_account_scan(
                "t3",
                "error",
                zones_total=0,
                moved_total=0,
                error="token invalid",
                started_at=zb_iso(-1),
                finished_at=zb_iso(),
                elapsed_ms=160,
            ),
        ]
        task["account_errors"] = [{"account": "t3", "error": "token invalid"}]
        task["elapsed_ms"] = 1200
        moved_event(
            task,
            "warning",
            "扫描完成：发现 3 个待迁移域名，等待确认，另有 1 个账号读取失败",
        )

    def moved_finish_first(task: dict) -> None:
        for item in task["items"]:
            if item["status"] not in {"queued", "in_flight", "retrying"}:
                continue
            if item["zone_id"] == "za1":
                item.update(
                    status="removed",
                    message="已移除",
                    finished_at=zb_iso(),
                    elapsed_ms=120,
                )
            elif item["zone_id"] == "za2":
                item.update(
                    status="skipped",
                    message="状态已变为 active，未执行删除",
                    zone_status="active",
                    finished_at=zb_iso(),
                    elapsed_ms=80,
                )
            else:
                item.update(
                    status="error",
                    message="HTTP 429: rate limit exceeded",
                    error_kind="rate_limit",
                    retryable=True,
                    attempts=1,
                    finished_at=zb_iso(),
                    elapsed_ms=200,
                )
        task["status"] = "partial"
        task["finished_at"] = zb_iso()
        task["elapsed_ms"] = 2400
        task["current_account"] = ""
        moved_event(
            task,
            "warning",
            "移除部分完成：已移除 1，跳过 1，失败 1（其中 1 项可重试），另有 1 个账号扫描失败",
        )

    def moved_finish_retry(task: dict) -> None:
        for item in task["items"]:
            if item["status"] not in {"queued", "in_flight", "retrying"}:
                continue
            item.update(
                status="removed",
                message="已移除（重试 1 次后成功）",
                attempts=1,
                retryable=False,
                error_kind="",
                finished_at=zb_iso(),
                elapsed_ms=120,
            )
        task["status"] = "partial"
        task["finished_at"] = zb_iso()
        task["elapsed_ms"] = 3000
        task["current_account"] = ""
        moved_event(
            task,
            "warning",
            "移除部分完成：已移除 2，跳过 1，失败 0（其中 0 项可重试），另有 1 个账号扫描失败",
        )

    def moved_api(method: str, path: str, request) -> tuple[int, dict]:
        prefix = "/api/v1/zones/moved-removal-tasks"
        rest = path[len(prefix) :].strip("/")
        parts = [part for part in rest.split("/") if part]
        if not parts and method == "POST":
            payload = json.loads(request.post_data or "{}")
            scope = str(payload.get("scope") or "all")
            account = str(payload.get("account") or "").strip()
            if scope not in {"account", "all"}:
                return 422, {"detail": "请求参数格式错误：scope"}
            if scope == "account" and not account:
                return 400, {"detail": "请选择目标账号"}
            moved_state["seq"] += 1
            task_id = f"zr-{moved_state['seq']:04d}"
            scenario = moved_state["scenario"]
            moved_state["scenario"] = "normal"
            accounts_total = 1 if scope == "account" else 3
            account_names = [account] if scope == "account" else ["t1", "t2", "t3"]
            task = {
                "task_id": task_id,
                "status": "scanning",
                "scope": scope,
                "account": account if scope == "account" else "",
                "params": {
                    "scan_workers": 4,
                    "workers": 4,
                    "interval": 0.5,
                    "max_retries": 5,
                },
                "accounts_total": accounts_total,
                "accounts_scanned": 0,
                "current_account": "t1",
                "items": [],
                "account_scans": [
                    moved_account_scan(name) for name in account_names
                ],
                "account_errors": [],
                "events": [],
                "error": "",
                "started_at": zb_iso(),
                "finished_at": "",
                "elapsed_ms": 300,
                "run_seq": 1,
                "_release_scan": False,
                "_release_delete": False,
                "_release_retry": False,
                "_scan_live": False,
                "_scenario": scenario,
            }
            if scope == "account":
                moved_event(task, "info", f"任务已创建，准备扫描账号 {account}")
            else:
                moved_event(task, "info", "任务已创建，准备扫描 3 个账号")
            moved_state["tasks"][task_id] = task
            moved_state["latest_id"] = task_id
            return 200, moved_snapshot(task)

        task_id = parts[0] if parts else ""
        action = parts[1] if len(parts) > 1 else ""
        if not task_id or task_id in moved_state["missing"]:
            return 404, {"detail": f"待迁移域名移除任务不存在: {task_id}"}
        task = moved_state["tasks"].get(task_id)
        if task is None:
            return 404, {"detail": f"待迁移域名移除任务不存在: {task_id}"}
        if method == "GET" and not action:
            if task["status"] == "scanning":
                if task["_release_scan"]:
                    moved_preview(task)
                elif not task["_scan_live"]:
                    task["_scan_live"] = True
                    if task["scope"] == "account":
                        task["accounts_scanned"] = 0
                        task["current_account"] = "t1"
                        task["account_scans"] = [
                            moved_account_scan(
                                "t1",
                                "scanning",
                                moved_total=2,
                                started_at=zb_iso(),
                                elapsed_ms=400,
                            )
                        ]
                        task["items"] = [
                            moved_item(
                                0, "t1", "moved-a.example.com", "za1"
                            ),
                            moved_item(
                                1, "t1", "flip-a.example.com", "za2"
                            ),
                        ]
                        moved_event(task, "info", "开始扫描账号 t1", account="t1")
                        moved_event(
                            task,
                            "success",
                            "发现待迁移域名：moved-a.example.com",
                            account="t1",
                            zone_name="moved-a.example.com",
                        )
                    else:
                        task["accounts_scanned"] = 1
                        task["current_account"] = "t3"
                        task["account_scans"] = [
                            moved_account_scan(
                                "t1",
                                "done",
                                zones_total=3,
                                moved_total=1,
                                started_at=zb_iso(-1),
                                finished_at=zb_iso(),
                                elapsed_ms=420,
                            ),
                            moved_account_scan(
                                "t2",
                                "scanning",
                                zones_total=0,
                                moved_total=0,
                                started_at=zb_iso(),
                                elapsed_ms=380,
                            ),
                            moved_account_scan(
                                "t3",
                                "scanning",
                                zones_total=0,
                                moved_total=0,
                                started_at=zb_iso(),
                                elapsed_ms=200,
                            ),
                        ]
                        task["items"] = [
                            moved_item(
                                0, "t1", "moved-a.example.com", "za1"
                            )
                        ]
                        for name in ("t1", "t2", "t3"):
                            moved_event(
                                task,
                                "info",
                                f"开始扫描账号 {name}",
                                account=name,
                            )
                        moved_event(
                            task,
                            "success",
                            "发现待迁移域名：moved-a.example.com",
                            account="t1",
                            zone_name="moved-a.example.com",
                        )
                    task["elapsed_ms"] = 800
                    moved_event(
                        task,
                        "success",
                        f"扫描完成：发现 {len(task['items'])} 个待迁移域名",
                        account="t1",
                    )
                return 200, moved_snapshot(task)
            if task["status"] == "deleting":
                if task["run_seq"] == 2 and task["_release_delete"]:
                    moved_finish_first(task)
                elif task["run_seq"] >= 3 and task["_release_retry"]:
                    moved_finish_retry(task)
                return 200, moved_snapshot(task)
            return 200, moved_snapshot(task)
        if method == "POST" and action == "confirm":
            if task["status"] != "awaiting_confirm":
                return 409, {"detail": "任务当前状态不能确认删除"}
            payload = json.loads(request.post_data or "{}")
            targets = payload.get("targets") or []
            moved_state["confirm_payloads"].append(targets)
            moved_state["actions"].append(("confirm", task_id))
            if not targets:
                return 400, {"detail": "请选择要移除的域名"}
            keys = set()
            for target in targets:
                account = str((target or {}).get("account") or "").strip()
                zone_id = str((target or {}).get("zone_id") or "").strip()
                if not account and not zone_id:
                    continue
                keys.add((account, zone_id))
            if not keys:
                return 400, {"detail": "请选择要移除的域名"}
            available = {
                (item["account"], item["zone_id"])
                for item in task["items"]
                if item["status"] == "available"
            }
            for account, zone_id in keys:
                if (account, zone_id) not in available:
                    return 400, {
                        "detail": f"目标不在本次移除列表中: {account}/{zone_id}"
                    }
            for item in task["items"]:
                if item["status"] != "available":
                    continue
                key = (item["account"], item["zone_id"])
                if key in keys:
                    item.update(status="queued", message="", started_at=zb_iso())
                else:
                    item.update(
                        status="skipped",
                        message="未选择，不删除",
                        finished_at=zb_iso(),
                    )
            first = next(
                (item for item in task["items"] if item["status"] == "queued"), None
            )
            if first is not None:
                first.update(status="in_flight", started_at=zb_iso())
            task["status"] = "deleting"
            task["run_seq"] = 2
            task["current_account"] = first["account"] if first else ""
            task["finished_at"] = ""
            task["_release_delete"] = False
            moved_event(
                task,
                "info",
                f"已确认移除 {len(keys)} 个域名，开始删除前复核状态",
            )
            return 200, moved_snapshot(task)
        if method == "POST" and action == "cancel":
            moved_state["cancels"].append(task_id)
            if task["status"] in {"done", "partial", "failed", "cancelled"}:
                return 409, {"detail": "任务已结束，不能取消"}
            now = zb_iso()
            for item in task["items"]:
                if item["status"] in {"available", "queued"}:
                    item.update(
                        status="cancelled",
                        message="任务已取消，未执行",
                        finished_at=now,
                    )
                elif item["status"] in {"in_flight", "retrying"}:
                    item.update(
                        status="cancelled",
                        message="已取消：请求未完成",
                        finished_at=now,
                    )
            for row in task["account_scans"]:
                if row["status"] in {"pending", "scanning"}:
                    row.update(status="cancelled", finished_at=now)
            task["status"] = "cancelled"
            task["finished_at"] = now
            task["current_account"] = ""
            moved_event(task, "warning", "任务已取消：未执行任何删除")
            return 200, moved_snapshot(task)
        if method == "POST" and action == "retry":
            moved_state["actions"].append(("retry", task_id))
            if task["status"] not in {"done", "partial", "failed", "cancelled"}:
                return 409, {"detail": "任务当前状态不能重试"}
            targets = [
                item
                for item in task["items"]
                if item["status"] == "error" and item["retryable"]
            ]
            if not targets:
                return 409, {"detail": "没有可重试的失败项"}
            for item in targets:
                item.update(
                    status="queued",
                    message="",
                    retryable=False,
                    error_kind="",
                    attempts=0,
                    retry_delay=0.0,
                    retry_until="",
                    retry_kind="",
                    started_at=zb_iso(),
                    finished_at="",
                    elapsed_ms=0,
                )
            targets[0]["status"] = "in_flight"
            task["run_seq"] += 1
            task["status"] = "deleting"
            task["finished_at"] = ""
            task["current_account"] = targets[0]["account"]
            task["_release_retry"] = False
            moved_event(
                task,
                "info",
                f"重试 {len(targets)} 个可重试失败项，开始删除前复核状态",
            )
            return 200, moved_snapshot(task)
        return 404, {"detail": f"not mocked: {method} {path}"}

    def list_event(
        task: dict, level: str, message: str, account: str = "", zone_name: str = ""
    ) -> None:
        task["events"].append(
            {
                "ts": zb_iso(),
                "level": level,
                "account": account,
                "zone": zone_name,
                "message": message,
            }
        )

    def list_item(
        index: int, account: str, zone_name: str, zone_id: str, **patch
    ) -> dict:
        item = moved_item(index, account, zone_name, zone_id, **patch)
        item["zone_status"] = patch.get("zone_status", "active")
        return item

    def list_account_scan(account: str, status: str = "pending", **patch) -> dict:
        row = {
            "account": account,
            "status": status,
            "zones_total": 0,
            "matched_total": 0,
            "error": "",
            "started_at": "",
            "finished_at": "",
            "elapsed_ms": 0,
        }
        row.update(patch)
        return row

    def list_snapshot(task: dict) -> dict:
        items = [dict(it) for it in task["items"]]
        counts = moved_counts(items)
        terminal = task["status"] in {"done", "partial", "failed", "cancelled"}
        return {
            "task_id": task["task_id"],
            "status": task["status"],
            "scope": task["scope"],
            "account": task["account"],
            "params": dict(task["params"]),
            "accounts_total": task["accounts_total"],
            "accounts_scanned": task["accounts_scanned"],
            "current_account": task["current_account"],
            "entries_total": task["entries_total"],
            "duplicate_total": task["duplicate_total"],
            "invalid_total": task["invalid_total"],
            "unmatched_entries_total": task["unmatched_entries_total"],
            "unmatched_entries": [dict(row) for row in task["unmatched_entries"]],
            "total": len(items),
            **counts,
            "can_confirm": task["status"] == "awaiting_confirm"
            and counts["available"] > 0,
            "can_cancel": task["status"]
            in {"pending", "scanning", "awaiting_confirm", "deleting"},
            "can_retry": terminal
            and any(it["status"] == "error" and it["retryable"] for it in items),
            "items": items,
            "account_scans": [dict(row) for row in task["account_scans"]],
            "account_errors": [dict(row) for row in task["account_errors"]],
            "events": [dict(row) for row in task["events"]],
            "error": task["error"],
            "started_at": task["started_at"],
            "finished_at": task["finished_at"],
            "elapsed_ms": task["elapsed_ms"],
            "run_seq": task["run_seq"],
        }

    def list_preview(task: dict) -> None:
        if task.get("scope") == "account":
            task["items"] = [
                list_item(0, "t1", "list-a.example.com", "za1"),
                list_item(1, "t1", "flip.example.com", "za2", zone_status="pending"),
            ]
            task["accounts_scanned"] = 1
            task["account_scans"] = [
                list_account_scan(
                    "t1",
                    "done",
                    zones_total=6,
                    matched_total=2,
                    started_at=zb_iso(-1),
                    finished_at=zb_iso(),
                    elapsed_ms=420,
                )
            ]
            task["unmatched_entries"] = [
                {"account": "t2", "zone": "two.example.net", "reason": "out_of_scope"}
            ]
            task["unmatched_entries_total"] = 1
            task["account_errors"] = []
            list_event(
                task,
                "success",
                "扫描完成：匹配到 2 个清单域名，等待确认；未匹配清单条目 1 条",
            )
        else:
            task["items"] = [
                list_item(0, "t1", "list-a.example.com", "za1"),
                list_item(1, "t1", "flip.example.com", "za2", zone_status="pending"),
                list_item(2, "t1", "rate.example.com", "zr1", zone_status="moved"),
                list_item(3, "t2", "unselected.example.org", "zu1"),
            ]
            task["accounts_scanned"] = 3
            task["account_scans"] = [
                list_account_scan(
                    "t1",
                    "done",
                    zones_total=6,
                    matched_total=3,
                    started_at=zb_iso(-1),
                    finished_at=zb_iso(),
                    elapsed_ms=420,
                ),
                list_account_scan(
                    "t2",
                    "done",
                    zones_total=4,
                    matched_total=1,
                    started_at=zb_iso(-1),
                    finished_at=zb_iso(),
                    elapsed_ms=380,
                ),
                list_account_scan(
                    "t3",
                    "error",
                    zones_total=0,
                    matched_total=0,
                    error="token invalid",
                    started_at=zb_iso(-1),
                    finished_at=zb_iso(),
                    elapsed_ms=160,
                ),
            ]
            task["account_errors"] = [{"account": "t3", "error": "token invalid"}]
            task["unmatched_entries"] = [
                {"account": "", "zone": "missing.example.com", "reason": "not_found"},
                {
                    "account": "t3",
                    "zone": "only-t3.example.net",
                    "reason": "account_unverified",
                },
            ]
            task["unmatched_entries_total"] = 2
            list_event(
                task,
                "warning",
                "扫描完成：匹配到 4 个清单域名，等待确认；未匹配清单条目 2 条，另有 1 个账号读取失败",
            )
        task["status"] = "awaiting_confirm"
        task["current_account"] = ""
        task["finished_at"] = ""
        task["elapsed_ms"] = 1200

    def list_finish_first(task: dict) -> None:
        for item in task["items"]:
            if item["status"] not in {"queued", "in_flight", "retrying"}:
                continue
            if item["zone_id"] == "za1":
                item.update(
                    status="removed",
                    message="已移除",
                    finished_at=zb_iso(),
                    elapsed_ms=120,
                )
            elif item["zone_id"] == "za2":
                item.update(
                    status="skipped",
                    message="域名信息已变化，未执行删除",
                    finished_at=zb_iso(),
                    elapsed_ms=80,
                )
            elif item["zone_id"] == "zr1":
                item.update(
                    status="error",
                    message="HTTP 429: rate limit exceeded",
                    error_kind="rate_limit",
                    retryable=True,
                    attempts=1,
                    finished_at=zb_iso(),
                    elapsed_ms=200,
                )
        task["status"] = "partial"
        task["finished_at"] = zb_iso()
        task["elapsed_ms"] = 2400
        task["current_account"] = ""
        list_event(
            task,
            "warning",
            "移除部分完成：已移除 1，跳过 2，失败 1（其中 1 项可重试），另有 1 个账号扫描失败",
        )

    def list_finish_retry(task: dict) -> None:
        for item in task["items"]:
            if item["status"] not in {"queued", "in_flight", "retrying"}:
                continue
            item.update(
                status="removed",
                message="已移除（重试 1 次后成功）",
                attempts=1,
                retryable=False,
                error_kind="",
                finished_at=zb_iso(),
                elapsed_ms=120,
            )
        task["status"] = "partial"
        task["finished_at"] = zb_iso()
        task["elapsed_ms"] = 3000
        task["current_account"] = ""
        list_event(
            task,
            "warning",
            "移除部分完成：已移除 2，跳过 2，失败 0（其中 0 项可重试），另有 1 个账号扫描失败",
        )

    def list_api(method: str, path: str, request) -> tuple[int, dict]:
        if path.endswith("/api/v1/zones/list-removal-preview") and method == "POST":
            raw = str(request.post_data or "")
            list_state["previews"].append(raw)
            if not raw.strip():
                return 400, {"detail": "请提供域名清单"}
            if "list-a.example.com" not in raw:
                return 200, {
                    "entries_total": 0,
                    "account_entries_total": 0,
                    "duplicate_total": 0,
                    "invalid_total": 1,
                    "invalid_items": [
                        {
                            "line": 1,
                            "raw": raw.strip()[:200],
                            "reason": "域名格式无效",
                        }
                    ],
                    "preview_items": [],
                }
            return 200, {
                "entries_total": 6,
                "account_entries_total": 1,
                "duplicate_total": 1,
                "invalid_total": 1,
                "invalid_items": [
                    {
                        "line": 9,
                        "raw": "bad,domain with space",
                        "reason": "域名格式无效",
                    }
                ],
                "preview_items": [
                    {"account": "", "zone": "list-a.example.com"},
                    {"account": "", "zone": "flip.example.com"},
                    {"account": "", "zone": "rate.example.com"},
                    {"account": "", "zone": "unselected.example.org"},
                    {"account": "", "zone": "missing.example.com"},
                    {"account": "t3", "zone": "only-t3.example.net"},
                ],
            }
        prefix = "/api/v1/zones/list-removal-tasks"
        if not path.startswith(prefix):
            return 404, {"detail": f"not mocked: {method} {path}"}
        rest = path[len(prefix) :].strip("/")
        parts = [part for part in rest.split("/") if part]
        if not parts and method == "POST":
            payload = json.loads(request.post_data or "{}")
            scope = str(payload.get("scope") or "all")
            account = str(payload.get("account") or "").strip()
            text = str(payload.get("text") or "")
            if scope not in {"account", "all"}:
                return 422, {"detail": "请求参数格式错误：scope"}
            if scope == "account" and not account:
                return 400, {"detail": "请选择目标账号"}
            if "list-a.example.com" not in text:
                return 400, {"detail": "清单中没有有效域名"}
            list_state["seq"] += 1
            task_id = f"zl-{list_state['seq']:04d}"
            accounts_total = 1 if scope == "account" else 3
            account_names = [account] if scope == "account" else ["t1", "t2", "t3"]
            task = {
                "task_id": task_id,
                "status": "scanning",
                "scope": scope,
                "account": account if scope == "account" else "",
                "params": {
                    "scan_workers": 4,
                    "workers": 4,
                    "interval": 0.5,
                    "max_retries": 5,
                },
                "accounts_total": accounts_total,
                "accounts_scanned": 0,
                "current_account": "t1",
                "entries_total": 3 if scope == "account" else 6,
                "duplicate_total": 0 if scope == "account" else 1,
                "invalid_total": 0 if scope == "account" else 1,
                "unmatched_entries_total": 0,
                "unmatched_entries": [],
                "items": [],
                "account_scans": [list_account_scan(name) for name in account_names],
                "account_errors": [],
                "events": [],
                "error": "",
                "started_at": zb_iso(),
                "finished_at": "",
                "elapsed_ms": 300,
                "run_seq": 1,
                "_release_scan": False,
                "_release_delete": False,
                "_release_retry": False,
                "_scan_live": False,
            }
            if scope == "account":
                list_event(task, "info", f"任务已创建，准备扫描账号 {account}")
            else:
                list_event(task, "info", "任务已创建，准备扫描 3 个账号")
            list_state["tasks"][task_id] = task
            list_state["latest_id"] = task_id
            return 200, list_snapshot(task)

        task_id = parts[0] if parts else ""
        action = parts[1] if len(parts) > 1 else ""
        if not task_id or task_id in list_state["missing"]:
            return 404, {"detail": f"按清单移除任务不存在: {task_id}"}
        task = list_state["tasks"].get(task_id)
        if task is None:
            return 404, {"detail": f"按清单移除任务不存在: {task_id}"}
        if method == "GET" and not action:
            if task["status"] == "scanning":
                if task["_release_scan"]:
                    list_preview(task)
                elif not task["_scan_live"]:
                    task["_scan_live"] = True
                    if task["scope"] == "account":
                        task["accounts_scanned"] = 0
                        task["current_account"] = "t1"
                        task["account_scans"] = [
                            list_account_scan(
                                "t1",
                                "scanning",
                                matched_total=1,
                                started_at=zb_iso(),
                                elapsed_ms=200,
                            )
                        ]
                        task["items"] = [
                            list_item(0, "t1", "list-a.example.com", "za1")
                        ]
                        list_event(task, "info", "开始扫描账号 t1", account="t1")
                        list_event(
                            task,
                            "success",
                            "匹配到清单域名：list-a.example.com",
                            account="t1",
                            zone_name="list-a.example.com",
                        )
                    else:
                        task["accounts_scanned"] = 1
                        task["current_account"] = "t2"
                        task["account_scans"] = [
                            list_account_scan(
                                "t1",
                                "done",
                                zones_total=6,
                                matched_total=1,
                                started_at=zb_iso(-1),
                                finished_at=zb_iso(),
                                elapsed_ms=420,
                            ),
                            list_account_scan(
                                "t2",
                                "scanning",
                                started_at=zb_iso(),
                                elapsed_ms=120,
                            ),
                            list_account_scan(
                                "t3",
                                "scanning",
                                started_at=zb_iso(),
                                elapsed_ms=80,
                            ),
                        ]
                        task["items"] = [
                            list_item(0, "t1", "list-a.example.com", "za1")
                        ]
                        for name in ("t1", "t2", "t3"):
                            list_event(
                                task,
                                "info",
                                f"开始扫描账号 {name}",
                                account=name,
                            )
                        list_event(
                            task,
                            "success",
                            "匹配到清单域名：list-a.example.com",
                            account="t1",
                            zone_name="list-a.example.com",
                        )
                        list_event(
                            task,
                            "success",
                            "扫描完成：匹配到 1 个清单域名（共 6 个 zone）",
                            account="t1",
                        )
                    task["elapsed_ms"] = 800
                return 200, list_snapshot(task)
            if task["status"] == "deleting":
                if task["run_seq"] == 2 and task["_release_delete"]:
                    list_finish_first(task)
                elif task["run_seq"] >= 3 and task["_release_retry"]:
                    list_finish_retry(task)
                return 200, list_snapshot(task)
            return 200, list_snapshot(task)
        if method == "POST" and action == "confirm":
            if task["status"] != "awaiting_confirm":
                return 409, {"detail": "任务当前状态不能确认删除"}
            payload = json.loads(request.post_data or "{}")
            targets = payload.get("targets") or []
            list_state["confirm_payloads"].append(targets)
            list_state["actions"].append(("confirm", task_id))
            if not targets:
                return 400, {"detail": "请选择要移除的域名"}
            keys = set()
            for target in targets:
                account = str((target or {}).get("account") or "").strip()
                zone_id = str((target or {}).get("zone_id") or "").strip()
                if not account and not zone_id:
                    continue
                keys.add((account, zone_id))
            if not keys:
                return 400, {"detail": "请选择要移除的域名"}
            available = {
                (item["account"], item["zone_id"])
                for item in task["items"]
                if item["status"] == "available"
            }
            for account, zone_id in keys:
                if (account, zone_id) not in available:
                    return 400, {
                        "detail": f"目标不在本次移除列表中: {account}/{zone_id}"
                    }
            for item in task["items"]:
                if item["status"] != "available":
                    continue
                key = (item["account"], item["zone_id"])
                if key in keys:
                    item.update(status="queued", message="", started_at=zb_iso())
                else:
                    item.update(
                        status="skipped",
                        message="未选择，不删除",
                        finished_at=zb_iso(),
                    )
            first = next(
                (item for item in task["items"] if item["status"] == "queued"), None
            )
            if first is not None:
                first.update(status="in_flight", started_at=zb_iso())
            task["status"] = "deleting"
            task["run_seq"] = 2
            task["current_account"] = first["account"] if first else ""
            task["finished_at"] = ""
            task["_release_delete"] = False
            list_event(
                task,
                "info",
                f"已确认移除 {len(keys)} 个域名，开始删除前复核状态",
            )
            return 200, list_snapshot(task)
        if method == "POST" and action == "cancel":
            list_state["cancels"].append(task_id)
            if task["status"] in {"done", "partial", "failed", "cancelled"}:
                return 409, {"detail": "任务已结束，不能取消"}
            now = zb_iso()
            for item in task["items"]:
                if item["status"] in {"available", "queued"}:
                    item.update(
                        status="cancelled",
                        message="任务已取消，未执行",
                        finished_at=now,
                    )
                elif item["status"] in {"in_flight", "retrying"}:
                    item.update(
                        status="cancelled",
                        message="已取消：请求未完成",
                        finished_at=now,
                    )
            for row in task["account_scans"]:
                if row["status"] in {"pending", "scanning"}:
                    row.update(status="cancelled", finished_at=now)
            task["status"] = "cancelled"
            task["finished_at"] = now
            task["current_account"] = ""
            list_event(task, "warning", "任务已取消：未执行任何删除")
            return 200, list_snapshot(task)
        if method == "POST" and action == "retry":
            list_state["actions"].append(("retry", task_id))
            if task["status"] not in {"done", "partial", "failed", "cancelled"}:
                return 409, {"detail": "任务当前状态不能重试"}
            targets = [
                item
                for item in task["items"]
                if item["status"] == "error" and item["retryable"]
            ]
            if not targets:
                return 409, {"detail": "没有可重试的失败项"}
            for item in targets:
                item.update(
                    status="queued",
                    message="",
                    retryable=False,
                    error_kind="",
                    attempts=0,
                    retry_delay=0.0,
                    retry_until="",
                    retry_kind="",
                    started_at=zb_iso(),
                    finished_at="",
                    elapsed_ms=0,
                )
            targets[0]["status"] = "in_flight"
            task["run_seq"] += 1
            task["status"] = "deleting"
            task["finished_at"] = ""
            task["current_account"] = targets[0]["account"]
            task["_release_retry"] = False
            list_event(
                task,
                "info",
                f"重试 {len(targets)} 个可重试失败项，开始删除前复核状态",
            )
            return 200, list_snapshot(task)
        return 404, {"detail": f"not mocked: {method} {path}"}

    def directory_account_names() -> list[str]:
        return [str(item.get("name") or "unknown") for item in ACCOUNTS["items"]]

    def directory_synced_at() -> str:
        return "2026-11-15T17:00:00+08:00"

    def directory_zone_rows(
        account: str, fallback_synced_at: str = ""
    ) -> list[dict]:
        if account == "t1":
            zones = ZONES["items"]
        else:
            zones = directory_state["zone_map"].get(account, [])
        return [
            {
                "account": account,
                "name": str(zone.get("name", "")),
                "status": str(zone.get("status", "")),
                "id": str(zone.get("id", "")),
                "name_servers": list(zone.get("name_servers") or []),
                "cf_account_id": f"cf-{account}",
                "cf_account_name": f"CF {account}",
                "plan_name": "Free",
                "zone_type": "full",
                "paused": False,
                "development_mode": "off",
                "created_on": "2024-01-01T00:00:00Z",
                "activated_on": "2024-01-02T00:00:00Z",
                "modified_on": "2024-01-03T00:00:00Z",
                "original_name_servers": ["orig.example.com"],
                "synced_at": str(
                    zone.get("synced_at") or fallback_synced_at or ""
                ),
            }
            for zone in sorted(
                zones,
                key=lambda item: (
                    str(item.get("name", "")).lower(),
                    str(item.get("id", "")),
                ),
            )
        ]

    def directory_snapshot_body() -> dict:
        accounts: list[dict] = []
        items: list[dict] = []
        for account in directory_account_names():
            override = directory_state["account_state"].get(account, {})
            synced_at = override.get("synced_at", directory_synced_at())
            last_attempt_at = override.get("last_attempt_at", synced_at)
            last_error = override.get("last_error", "")
            stale = override.get("stale", False)
            needs_sync = override.get("needs_sync", False)
            rows = directory_zone_rows(account, synced_at)
            if not synced_at and account in directory_state["account_state"]:
                rows = []
            accounts.append(
                {
                    "account": account,
                    "zone_count": len(rows),
                    "active_count": sum(
                        1 for row in rows if row["status"] == "active"
                    ),
                    "pending_count": sum(
                        1 for row in rows if row["status"] == "pending"
                    ),
                    "moved_count": sum(
                        1 for row in rows if row["status"] == "moved"
                    ),
                    "synced_at": synced_at,
                    "last_attempt_at": last_attempt_at,
                    "last_error": last_error,
                    "stale": stale,
                    "needs_sync": needs_sync,
                    "syncing": account
                    in (
                        directory_state["sync"] or {}
                    ).get("in_flight", []),
                }
            )
            items.extend(rows)
        return {
            "revision": directory_state["revision"],
            "generated_at": "2026-11-15T17:00:05+08:00",
            "ttl_seconds": 300,
            "syncing": bool(
                directory_state["sync"]
                and directory_state["sync"].get("status")
                in {"pending", "running", "cancelling"}
            ),
            "accounts": accounts,
            "total": len(items),
            "items": items,
        }

    def directory_idle_snapshot() -> dict:
        return {
            "sync_id": "",
            "status": "idle",
            "stale_only": False,
            "params": {
                "account_workers": 4,
                "interval": 0.5,
                "max_retries": 5,
            },
            "accounts_total": 0,
            "accounts_finished": 0,
            "accounts_done": 0,
            "accounts_failed": 0,
            "accounts_cancelled": 0,
            "zones_total": 0,
            "retryable_failed": 0,
            "in_flight": [],
            "can_cancel": False,
            "can_retry": False,
            "accounts": [],
            "events": [],
            "error": "",
            "started_at": "",
            "finished_at": "",
            "elapsed_ms": 0,
            "revision": directory_state["revision"],
        }

    def directory_sync_snapshot() -> dict:
        snapshot = directory_state["sync"]
        if snapshot is None:
            return directory_idle_snapshot()
        snapshot["revision"] = directory_state["revision"]
        return snapshot

    def directory_csv_response(route, query: dict) -> None:
        body = directory_snapshot_body()
        keyword = str(query.get("filter", [""])[0]).strip().lower()
        want_status = str(query.get("status", ["all"])[0]).strip().lower()
        buf = io.StringIO()
        writer = csv.DictWriter(
            buf,
            fieldnames=["account", "name", "status", "zone_id", "nameservers"],
        )
        writer.writeheader()
        for item in body["items"]:
            if keyword and keyword not in item["name"].lower():
                continue
            if want_status != "all" and item["status"] != want_status:
                continue
            writer.writerow(
                {
                    "account": item["account"],
                    "name": item["name"],
                    "status": item["status"],
                    "zone_id": item["id"],
                    "nameservers": ";".join(item["name_servers"]),
                }
            )
        covered = sum(
            1 for row in body["accounts"] if bool(row["synced_at"])
        )
        missing = sum(
            1 for row in body["accounts"] if not row["synced_at"]
        )
        stale = sum(
            1
            for row in body["accounts"]
            if row["synced_at"] and row["stale"]
        )
        if covered == 0:
            route.fulfill(
                status=409,
                content_type="application/json",
                body=json.dumps(
                    {"detail": "暂无可导出的域名快照，请先同步账号"}
                ),
            )
            return
        route.fulfill(
            status=200,
            headers={
                "content-disposition": "attachment; filename=zones_all_20261115-170000.csv",
                "x-zone-directory-revision": str(body["revision"]),
                "x-zone-directory-covered-count": str(covered),
                "x-zone-directory-missing-count": str(missing),
                "x-zone-directory-stale-count": str(stale),
            },
            content_type="text/csv; charset=utf-8",
            body="\ufeff" + buf.getvalue(),
        )

    def detail_offline_item_row(
        item: dict, *, synced_at: str, exported_at: str = DETAIL_EXPORTED_AT
    ) -> dict:
        return {
            "account": item.get("account", ""),
            "account_email": "",
            "name": item.get("name", ""),
            "status": item.get("status", ""),
            "zone_id": item.get("id", ""),
            "nameservers": ";".join(item.get("name_servers") or []),
            "cf_account_id": item.get("cf_account_id", ""),
            "cf_account_name": item.get("cf_account_name", ""),
            "plan_name": item.get("plan_name", ""),
            "zone_type": item.get("zone_type", ""),
            "paused": "true" if item.get("paused") is True else "false",
            "development_mode": item.get("development_mode", ""),
            "created_on": item.get("created_on", ""),
            "activated_on": item.get("activated_on", ""),
            "modified_on": item.get("modified_on", ""),
            "original_name_servers": ";".join(
                item.get("original_name_servers") or []
            ),
            "email_routing_enabled": "",
            "catch_all_enabled": "",
            "catch_all_forward_to": "",
            "email_routing_error": OFFLINE_EMAIL_NOTE,
            "source": "offline_cache",
            "synced_at": synced_at,
            "exported_at": exported_at,
            "error": "",
        }

    def render_detail_csv(rows: list[dict]) -> str:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=DETAIL_CSV_FIELDNAMES)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in DETAIL_CSV_FIELDNAMES})
        return "\ufeff" + buf.getvalue()

    def directory_offline_csv_response(route, query: dict) -> None:
        directory_requests.append(("GET", "/api/v1/zones/directory/export-offline.csv", {"query": query}))
        body = directory_snapshot_body()
        account_filter = str(query.get("account", [""])[0]).strip()
        keyword = str(query.get("filter", [""])[0]).strip().lower()
        want_status = str(query.get("status", ["all"])[0]).strip().lower()
        account_rows = [
            row
            for row in body["accounts"]
            if not account_filter or row["account"] == account_filter
        ]
        covered = sum(1 for row in account_rows if bool(row["synced_at"]))
        missing = sum(1 for row in account_rows if not row["synced_at"])
        stale = sum(
            1 for row in account_rows if row["synced_at"] and row["stale"]
        )
        if covered == 0:
            route.fulfill(
                status=409,
                content_type="application/json",
                body=json.dumps(
                    {"detail": "暂无可离线导出的域名快照，请先同步账号"}
                ),
            )
            return
        synced = {
            row["account"]: str(row["synced_at"] or "")
            for row in body["accounts"]
        }
        rows: list[dict] = []
        for item in body["items"]:
            if account_filter and item["account"] != account_filter:
                continue
            if keyword and keyword not in item["name"].lower():
                continue
            if want_status != "all" and item["status"] != want_status:
                continue
            rows.append(
                detail_offline_item_row(
                    item,
                    synced_at=str(item.get("synced_at") or "")
                    or synced.get(item["account"], ""),
                )
            )
        filename = (
            f"zones_detail_offline_{account_filter or 'all'}_20261115-170000.csv"
        )
        route.fulfill(
            status=200,
            headers={
                "content-disposition": f"attachment; filename={filename}",
                "x-zone-directory-revision": str(body["revision"]),
                "x-zone-directory-covered-count": str(covered),
                "x-zone-directory-missing-count": str(missing),
                "x-zone-directory-stale-count": str(stale),
                "x-zone-export-rows": str(len(rows)),
                "x-zone-export-errors": "0",
            },
            content_type="text/csv; charset=utf-8",
            body=render_detail_csv(rows),
        )

    def directory_offline_selected_response(route, payload: dict) -> None:
        body = directory_snapshot_body()
        synced = {
            row["account"]: str(row["synced_at"] or "")
            for row in body["accounts"]
        }
        index = {
            (str(item["account"]), str(item["id"])): item
            for item in body["items"]
        }
        rows: list[dict] = []
        errors = 0
        for target in payload.get("items") or []:
            account = str(target.get("account") or "")
            zone_id = str(target.get("zone_id") or "")
            item = index.get((account, zone_id))
            if item is not None:
                rows.append(
                    detail_offline_item_row(
                        item,
                        synced_at=str(item.get("synced_at") or "")
                        or synced.get(account, ""),
                    )
                )
                continue
            errors += 1
            row = {name: "" for name in DETAIL_CSV_FIELDNAMES}
            row.update(
                {
                    "account": account,
                    "zone_id": zone_id,
                    "email_routing_error": OFFLINE_EMAIL_NOTE,
                    "source": "offline_cache",
                    "synced_at": synced.get(account, ""),
                    "exported_at": DETAIL_EXPORTED_AT,
                    "error": "目录缓存中不存在该域名，请先同步或刷新",
                }
            )
            rows.append(row)
        route.fulfill(
            status=200,
            headers={
                "content-disposition": "attachment; filename=zones_detail_offline_selected_20261115-170000.csv",
                "x-zone-directory-revision": str(body["revision"]),
                "x-zone-export-rows": str(len(rows)),
                "x-zone-export-errors": str(errors),
            },
            content_type="text/csv; charset=utf-8",
            body=render_detail_csv(rows),
        )

    # ---- 网站拨测 mock：内存状态覆盖 CRUD、轮次、取消、失效与定时设置 ----
    site_probe_verdicts = (
        "ok",
        "suspected_suspended",
        "dns_error",
        "web_unreachable",
        "http_status_error",
        "probe_error",
    )
    site_probe_state = {
        "seq": 0,
        "items": [],
        "settings": {
            "schedule_enabled": False,
            "schedule_interval_minutes": 60,
            "egress_mode": "direct",
            "doh_provider": "cloudflare",
            "probe_mode": "minimal",
            "ok_standard": "any_http",
            "probe_concurrency": 32,
            "single_probe_concurrency": 4,
            "updated_at": "2026-12-24T00:00:00.000+00:00",
        },
        "proxies": [],
        "proxy_seq": 0,
        "runs": {},
        "active_run_id": None,
        "active_single_run_ids": [],
        "latest_run": None,
        "run_seq": 0,
        "run_scenario": "normal",
        "run_polls": 0,
        "stale_runs": set(),
        "histories": {},
        "analytics_runs": [],
        "analytics_failures": {},
        "requests": [],
        "discover_fail_remaining": 0,
        "schedule_fail_remaining": 0,
        "runs_list_fail_remaining": 0,
        "next_run_at_override": None,
    }

    def site_probe_sanitize_proxy(raw: str) -> str:
        text = str(raw or "").strip()
        try:
            parsed = urlparse(text)
            host = parsed.hostname or ""
            if not host:
                return "***"
            if ":" in host and not host.startswith("["):
                host = f"[{host}]"
            port = f":{parsed.port}" if parsed.port else ""
            return f"{parsed.scheme or 'http'}://{host}{port}"
        except ValueError:
            return "***"

    def site_probe_now(offset: float = 0.0) -> str:
        return (
            datetime.now(timezone.utc) + timedelta(seconds=offset)
        ).isoformat(timespec="milliseconds")

    def site_probe_proxy_view() -> dict:
        entries = site_probe_state["proxies"]
        enabled_count = sum(
            1 for item in entries if item.get("enabled", True)
        )
        return {
            "active": enabled_count > 0,
            "enabled_count": enabled_count,
            "total": len(entries),
        }

    def site_probe_proxy_config() -> dict:
        entries = site_probe_state["proxies"]
        enabled_count = sum(
            1 for item in entries if item.get("enabled", True)
        )
        return {
            "entries": [
                {
                    "id": item["id"],
                    "url": site_probe_sanitize_proxy(item["url"]),
                    "enabled": bool(item.get("enabled", True)),
                }
                for item in entries
            ],
            "enabled_count": enabled_count,
            "total": len(entries),
            "active": enabled_count > 0,
        }

    def site_probe_settings_view() -> dict:
        settings = site_probe_state["settings"]
        override = site_probe_state.get("next_run_at_override")
        if override is not None:
            next_run_at = str(override)
        elif settings["schedule_enabled"]:
            next_run_at = site_probe_now(
                int(settings.get("schedule_interval_minutes") or 60) * 60
            )
        else:
            next_run_at = ""
        return {
            **settings,
            "next_run_at": next_run_at,
            "proxy": site_probe_proxy_view(),
        }

    def site_probe_empty_counts() -> dict:
        return {key: 0 for key in site_probe_verdicts}

    def site_probe_counts(items: list[dict]) -> dict:
        counts = site_probe_empty_counts()
        for item in items:
            if item["status"] == "done" and item.get("result"):
                verdict = item["result"]["verdict"]
                if verdict in counts:
                    counts[verdict] += 1
        return counts

    site_probe_analytics_ranges = {"24h": 86400, "7d": 604800, "30d": 2592000}
    site_probe_analytics_bucket_seconds = (900, 3600, 21600, 86400)

    def site_probe_analytics_parse_iso(value) -> datetime | None:
        text = str(value or "").strip()
        if not text:
            return None
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    def site_probe_analytics_iso(value: datetime) -> str:
        return value.astimezone(timezone.utc).isoformat(timespec="milliseconds")

    def site_probe_analytics_availability(counts: dict) -> float | None:
        completed = sum(max(0, int(counts.get(key) or 0)) for key in site_probe_verdicts)
        if completed <= 0:
            return None
        return round((counts["ok"] or 0) / completed, 4)

    def site_probe_analytics_counts(entry: dict) -> dict:
        raw = entry.get("counts")
        if isinstance(raw, dict):
            return {
                key: max(0, int(raw.get(key) or 0))
                for key in site_probe_verdicts
            }
        counts = site_probe_empty_counts()
        for item in entry.get("items") or []:
            if item.get("status") == "done":
                verdict = item.get("verdict")
                if verdict in counts:
                    counts[verdict] += 1
        return counts

    def site_probe_analytics_public_run(entry: dict) -> dict:
        counts = site_probe_analytics_counts(entry)
        started_at = str(entry.get("started_at") or "")
        finished_at = str(entry.get("finished_at") or started_at)
        site_abnormal = (
            counts["suspected_suspended"]
            + counts["dns_error"]
            + counts["web_unreachable"]
            + counts["http_status_error"]
        )
        total_raw = entry.get("total")
        if total_raw is None:
            total_raw = len(entry.get("items") or [])
        return {
            "run_id": str(entry.get("run_id") or ""),
            "trigger": str(entry.get("trigger") or "scheduled"),
            "started_at": started_at,
            "finished_at": finished_at,
            "ok_standard": str(entry.get("ok_standard") or "any_http"),
            "elapsed_ms": max(0, int(entry.get("elapsed_ms") or 0)),
            "total": max(0, int(total_raw or 0)),
            "completed": sum(counts.values()),
            "counts": counts,
            "site_abnormal": site_abnormal,
            "availability": site_probe_analytics_availability(counts),
        }

    def site_probe_analytics_window(
        range_key: str, trigger_key: str
    ) -> tuple[datetime, datetime, list[dict]]:
        now = datetime.now(timezone.utc)
        window_start = now - timedelta(
            seconds=site_probe_analytics_ranges[range_key]
        )
        entries: list[tuple[datetime, str, dict]] = []
        for entry in site_probe_state.get("analytics_runs") or []:
            public = site_probe_analytics_public_run(entry)
            if trigger_key != "all" and public["trigger"] != trigger_key:
                continue
            started = site_probe_analytics_parse_iso(public["started_at"])
            if started is None or started < window_start or started > now:
                continue
            entries.append((started, public["run_id"], public))
        entries.sort(key=lambda triple: (triple[0], triple[1]))
        return window_start, now, [triple[2] for triple in entries]

    def site_probe_analytics_summary(runs: list[dict]) -> dict:
        counts = site_probe_empty_counts()
        total = 0
        valid_run_count = 0
        for run in runs:
            for key in site_probe_verdicts:
                counts[key] += run["counts"][key]
            total += run["total"]
            if run["availability"] is not None:
                valid_run_count += 1
        site_abnormal = (
            counts["suspected_suspended"]
            + counts["dns_error"]
            + counts["web_unreachable"]
            + counts["http_status_error"]
        )
        latest = runs[-1] if runs else None
        return {
            "run_count": len(runs),
            "valid_run_count": valid_run_count,
            "total": total,
            "completed": sum(counts.values()),
            "counts": counts,
            "site_abnormal": site_abnormal,
            "availability": site_probe_analytics_availability(counts),
            "latest_run_id": latest["run_id"] if latest else "",
            "latest_run_at": latest["started_at"] if latest else "",
            "latest_availability": (
                latest["availability"] if latest else None
            ),
        }

    def site_probe_analytics_tz_offset(query: dict) -> tuple[bool, int]:
        raw = str((query.get("tz_offset_minutes") or [""])[0]).strip()
        if not raw:
            return True, 0
        if not re.match(r"^[+-]?\d+$", raw):
            return False, 0
        value = int(raw)
        if value < -720 or value > 840:
            return False, 0
        return True, value

    def site_probe_analytics_bucket_points(
        runs: list[dict],
        *,
        window_start: datetime,
        window_end: datetime,
        range_key: str,
        tz_offset_minutes: int,
    ) -> tuple[int, list[dict]]:
        window_seconds = site_probe_analytics_ranges[range_key]
        bucket_seconds = site_probe_analytics_bucket_seconds[-1]
        for candidate in site_probe_analytics_bucket_seconds:
            if candidate * 240 >= window_seconds:
                bucket_seconds = candidate
                break

        def bucket_floor(value: datetime) -> int:
            offset_seconds = tz_offset_minutes * 60
            local = int(value.timestamp()) + offset_seconds
            return (local // bucket_seconds) * bucket_seconds - offset_seconds

        first = bucket_floor(window_start)
        last = bucket_floor(window_end)
        buckets: dict[int, dict] = {}
        cursor = first
        while cursor <= last:
            buckets[cursor] = {
                "run_count": 0,
                "total": 0,
                "counts": site_probe_empty_counts(),
            }
            cursor += bucket_seconds
        for run in runs:
            started = site_probe_analytics_parse_iso(run["started_at"])
            if started is None:
                continue
            bucket = buckets.get(bucket_floor(started))
            if bucket is None:
                continue
            bucket["run_count"] += 1
            bucket["total"] += run["total"]
            for key in site_probe_verdicts:
                bucket["counts"][key] += run["counts"][key]
        points: list[dict] = []
        for bucket_start in sorted(buckets):
            bucket = buckets[bucket_start]
            counts = bucket["counts"]
            points.append(
                {
                    "start": site_probe_analytics_iso(
                        datetime.fromtimestamp(bucket_start, tz=timezone.utc)
                    ),
                    "end": site_probe_analytics_iso(
                        datetime.fromtimestamp(
                            bucket_start + bucket_seconds, tz=timezone.utc
                        )
                    ),
                    "run_id": "",
                    "trigger": "",
                    "run_count": bucket["run_count"],
                    "total": bucket["total"],
                    "completed": sum(counts.values()),
                    "counts": counts,
                    "site_abnormal": counts["suspected_suspended"]
                    + counts["dns_error"]
                    + counts["web_unreachable"]
                    + counts["http_status_error"],
                    "availability": site_probe_analytics_availability(counts),
                }
            )
        return bucket_seconds, points

    def site_probe_analytics_fails(kind: str) -> bool:
        failures = site_probe_state.setdefault("analytics_failures", {})
        remaining = int(failures.get(kind) or 0)
        if remaining <= 0:
            return False
        failures[kind] = remaining - 1
        return True

    def site_probe_analytics_api(
        parts: list[str], query: dict, method: str
    ) -> tuple[int, dict] | None:
        if not parts or parts[0] != "analytics" or method != "GET":
            return None
        if (
            parts == ["analytics", "availability"]
            or parts == ["analytics", "runs"]
            or (
                len(parts) == 4
                and parts[1] == "runs"
                and parts[3] == "sites"
            )
        ):
            kind = (
                "availability"
                if parts[-1] == "availability"
                else "sites"
                if parts[-1] == "sites"
                else "runs"
            )
            if site_probe_analytics_fails(kind):
                return 503, {"detail": "模拟历史分析接口失败"}
        if parts == ["analytics", "availability"]:
            range_key = (
                str((query.get("range") or ["24h"])[0]).strip().lower()
                or "24h"
            )
            if range_key not in site_probe_analytics_ranges:
                return 400, {"detail": "统计范围仅支持 24h、7d 或 30d"}
            trigger_key = (
                str((query.get("trigger") or ["all"])[0]).strip().lower()
                or "all"
            )
            if trigger_key not in {"all", "scheduled", "manual"}:
                return 400, {"detail": "触发筛选仅支持 all、scheduled 或 manual"}
            tz_ok, tz_offset = site_probe_analytics_tz_offset(query)
            if not tz_ok:
                return 400, {"detail": "时区偏移必须为 -720 到 840 的整数分钟"}
            window_start, window_end, runs = site_probe_analytics_window(
                range_key, trigger_key
            )
            summary = site_probe_analytics_summary(runs)
            if len(runs) <= 240:
                granularity = "run"
                bucket_seconds = 0
                points = [
                    {
                        "start": run["started_at"],
                        "end": run["finished_at"],
                        "run_id": run["run_id"],
                        "trigger": run["trigger"],
                        "run_count": 1,
                        "total": run["total"],
                        "completed": run["completed"],
                        "counts": dict(run["counts"]),
                        "site_abnormal": run["site_abnormal"],
                        "availability": run["availability"],
                    }
                    for run in runs
                ]
            else:
                granularity = "bucket"
                bucket_seconds, points = site_probe_analytics_bucket_points(
                    runs,
                    window_start=window_start,
                    window_end=window_end,
                    range_key=range_key,
                    tz_offset_minutes=tz_offset,
                )
            return 200, {
                "range": range_key,
                "trigger": trigger_key,
                "window_start": site_probe_analytics_iso(window_start),
                "window_end": site_probe_analytics_iso(window_end),
                "generated_at": site_probe_analytics_iso(window_end),
                "timezone_offset_minutes": tz_offset,
                "granularity": granularity,
                "bucket_seconds": bucket_seconds,
                "retention_days": 30,
                "points": points,
                "summary": summary,
            }
        if parts == ["analytics", "runs"]:
            range_key = (
                str((query.get("range") or ["24h"])[0]).strip().lower()
                or "24h"
            )
            if range_key not in site_probe_analytics_ranges:
                return 400, {"detail": "统计范围仅支持 24h、7d 或 30d"}
            trigger_key = (
                str((query.get("trigger") or ["all"])[0]).strip().lower()
                or "all"
            )
            if trigger_key not in {"all", "scheduled", "manual"}:
                return 400, {"detail": "触发筛选仅支持 all、scheduled 或 manual"}
            try:
                limit = int((query.get("limit") or ["20"])[0])
            except (TypeError, ValueError):
                limit = 20
            try:
                offset = int((query.get("offset") or ["0"])[0])
            except (TypeError, ValueError):
                offset = 0
            limit = max(1, min(100, limit))
            offset = max(0, offset)
            window_start, window_end, runs = site_probe_analytics_window(
                range_key, trigger_key
            )
            ordered = sorted(
                runs,
                key=lambda run: (run["started_at"], run["run_id"]),
                reverse=True,
            )
            return 200, {
                "items": ordered[offset : offset + limit],
                "total": len(ordered),
                "limit": limit,
                "offset": offset,
                "window_start": site_probe_analytics_iso(window_start),
                "window_end": site_probe_analytics_iso(window_end),
            }
        if len(parts) == 4 and parts[1] == "runs" and parts[3] == "sites":
            run_id = parts[2]
            entry = next(
                (
                    candidate
                    for candidate in site_probe_state.get("analytics_runs") or []
                    if str(candidate.get("run_id") or "") == run_id
                ),
                None,
            )
            if entry is None:
                return 404, {"detail": f"拨测轮次不存在: {run_id}"}
            public = site_probe_analytics_public_run(entry)
            current_hosts = {
                str(site.get("host") or "").lower()
                for site in site_probe_state["items"]
            }
            items: list[dict] = []
            for raw in entry.get("items") or []:
                host = str(raw.get("host") or "")
                status = str(raw.get("status") or "done")
                verdict = str(raw.get("verdict") or "") if status == "done" else ""
                items.append(
                    {
                        "site_id": raw.get("site_id"),
                        "host": host,
                        "in_sites": host.lower() in current_hosts,
                        "status": status,
                        "verdict": verdict,
                        "ok_standard": str(
                            raw.get("ok_standard")
                            or entry.get("ok_standard")
                            or "any_http"
                        ),
                        "reasons": [
                            {
                                "code": str(reason.get("code") or ""),
                                "message": str(reason.get("message") or ""),
                            }
                            for reason in (raw.get("reasons") or [])
                        ],
                        "elapsed_ms": (
                            max(0, int(raw.get("elapsed_ms") or 0))
                            if status == "done"
                            else 0
                        ),
                    }
                )
            return 200, {"run": public, "items": items}
        return None

    def site_probe_overview() -> dict:
        items = site_probe_state["items"]
        counts = {
            "total": len(items),
            "enabled": sum(1 for item in items if item["enabled"]),
            "disabled": sum(1 for item in items if not item["enabled"]),
            "untested": sum(
                1 for item in items if item["latest_result"] is None
            ),
            "verdicts": site_probe_empty_counts(),
        }
        for item in items:
            latest = item.get("latest_result")
            if latest and latest["verdict"] in counts["verdicts"]:
                counts["verdicts"][latest["verdict"]] += 1
        active_snapshot = None
        active_id = site_probe_state["active_run_id"]
        if active_id and active_id in site_probe_state["runs"]:
            candidate = site_probe_state["runs"][active_id]["snapshot"]
            if candidate["status"] in {"running", "cancelling"}:
                active_snapshot = candidate
        active_singles: list[dict] = []
        for single_id in site_probe_state["active_single_run_ids"]:
            run = site_probe_state["runs"].get(single_id)
            if run is None:
                continue
            candidate = run["snapshot"]
            if candidate["status"] in {"running", "cancelling"}:
                active_singles.append(candidate)
        return {
            "items": items,
            "counts": counts,
            "active_run": active_snapshot,
            "active_single_runs": active_singles,
            "latest_run": site_probe_state["latest_run"],
            "settings": site_probe_settings_view(),
        }

    def site_probe_summary(snapshot: dict) -> dict:
        return {
            "run_id": snapshot["run_id"],
            "trigger": snapshot["trigger"],
            "status": snapshot["status"],
            "scope": snapshot["scope"],
            "lane": snapshot.get("lane", "batch"),
            "egress_mode": snapshot["egress_mode"],
            "egress_override": snapshot.get("egress_override", "inherit"),
            "retry_of": snapshot.get("retry_of", ""),
            "doh_provider": snapshot["doh_provider"],
            "probe_mode": snapshot["probe_mode"],
            "ok_standard": snapshot.get("ok_standard", "any_http"),
            "concurrency": snapshot.get("concurrency", 32),
            "total": snapshot["total"],
            "counts": dict(snapshot["counts"]),
            "retryable_count": int(snapshot.get("retryable_count", 0)),
            "started_at": snapshot["started_at"],
            "finished_at": snapshot["finished_at"],
            "elapsed_ms": snapshot["elapsed_ms"],
            "error": snapshot["error"],
        }

    site_probe_run_sort_fields = {
        "started_at",
        "finished_at",
        "trigger",
        "retry_of",
        "status",
        "scope",
        "total",
        "ok",
        "suspected_suspended",
        "dns_error",
        "web_unreachable",
        "http_status_error",
        "probe_error",
        "egress_mode",
        "egress_override",
        "probe_mode",
        "ok_standard",
        "concurrency",
        "doh_provider",
        "elapsed_ms",
        "retryable_count",
    }
    site_probe_run_count_fields = {
        "ok",
        "suspected_suspended",
        "dns_error",
        "web_unreachable",
        "http_status_error",
        "probe_error",
    }
    site_probe_run_enum_orders = {
        "trigger": {"scheduled": 0, "manual": 1},
        "status": {
            "done": 0,
            "cancelled": 1,
            "interrupted": 2,
            "failed": 3,
        },
        "scope": {"all": 0, "selected": 1, "hosts": 2},
        "egress_mode": {"direct": 0, "proxy": 1},
        "egress_override": {"inherit": 0, "direct": 1, "proxy": 2},
        "probe_mode": {"minimal": 0, "head": 1, "standard": 2},
        "ok_standard": {"any_http": 0, "http_200": 1},
        "doh_provider": {"cloudflare": 0, "google": 1},
    }

    def site_probe_run_sort_value(summary: dict, field: str):
        if field in site_probe_run_count_fields:
            return int((summary.get("counts") or {}).get(field, 0))
        if field in {"total", "concurrency", "elapsed_ms", "retryable_count"}:
            return int(summary.get(field) or 0)
        enum_order = site_probe_run_enum_orders.get(field)
        if enum_order is not None:
            value = str(summary.get(field) or "")
            return enum_order.get(value, len(enum_order))
        return str(summary.get(field) or "")

    def site_probe_normalize(raw: str) -> tuple[str, str]:
        text = str(raw or "").strip().strip("\"'")
        if "://" in text:
            scheme, rest = text.split("://", 1)
            if scheme.lower() not in {"http", "https"}:
                return "", "仅支持 http 或 https 链接"
            text = rest
        text = text.split("/", 1)[0].strip().lower().rstrip(".")
        if not text or any(ch.isspace() for ch in text) or "." not in text:
            return "", "主机名格式错误"
        if text.startswith("-") or text.endswith("-") or ".." in text:
            return "", "主机名格式错误"
        return text, ""

    def site_probe_add_host(
        raw: str,
        note: str = "",
        source: str = "manual",
        source_label: str = "",
    ) -> tuple[dict | None, str]:
        host, reason = site_probe_normalize(raw)
        if not host:
            return None, reason
        if any(
            item["host"] == host for item in site_probe_state["items"]
        ):
            return None, f"站点已存在: {host}"
        site_probe_state["seq"] += 1
        now = site_probe_now()
        item = {
            "id": site_probe_state["seq"],
            "host": host,
            "note": note.strip(),
            "enabled": True,
            "source": source or "manual",
            "source_label": source_label,
            "probe_mode_override": "inherit",
            "probe_path_override": "",
            "probe_path": "/robots.txt",
            "ok_standard_override": "inherit",
            "egress_override": "inherit",
            "created_at": now,
            "updated_at": now,
            "latest_result": None,
            "consecutive_failures": 0,
            "first_failure_at": "",
        }
        site_probe_state["items"].append(item)
        return item, ""

    def site_probe_parse_bulk(content: str) -> tuple[list[str], list[dict]]:
        hosts: list[str] = []
        invalid: list[dict] = []
        index = 0
        header_checked = False
        for line in content.splitlines():
            if not line.strip():
                continue
            cells = [part.strip() for part in line.split(",")]
            if not header_checked:
                header_checked = True
                if cells and cells[0].lower() in {
                    "host",
                    "domain",
                    "site",
                    "url",
                    "域名",
                }:
                    continue
            index += 1
            raw = cells[0]
            host, reason = site_probe_normalize(raw)
            if not host:
                invalid.append(
                    {"index": index, "raw": raw[:120], "reason": reason}
                )
            else:
                hosts.append(host)
        return hosts, invalid

    def site_probe_find(site_id: int) -> dict | None:
        return next(
            (item for item in site_probe_state["items"] if item["id"] == site_id),
            None,
        )

    def site_probe_result(
        site: dict,
        *,
        run: dict,
        verdict: str,
        checked_at: str,
        egress_mode: str | None = None,
        probe_mode: str | None = None,
        probe_path: str | None = None,
        ok_standard: str | None = None,
    ) -> dict:
        host = site["host"]
        probe_mode = str(probe_mode or run.get("probe_mode") or "minimal")
        egress_mode = str(egress_mode or run.get("egress_mode") or "direct")
        ok_standard = str(
            ok_standard or run.get("ok_standard") or "any_http"
        )
        probe_path = str(
            probe_path
            or site.get("probe_path_override")
            or site.get("probe_path")
            or "/robots.txt"
        )
        http_method = "GET" if probe_mode == "standard" else "HEAD"
        minimal = probe_mode == "minimal"
        reason_map = {
            "ok": [],
            "suspected_suspended": [
                {
                    "code": "parking_signature",
                    "message": "DNS 正常，但检测到停放或投诉特征：首页 正文命中 domain is parked",
                }
            ],
            "dns_error": [
                {"code": "dns_servfail", "message": "DNS 返回 SERVFAIL"}
            ],
            "web_unreachable": [
                {
                    "code": "web_unreachable",
                    "message": "robots.txt 在 HTTPS 与 HTTP 尝试后均无 HTTP 响应（连接失败）",
                }
            ],
            "http_status_error": [
                {
                    "code": "probe_path_status_error",
                    "message": "探测路径 /robots.txt 返回 HTTP 404，不符合正常判定标准“仅 HTTP 200”",
                }
            ],
            "probe_error": [
                {
                    "code": "doh_unavailable",
                    "message": "DoH 主备解析器均不可达：请求超时",
                }
            ],
        }
        dns_ok = verdict in {
            "ok",
            "suspected_suspended",
            "web_unreachable",
            "http_status_error",
        }
        dns_skipped = minimal and verdict in {"ok", "http_status_error"}
        if minimal:
            robots_skipped = False
            robots_reachable = verdict in {
                "ok",
                "suspected_suspended",
                "http_status_error",
            }
            robots_elapsed = 18 if robots_reachable else 180
        else:
            robots_skipped = not dns_ok
            robots_reachable = dns_ok and verdict != "web_unreachable"
            robots_elapsed = (
                18
                if robots_reachable
                else (180 if verdict == "web_unreachable" else 0)
            )
        dns = {
            "status": (
                "skipped"
                if dns_skipped
                else (
                    "ok"
                    if dns_ok
                    else ("servfail" if verdict == "dns_error" else "unavailable")
                )
            ),
            "rcode": (
                ""
                if dns_skipped
                else (
                    "NOERROR"
                    if dns_ok
                    else ("SERVFAIL" if verdict == "dns_error" else "")
                )
            ),
            "a": [] if dns_skipped or not dns_ok else ["203.0.113.10"],
            "aaaa": [] if dns_skipped or not dns_ok else ["2001:db8::10"],
            "cname": [],
            "provider": run["doh_provider"],
            "fallback_used": False,
            "elapsed_ms": 0 if dns_skipped else 42,
            "error": "" if dns_skipped or dns_ok else "请求超时",
        }
        robots_signatures = (
            [
                {
                    "code": "parking_keyword",
                    "label": "domain is parked",
                    "source": "body",
                }
            ]
            if verdict == "suspected_suspended"
            else []
        )
        robots = {
            "skipped": robots_skipped,
            "reachable": robots_reachable,
            "protocol": "https" if robots_reachable else "",
            "method": "" if robots_skipped else http_method,
            "status_code": (
                404
                if verdict == "http_status_error"
                else (200 if robots_reachable else None)
            ),
            "final_url": f"https://{host}{probe_path}" if robots_reachable else "",
            "path": probe_path,
            "elapsed_ms": 0 if robots_skipped else robots_elapsed,
            "error_kind": (
                "connection" if verdict == "web_unreachable" else ""
            ),
            "error": "连接失败" if verdict == "web_unreachable" else "",
            "challenge": False,
            "signatures": robots_signatures,
        }
        home_skipped = not dns_ok or verdict == "web_unreachable" or minimal
        home = {
            "skipped": home_skipped,
            "reachable": not home_skipped,
            "protocol": "https" if not home_skipped else "",
            "method": "" if home_skipped else http_method,
            "status_code": 200 if not home_skipped else None,
            "final_url": f"https://{host}/" if not home_skipped else "",
            "path": "" if home_skipped else "/",
            "elapsed_ms": 120 if not home_skipped else 0,
            "error_kind": "",
            "error": "",
            "challenge": False,
            "signatures": (
                [
                    {
                        "code": "parking_keyword",
                        "label": "domain is parked",
                        "source": "body",
                    }
                ]
                if verdict == "suspected_suspended"
                else []
            ),
        }
        signatures = []
        for hit in [*robots["signatures"], *home["signatures"]]:
            if hit not in signatures:
                signatures.append(hit)
        return {
            "site_id": site.get("id"),
            "host": host,
            "run_id": run["run_id"],
            "trigger": run["trigger"],
            "egress_mode": egress_mode,
            "probe_mode": probe_mode,
            "probe_path": probe_path,
            "ok_standard": ok_standard,
            "checked_at": checked_at,
            "verdict": verdict,
            "reasons": reason_map[verdict],
            "dns": dns,
            "robots": robots,
            "home": home,
            "signatures": signatures,
            "elapsed_ms": (
                (0 if dns["status"] == "skipped" else dns["elapsed_ms"])
                + (0 if robots["skipped"] else robots["elapsed_ms"])
                + (0 if home["skipped"] else home["elapsed_ms"])
            ),
        }

    def site_probe_verdict_for_host(
        host: str, ok_standard: str = "any_http"
    ) -> str:
        if "status" in host or "non200" in host:
            return "http_status_error" if ok_standard == "http_200" else "ok"
        if "probe" in host:
            return "probe_error"
        if "dns" in host or "servfail" in host:
            return "dns_error"
        if "down" in host or "offline" in host:
            return "web_unreachable"
        if "shop" in host or "parked" in host:
            return "suspected_suspended"
        return "ok"

    def site_probe_recount(snapshot: dict) -> None:
        items = snapshot["items"]
        snapshot["counts"] = site_probe_counts(items)
        snapshot["processed"] = sum(
            1 for item in items if item["status"] == "done"
        )
        for item in items:
            verdict = str(item.get("verdict") or "")
            item["retryable"] = item["status"] == "cancelled" or (
                item["status"] == "done" and verdict == "probe_error"
            )
            if item["status"] == "done":
                item["incomplete_reason"] = ""
            else:
                item["incomplete_reason"] = str(
                    item.get("incomplete_reason") or ""
                )
        snapshot["retryable_count"] = sum(
            1 for item in items if item.get("retryable")
        )

    def site_probe_finalize_run(run: dict) -> None:
        if run.get("finalized"):
            return
        run["finalized"] = True
        snapshot = run["snapshot"]
        now = site_probe_now()
        for item in snapshot["items"]:
            if item["status"] != "done" or not item.get("result"):
                continue
            result = item["result"]
            site_id = item.get("site_id")
            site = site_probe_find(int(site_id)) if site_id is not None else None
            if site is not None:
                previous = site.get("latest_result")
                if result["verdict"] == "ok":
                    site["consecutive_failures"] = 0
                    site["first_failure_at"] = ""
                elif previous and previous["verdict"] != "ok":
                    site["consecutive_failures"] = (
                        int(site["consecutive_failures"]) + 1
                    )
                else:
                    site["consecutive_failures"] = 1
                    site["first_failure_at"] = result["checked_at"]
                site["latest_result"] = result
                site["updated_at"] = result["checked_at"]
                history = site_probe_state["histories"].setdefault(
                    site["id"], []
                )
                history.insert(0, result)
                del history[50:]
        site_probe_recount(snapshot)
        site_probe_state["latest_run"] = site_probe_summary(snapshot)
        if site_probe_state["active_run_id"] == snapshot["run_id"]:
            site_probe_state["active_run_id"] = None
        if snapshot["run_id"] in site_probe_state["active_single_run_ids"]:
            site_probe_state["active_single_run_ids"].remove(snapshot["run_id"])
        run["finished_at_marker"] = now

    def site_probe_single_capacity() -> int:
        value = site_probe_state["settings"].get("single_probe_concurrency", 4)
        if isinstance(value, bool) or not isinstance(value, int):
            return 4
        if value < 1:
            return 1
        if value > 32:
            return 32
        return value

    def site_probe_single_dispatched(run_id: str) -> bool:
        active_ids: list[str] = []
        for single_id in site_probe_state["active_single_run_ids"]:
            run = site_probe_state["runs"].get(single_id)
            if run is None:
                continue
            if run["snapshot"]["status"] in {"running", "cancelling"}:
                active_ids.append(single_id)
        return run_id in active_ids[: site_probe_single_capacity()]

    def site_probe_progress(run_id: str) -> tuple[int, dict]:
        if run_id in site_probe_state["stale_runs"]:
            return 404, {"detail": f"拨测轮次不存在: {run_id}"}
        run = site_probe_state["runs"].get(run_id)
        if run is None:
            return 404, {"detail": f"拨测轮次不存在: {run_id}"}
        snapshot = run["snapshot"]
        if snapshot["status"] in {"done", "cancelled", "failed", "interrupted"}:
            return 200, snapshot
        if snapshot["status"] == "cancelling":
            snapshot["status"] = "cancelled"
            snapshot["can_cancel"] = False
            snapshot["finished_at"] = site_probe_now()
            snapshot["elapsed_ms"] = 1200
            for item in snapshot["items"]:
                if item["status"] in {"pending", "running"}:
                    item["status"] = "cancelled"
                    item["verdict"] = ""
                    item["result"] = None
                    item["incomplete_reason"] = "已取消，未执行"
            snapshot["current_hosts"] = []
            site_probe_recount(snapshot)
            site_probe_finalize_run(run)
            return 200, snapshot
        if (
            (run.get("lane") or snapshot.get("lane")) == "single"
            and not site_probe_single_dispatched(run_id)
        ):
            # 单站 FIFO 队列中尚未派发：保持 pending，不推进场景。
            return 200, snapshot
        scenario = run["scenario"]
        run["polls"] = int(run.get("polls", 0)) + 1
        if scenario == "waiting":
            snapshot["status"] = "running"
            snapshot["current_hosts"] = []
            snapshot["elapsed_ms"] = 400
            site_probe_recount(snapshot)
            return 200, snapshot
        if scenario == "hold":
            first = snapshot["items"][0] if snapshot["items"] else None
            if first is not None and first["status"] == "pending":
                checked = site_probe_now()
                site_id = first.get("site_id")
                site = (
                    site_probe_find(int(site_id)) if site_id is not None else None
                ) or {"id": site_id, "host": first["host"]}
                result = site_probe_result(
                    site,
                    run=run,
                    verdict="ok",
                    checked_at=checked,
                    egress_mode=first.get("egress_mode"),
                    probe_mode=first.get("probe_mode"),
                    probe_path=first.get("probe_path"),
                    ok_standard=first.get("ok_standard"),
                )
                first.update(
                    status="done",
                    verdict="ok",
                    result=result,
                    incomplete_reason="",
                )
            for item in snapshot["items"][1:]:
                if item["status"] == "pending":
                    item["status"] = "running"
            snapshot["status"] = "running"
            snapshot["current_hosts"] = [
                item["host"]
                for item in snapshot["items"]
                if item["status"] == "running"
            ]
            snapshot["elapsed_ms"] = 900
            site_probe_recount(snapshot)
            return 200, snapshot
        if scenario == "single_delayed":
            if int(run.get("polls", 0)) == 1:
                first = snapshot["items"][0] if snapshot["items"] else None
                if first is not None and first["status"] == "pending":
                    first["status"] = "running"
                snapshot["status"] = "running"
                snapshot["current_hosts"] = (
                    [first["host"]] if first is not None else []
                )
                snapshot["elapsed_ms"] = 450
                site_probe_recount(snapshot)
                return 200, snapshot
        if scenario == "running_hold":
            first = snapshot["items"][0] if snapshot["items"] else None
            if first is not None and first["status"] == "pending":
                first["status"] = "running"
            snapshot["status"] = "running"
            snapshot["current_hosts"] = (
                [first["host"]] if first is not None else []
            )
            snapshot["elapsed_ms"] = 700
            site_probe_recount(snapshot)
            return 200, snapshot
        if scenario == "live_kpi":
            checked = site_probe_now()
            snapshot["status"] = "running"
            snapshot["can_cancel"] = True
            started_other = False
            for item in snapshot["items"]:
                if item["status"] == "done":
                    continue
                host = str(item["host"])
                if host.startswith("live-"):
                    verdict = (
                        "suspected_suspended"
                        if host.startswith("live-a")
                        else "ok"
                    )
                    site_id = item.get("site_id")
                    site = (
                        site_probe_find(int(site_id))
                        if site_id is not None
                        else None
                    ) or {"id": site_id, "host": host}
                    result = site_probe_result(
                        site,
                        run=run,
                        verdict=verdict,
                        checked_at=checked,
                        egress_mode=item.get("egress_mode"),
                        probe_mode=item.get("probe_mode"),
                        probe_path=item.get("probe_path"),
                        ok_standard=item.get("ok_standard"),
                    )
                    item.update(
                        status="done",
                        verdict=verdict,
                        result=result,
                        incomplete_reason="",
                    )
                elif not started_other:
                    item.update(
                        status="running",
                        verdict="",
                        result=None,
                        incomplete_reason="",
                    )
                    started_other = True
                else:
                    item.update(
                        status="pending",
                        verdict="",
                        result=None,
                        incomplete_reason="",
                    )
            snapshot["current_hosts"] = [
                item["host"]
                for item in snapshot["items"]
                if item["status"] == "running"
            ]
            snapshot["elapsed_ms"] = 1200
            site_probe_recount(snapshot)
            return 200, snapshot
        if scenario == "live_single_hold":
            snapshot["status"] = "running"
            item = snapshot["items"][0] if snapshot["items"] else None
            if item is not None and item["status"] == "pending":
                item["status"] = "running"
                snapshot["current_hosts"] = [item["host"]]
                snapshot["elapsed_ms"] = 300
                site_probe_recount(snapshot)
                return 200, snapshot
            if item is not None and item["status"] == "running":
                checked = site_probe_now()
                site_id = item.get("site_id")
                site = (
                    site_probe_find(int(site_id))
                    if site_id is not None
                    else None
                ) or {"id": site_id, "host": item["host"]}
                result = site_probe_result(
                    site,
                    run=run,
                    verdict="ok",
                    checked_at=checked,
                    egress_mode=item.get("egress_mode"),
                    probe_mode=item.get("probe_mode"),
                    probe_path=item.get("probe_path"),
                    ok_standard=item.get("ok_standard"),
                )
                item.update(
                    status="done",
                    verdict="ok",
                    result=result,
                    incomplete_reason="",
                )
                snapshot["current_hosts"] = []
                snapshot["elapsed_ms"] = 500
                site_probe_recount(snapshot)
            return 200, snapshot
        if scenario == "fail_storage":
            first = snapshot["items"][0] if snapshot["items"] else None
            if first is not None and first["status"] == "pending":
                checked = site_probe_now()
                site_id = first.get("site_id")
                site = (
                    site_probe_find(int(site_id))
                    if site_id is not None
                    else None
                ) or {"id": site_id, "host": first["host"]}
                result = site_probe_result(
                    site,
                    run=run,
                    verdict="suspected_suspended",
                    checked_at=checked,
                    egress_mode=first.get("egress_mode"),
                    probe_mode=first.get("probe_mode"),
                    probe_path=first.get("probe_path"),
                    ok_standard=first.get("ok_standard"),
                )
                first.update(
                    status="done",
                    verdict="suspected_suspended",
                    result=result,
                    incomplete_reason="",
                )
                for item in snapshot["items"][1:]:
                    if item["status"] in {"pending", "running"}:
                        item.update(
                            status="cancelled",
                            verdict="",
                            result=None,
                            incomplete_reason="轮次执行异常，未执行",
                        )
            snapshot["status"] = "failed"
            snapshot["can_cancel"] = False
            snapshot["finished_at"] = site_probe_now()
            snapshot["error"] = "写入轮次历史失败：模拟写入异常"
            snapshot["elapsed_ms"] = 300
            snapshot["current_hosts"] = []
            if site_probe_state["active_run_id"] == run_id:
                site_probe_state["active_run_id"] = None
            site_probe_recount(snapshot)
            return 200, snapshot
        if scenario == "fail":
            checked = site_probe_now()
            snapshot["status"] = "failed"
            snapshot["can_cancel"] = False
            snapshot["finished_at"] = checked
            snapshot["error"] = "测试轮次执行异常"
            snapshot["elapsed_ms"] = 300
            for item in snapshot["items"]:
                if item["status"] in {"pending", "running"}:
                    item["status"] = "cancelled"
                    item["verdict"] = ""
                    item["result"] = None
                    item["incomplete_reason"] = "轮次执行异常，未执行"
            snapshot["current_hosts"] = []
            site_probe_recount(snapshot)
            site_probe_finalize_run(run)
            return 200, snapshot
        # normal：首次轮询直接收敛，便于稳定断言终态结果与页面刷新后的历史。
        checked = site_probe_now()
        for item in snapshot["items"]:
            site_id = item.get("site_id")
            site = (
                site_probe_find(int(site_id)) if site_id is not None else None
            ) or {"id": site_id, "host": item["host"]}
            ok_standard = str(item.get("ok_standard") or "any_http")
            verdict = site_probe_verdict_for_host(item["host"], ok_standard)
            result = site_probe_result(
                site,
                run=run,
                verdict=verdict,
                checked_at=checked,
                egress_mode=item.get("egress_mode"),
                probe_mode=item.get("probe_mode"),
                probe_path=item.get("probe_path"),
                ok_standard=ok_standard,
            )
            item.update(
                status="done",
                verdict=verdict,
                result=result,
                incomplete_reason="",
            )
        snapshot["status"] = "done"
        snapshot["can_cancel"] = False
        snapshot["finished_at"] = checked
        snapshot["elapsed_ms"] = 2100
        snapshot["current_hosts"] = []
        site_probe_recount(snapshot)
        site_probe_finalize_run(run)
        return 200, snapshot

    def site_probe_api(
        method: str, path: str, request, query: dict
    ) -> tuple[int, dict]:
        prefix = "/api/v1/site-probes"
        rest = path[len(prefix) :].strip("/")
        parts = [part for part in rest.split("/") if part]
        payload: dict = {}
        if request.post_data:
            try:
                payload = json.loads(request.post_data)
            except Exception:
                payload = {}
        site_probe_state["requests"].append((method, path, payload))
        analytics_response = site_probe_analytics_api(parts, query, method)
        if analytics_response is not None:
            return analytics_response
        if parts == ["sites"] and method == "GET":
            return 200, site_probe_overview()
        if parts == ["sites"] and method == "POST":
            item, reason = site_probe_add_host(
                str(payload.get("host") or ""),
                str(payload.get("note") or ""),
            )
            if item is None:
                return (409 if reason.startswith("站点已存在") else 400), {
                    "detail": reason
                }
            return 200, item
        if parts == ["sites", "bulk"] and method == "POST":
            hosts, invalid = site_probe_parse_bulk(
                str(payload.get("content") or "")
            )
            source = str(payload.get("source") or "manual").strip() or "manual"
            source_label = str(payload.get("source_label") or "").strip()
            added = 0
            existing = 0
            added_hosts: list[str] = []
            existing_hosts: list[str] = []
            for host in hosts:
                if any(item["host"] == host for item in site_probe_state["items"]):
                    existing += 1
                    if host not in existing_hosts:
                        existing_hosts.append(host)
                    continue
                item, reason = site_probe_add_host(
                    host, "", source, source_label
                )
                if item is None:
                    existing += 1
                    if host not in existing_hosts:
                        existing_hosts.append(host)
                else:
                    added += 1
                    added_hosts.append(host)
            return 200, {
                "added": added,
                "existing": existing,
                "invalid": len(invalid),
                "invalid_items": invalid,
                "added_hosts": added_hosts,
                "existing_hosts": existing_hosts,
            }
        if parts == ["sites", "bulk-status"] and method == "POST":
            ids = [int(value) for value in payload.get("site_ids") or []]
            enabled = bool(payload.get("enabled"))
            updated = 0
            for item in site_probe_state["items"]:
                if item["id"] in ids:
                    item["enabled"] = enabled
                    item["updated_at"] = site_probe_now()
                    updated += 1
            return 200, {"updated": updated, "enabled": enabled}
        if parts == ["sites", "bulk-delete"] and method == "POST":
            ids = {int(value) for value in payload.get("site_ids") or []}
            before = len(site_probe_state["items"])
            removed_ids = [
                item["id"]
                for item in site_probe_state["items"]
                if item["id"] in ids
            ]
            site_probe_state["items"] = [
                item
                for item in site_probe_state["items"]
                if item["id"] not in ids
            ]
            for site_id in removed_ids:
                site_probe_state["histories"].pop(site_id, None)
            return 200, {"deleted": before - len(site_probe_state["items"])}
        if parts == ["proxy"] and method == "GET":
            return 200, site_probe_proxy_config()
        if parts == ["proxy", "discover"] and method == "GET":
            provider = str((query.get("doh_provider") or ["cloudflare"])[0])
            if provider not in {"cloudflare", "google"}:
                return 400, {"detail": f"不支持的 DoH 解析器: {provider}"}
            if int(site_probe_state.get("discover_fail_remaining") or 0) > 0:
                site_probe_state["discover_fail_remaining"] = (
                    int(site_probe_state["discover_fail_remaining"]) - 1
                )
                return 502, {"detail": "模拟本机代理发现失败"}
            verify = str(
                (query.get("verify_connectivity") or ["false"])[0]
            ).lower() in {"1", "true", "yes"}
            candidates = [
                {
                    "url": "http://127.0.0.1:7897",
                    "source": "mihomo_api",
                    "label": "Clash Verge 运行时 API · mixed-port",
                    "group": "Clash Verge",
                    "name": "运行时 API · mixed-port",
                    "elapsed_ms": 18 if verify else 0,
                },
                {
                    "url": "http://127.0.0.1:7881",
                    "source": "mihomo_config",
                    "label": "Clash Verge 配置 · listener crawler-us",
                    "group": "Clash Verge",
                    "name": "crawler-us",
                    "elapsed_ms": 25 if verify else 0,
                },
                {
                    "url": "http://127.0.0.1:7882",
                    "source": "mihomo_config",
                    "label": "Clash Verge 配置 · listener crawler-jp",
                    "group": "Clash Verge",
                    "name": "crawler-jp",
                    "elapsed_ms": 32 if verify else 0,
                },
                {
                    "url": "http://127.0.0.1:10808",
                    "source": "process",
                    "label": "xray.exe · 本机监听端口",
                    "group": "xray.exe",
                    "name": "本机监听端口",
                    "elapsed_ms": 24 if verify else 0,
                },
            ]
            return 200, {
                "candidates": candidates,
                "discovered": 6 if verify else 4,
                "skipped": 2 if verify else 0,
                "verified": verify,
                "elapsed_ms": 42 if verify else 3,
                "checked_at": site_probe_now(),
            }
        if parts == ["proxy"] and method == "PUT":
            entries = payload.get("entries") or []
            if len(entries) > 50:
                return 400, {"detail": "代理数量最多 50 个"}
            existing = {
                item["id"]: item for item in site_probe_state["proxies"]
            }
            resolved: list[dict] = []
            by_url: dict[str, dict] = {}
            seen_ids: set[str] = set()
            for item in entries:
                item_id = str(item.get("id") or "").strip()
                url_text = str(item.get("url") or "").strip()
                enabled = bool(item.get("enabled", True))
                if item_id:
                    if item_id not in existing or item_id in seen_ids:
                        return 400, {
                            "detail": "代理条目不存在或重复，请刷新后重试"
                        }
                    seen_ids.add(item_id)
                    current = existing[item_id]
                    url = str(current["url"])
                    if url_text:
                        if not url_text.lower().startswith(("http://", "https://")):
                            return 400, {
                                "detail": "代理地址格式错误，需为 http(s)://[user:pass@]host:port"
                            }
                        url = url_text
                    row = {
                        "id": item_id,
                        "url": url,
                        "enabled": enabled,
                    }
                else:
                    if not url_text:
                        return 400, {"detail": "新增拨测代理必须提供地址"}
                    if not url_text.lower().startswith(("http://", "https://")):
                        return 400, {
                            "detail": "代理地址格式错误，需为 http(s)://[user:pass@]host:port"
                        }
                    site_probe_state["proxy_seq"] += 1
                    row = {
                        "id": f"spp-{site_probe_state['proxy_seq']}",
                        "url": url_text,
                        "enabled": enabled,
                    }
                if row["url"] in by_url:
                    if row["enabled"]:
                        by_url[row["url"]]["enabled"] = True
                    continue
                by_url[row["url"]] = row
                resolved.append(row)
            if len(resolved) > 50:
                return 400, {"detail": "代理数量最多 50 个"}
            needs_proxy = site_probe_state["settings"]["egress_mode"] == "proxy" or any(
                item.get("egress_override") == "proxy"
                for item in site_probe_state["items"]
            )
            if needs_proxy and not any(row["enabled"] for row in resolved):
                return 400, {
                    "detail": "当前默认出口或单站覆盖使用拨测代理，至少保留一个启用的拨测代理，或先切换为直连"
                }
            site_probe_state["proxies"] = resolved
            return 200, site_probe_proxy_config()
        if parts == ["proxy", "test"] and method == "POST":
            entries = payload.get("entries") or []
            if not entries or len(entries) > 50:
                return 400, {"detail": "请提供 1 到 50 个要测试的代理"}
            existing = {
                item["id"]: item for item in site_probe_state["proxies"]
            }
            results: list[dict] = []
            for index, item in enumerate(entries):
                item_id = str(item.get("id") or "").strip()
                url_text = str(item.get("url") or "").strip()
                error = ""
                if item_id:
                    current = existing.get(item_id)
                    if current is None:
                        error = "代理条目不存在"
                    else:
                        url_text = url_text or str(current["url"])
                if not error:
                    if not url_text:
                        error = "缺少代理地址"
                    elif not url_text.lower().startswith(("http://", "https://")):
                        error = "代理地址格式错误，需为 http(s)://[user:pass@]host:port"
                    elif "9999" in url_text:
                        error = "代理连接失败"
                results.append(
                    {
                        "index": index,
                        "id": item_id,
                        "ok": not error,
                        "elapsed_ms": 18 if not error else 30,
                        "error": error,
                    }
                )
            return 200, {"results": results, "checked_at": site_probe_now()}
        if parts == ["settings"] and method == "GET":
            return 200, site_probe_settings_view()
        if parts == ["settings"] and method == "PUT":
            if int(site_probe_state.get("schedule_fail_remaining") or 0) > 0:
                site_probe_state["schedule_fail_remaining"] -= 1
                return 502, {"detail": "模拟自动拨测切换失败"}
            interval = int(payload.get("schedule_interval_minutes", 0))
            if interval < 5 or interval > 1440:
                return 400, {"detail": "定时间隔需在 5 到 1440 分钟之间"}
            egress_mode = str(payload.get("egress_mode") or "direct")
            needs_proxy = egress_mode == "proxy" or any(
                item.get("egress_override") == "proxy"
                for item in site_probe_state["items"]
            )
            if needs_proxy and not site_probe_proxy_view()["active"]:
                return 400, {
                    "detail": "当前默认出口或单站覆盖使用拨测代理，请先在出口配置中添加并启用代理"
                }
            probe_mode = str(payload.get("probe_mode") or "minimal")
            if probe_mode not in {"standard", "head", "minimal"}:
                return 422, {"detail": "probe_mode 无效"}
            ok_standard = payload.get("ok_standard")
            if ok_standard is None:
                ok_standard = str(
                    site_probe_state["settings"].get("ok_standard") or "any_http"
                )
            if ok_standard not in {"any_http", "http_200"}:
                return 422, {"detail": "ok_standard 无效"}
            probe_concurrency = payload.get("probe_concurrency", 32)
            if (
                isinstance(probe_concurrency, bool)
                or not isinstance(probe_concurrency, int)
                or probe_concurrency < 1
                or probe_concurrency > 200
            ):
                return 400, {"detail": "探测并发需为 1 到 200 的整数"}
            single_probe_concurrency = payload.get(
                "single_probe_concurrency", 4
            )
            if isinstance(single_probe_concurrency, bool) or not isinstance(
                single_probe_concurrency, int
            ):
                return 422, {"detail": "单站并发必须为整数"}
            if (
                single_probe_concurrency < 1
                or single_probe_concurrency > 32
            ):
                return 400, {"detail": "单站并发需为 1 到 32 的整数"}
            site_probe_state["settings"].update(
                {
                    "schedule_enabled": bool(payload.get("schedule_enabled")),
                    "schedule_interval_minutes": interval,
                    "egress_mode": egress_mode,
                    "doh_provider": str(
                        payload.get("doh_provider") or "cloudflare"
                    ),
                    "probe_mode": probe_mode,
                    "ok_standard": ok_standard,
                    "probe_concurrency": probe_concurrency,
                    "single_probe_concurrency": single_probe_concurrency,
                    "updated_at": site_probe_now(),
                }
            )
            return 200, site_probe_settings_view()
        def site_probe_build_run(
            *,
            scope: str,
            target_entries: list[dict],
            egress_override: str,
            lane: str = "batch",
            retry_of: str = "",
            frozen: dict | None = None,
            scenario: str = "normal",
        ) -> dict:
            settings = site_probe_state["settings"]
            site_probe_state["run_seq"] += 1
            run_id = f"sp-{site_probe_state['run_seq']:04d}"
            now = site_probe_now()
            base_doh = str((frozen or {}).get("doh_provider") or settings["doh_provider"])
            base_probe = str((frozen or {}).get("probe_mode") or settings["probe_mode"])
            base_ok_standard = str(
                (frozen or {}).get("ok_standard")
                or settings.get("ok_standard")
                or "any_http"
            )
            base_egress = str((frozen or {}).get("egress_mode") or settings["egress_mode"])
            base_concurrency = int(
                (frozen or {}).get("concurrency")
                or settings.get("probe_concurrency")
                or 32
            )
            if frozen is None:
                if egress_override == "direct":
                    base_egress = "direct"
                elif egress_override == "proxy":
                    base_egress = "proxy"
            items: list[dict] = []
            for entry in target_entries:
                site = entry.get("site")
                if frozen is not None:
                    egress = str(entry.get("egress_mode") or "direct")
                    probe = str(entry.get("probe_mode") or base_probe)
                    item_standard = str(
                        entry.get("ok_standard") or base_ok_standard
                    )
                    if item_standard not in {"any_http", "http_200"}:
                        item_standard = "any_http"
                    probe_path = str(
                        entry.get("probe_path")
                        or (site.get("probe_path_override") if site is not None else "")
                        or "/robots.txt"
                    )
                else:
                    site_egress = (
                        str(site.get("egress_override") or "inherit")
                        if site is not None
                        else "inherit"
                    )
                    site_probe = (
                        str(site.get("probe_mode_override") or "inherit")
                        if site is not None
                        else "inherit"
                    )
                    site_standard = (
                        str(site.get("ok_standard_override") or "inherit")
                        if site is not None
                        else "inherit"
                    )
                    item_standard = (
                        site_standard
                        if site_standard in {"any_http", "http_200"}
                        else base_ok_standard
                    )
                    if item_standard not in {"any_http", "http_200"}:
                        item_standard = "any_http"
                    if egress_override in {"direct", "proxy"}:
                        egress = egress_override
                    elif site_egress in {"direct", "proxy"}:
                        egress = site_egress
                    else:
                        egress = (
                            "proxy"
                            if settings["egress_mode"] == "proxy"
                            else "direct"
                        )
                    probe = (
                        site_probe
                        if site_probe in {"standard", "head", "minimal"}
                        else base_probe
                    )
                    probe_path = str(
                        (site.get("probe_path_override") if site is not None else "")
                        or "/robots.txt"
                    )
                items.append(
                    {
                        "site_id": site["id"] if site is not None else None,
                        "host": str(site["host"]) if site is not None else str(entry.get("host") or ""),
                        "status": "pending",
                        "verdict": "",
                        "result": None,
                        "egress_mode": egress,
                        "probe_mode": probe,
                        "probe_path": probe_path,
                        "ok_standard": item_standard,
                        "incomplete_reason": "",
                        "retryable": False,
                    }
                )
            snapshot = {
                "run_id": run_id,
                "trigger": "manual",
                "status": "running",
                "scope": scope,
                "lane": lane,
                "egress_mode": base_egress,
                "egress_override": egress_override,
                "retry_of": retry_of,
                "doh_provider": base_doh,
                "probe_mode": base_probe,
                "ok_standard": base_ok_standard,
                "concurrency": base_concurrency,
                "total": len(items),
                "processed": 0,
                "counts": site_probe_empty_counts(),
                "retryable_count": 0,
                "current_hosts": [],
                "items": items,
                "started_at": now,
                "finished_at": "",
                "elapsed_ms": 0,
                "error": "",
                "can_cancel": True,
            }
            site_probe_state["runs"][run_id] = {
                "snapshot": snapshot,
                "polls": 0,
                "scenario": scenario,
                "finalized": False,
                "run_id": run_id,
                "trigger": "manual",
                "egress_mode": base_egress,
                "egress_override": egress_override,
                "retry_of": retry_of,
                "doh_provider": base_doh,
                "probe_mode": base_probe,
                "ok_standard": base_ok_standard,
                "concurrency": base_concurrency,
                "scope": scope,
                "lane": lane,
            }
            if lane == "single":
                site_probe_state["active_single_run_ids"].append(run_id)
            else:
                site_probe_state["active_run_id"] = run_id
            return snapshot

        def site_probe_active_batch_run() -> dict | None:
            active_id = site_probe_state["active_run_id"]
            if not active_id:
                return None
            run = site_probe_state["runs"].get(active_id)
            if run is None:
                return None
            if run["snapshot"]["status"] not in {"running", "cancelling"}:
                return None
            return run

        def site_probe_occupied_hosts() -> set[str]:
            occupied: set[str] = set()
            runs_to_check: list[dict] = []
            batch = site_probe_active_batch_run()
            if batch is not None:
                runs_to_check.append(batch)
            for single_id in site_probe_state["active_single_run_ids"]:
                single = site_probe_state["runs"].get(single_id)
                if single is None:
                    continue
                if single["snapshot"]["status"] in {"running", "cancelling"}:
                    runs_to_check.append(single)
            for run in runs_to_check:
                for item in run["snapshot"]["items"]:
                    if item["status"] in {"pending", "running"}:
                        occupied.add(str(item["host"]).lower())
            return occupied

        def site_probe_host_conflicts(entries: list[dict]) -> list[str]:
            occupied = site_probe_occupied_hosts()
            conflicts: list[str] = []
            seen: set[str] = set()
            for entry in entries:
                site = entry.get("site")
                host = str(
                    entry.get("host")
                    or (site["host"] if site is not None else "")
                )
                key = host.lower()
                if key and key in occupied and key not in seen:
                    seen.add(key)
                    conflicts.append(host)
            return conflicts

        if parts == ["runs"] and method == "GET":
            if int(site_probe_state.get("runs_list_fail_remaining") or 0) > 0:
                site_probe_state["runs_list_fail_remaining"] -= 1
                return 400, {"detail": "模拟读取拨测记录失败"}
            status_filter = str((query.get("status") or [""])[0] or "")
            if status_filter and status_filter not in {
                "done",
                "cancelled",
                "failed",
                "interrupted",
            }:
                return 400, {"detail": f"不支持的轮次状态筛选: {status_filter}"}
            sort_field = str((query.get("sort") or [""])[0] or "").strip() or "started_at"
            if sort_field not in site_probe_run_sort_fields:
                return 400, {"detail": f"不支持的轮次排序字段: {sort_field}"}
            order_value = str((query.get("order") or [""])[0] or "").strip() or "desc"
            if order_value not in {"asc", "desc"}:
                return 400, {"detail": f"不支持的轮次排序方向: {order_value}"}
            keyword = str((query.get("q") or [""])[0] or "").strip().lower()
            try:
                limit_value = int((query.get("limit") or ["20"])[0])
            except ValueError:
                limit_value = 20
            try:
                offset_value = int((query.get("offset") or ["0"])[0])
            except ValueError:
                offset_value = 0
            limit_value = max(1, min(100, limit_value))
            offset_value = max(0, offset_value)
            summaries: list[dict] = []
            for run in site_probe_state["runs"].values():
                snapshot = run["snapshot"]
                if snapshot["status"] not in {
                    "done",
                    "cancelled",
                    "failed",
                    "interrupted",
                }:
                    continue
                summary = site_probe_summary(snapshot)
                if status_filter and summary["status"] != status_filter:
                    continue
                if keyword:
                    if keyword not in summary["run_id"].lower() and not any(
                        keyword in str(item["host"]).lower()
                        for item in snapshot["items"]
                    ):
                        continue
                summaries.append(summary)
            summaries.sort(
                key=lambda item: (item["started_at"], item["run_id"]),
                reverse=True,
            )
            if sort_field == "started_at":
                if order_value == "asc":
                    summaries.sort(
                        key=lambda item: (item["started_at"], item["run_id"])
                    )
            else:
                summaries.sort(
                    key=lambda item: site_probe_run_sort_value(
                        item, sort_field
                    ),
                    reverse=order_value == "desc",
                )
            total = len(summaries)
            return 200, {
                "items": summaries[offset_value : offset_value + limit_value],
                "total": total,
                "limit": limit_value,
                "offset": offset_value,
            }
        if parts == ["runs"] and method == "POST":
            scope = str(payload.get("scope") or "all")
            lane = "batch"
            egress_override = str(payload.get("egress_override") or "inherit")
            if egress_override not in {"inherit", "direct", "proxy"}:
                return 400, {"detail": f"不支持的单次出口选择: {egress_override}"}
            target_entries: list[dict] = []
            if scope == "selected":
                raw_requested = [
                    int(value) for value in payload.get("site_ids") or []
                ]
                requested = list(dict.fromkeys(raw_requested))
                if not requested:
                    return 400, {"detail": "请选择要拨测的站点"}
                by_id = {item["id"]: item for item in site_probe_state["items"]}
                missing = [site_id for site_id in requested if site_id not in by_id]
                if missing:
                    return 400, {"detail": f"站点不存在: {missing[0]}"}
                target_entries = [
                    {"site": by_id[site_id]}
                    for site_id in requested
                ]
                if len(requested) == 1:
                    lane = "single"
            elif scope == "hosts":
                raw_hosts = payload.get("hosts") or []
                if not isinstance(raw_hosts, list) or not raw_hosts:
                    return 400, {"detail": "请提供要立即拨测的主机"}
                if len(raw_hosts) > 2000:
                    return 400, {"detail": "单次最多拨测 2000 个主机"}
                seen_hosts: list[str] = []
                for raw in raw_hosts:
                    host, reason = site_probe_normalize(str(raw))
                    if not host:
                        return 400, {
                            "detail": f"主机名无效：{str(raw)[:80]}（{reason}）"
                        }
                    if host not in seen_hosts:
                        seen_hosts.append(host)
                for host in seen_hosts:
                    site = next(
                        (
                            item
                            for item in site_probe_state["items"]
                            if item["host"] == host
                        ),
                        None,
                    )
                    target_entries.append({"site": site, "host": host})
                if len(seen_hosts) == 1:
                    lane = "single"
            else:
                enabled_targets = [
                    {"site": item}
                    for item in site_probe_state["items"]
                    if item["enabled"]
                ]
                # all 批量轮次：未拨测站点稳定排在已拨测站点之前。
                target_entries = [
                    entry
                    for entry in enabled_targets
                    if entry["site"].get("latest_result") is None
                ] + [
                    entry
                    for entry in enabled_targets
                    if entry["site"].get("latest_result") is not None
                ]
            if not target_entries:
                return 400, {"detail": "没有启用的拨测站点"}
            settings = site_probe_state["settings"]
            if not site_probe_proxy_view()["active"]:
                for entry in target_entries:
                    site = entry.get("site")
                    site_egress = (
                        str(site.get("egress_override") or "inherit")
                        if site is not None
                        else "inherit"
                    )
                    if egress_override in {"direct", "proxy"}:
                        effective = egress_override
                    elif site_egress in {"direct", "proxy"}:
                        effective = site_egress
                    else:
                        effective = settings["egress_mode"]
                    if effective == "proxy":
                        return 400, {
                            "detail": "解析后需要走拨测代理，但当前没有启用的拨测代理，请先在出口配置中添加并启用代理（不会回退直连）"
                        }
            if lane == "batch" and site_probe_active_batch_run() is not None:
                return 409, {
                    "detail": "已有拨测轮次正在运行，请等待完成或先取消"
                }
            conflicts = site_probe_host_conflicts(target_entries)
            if conflicts:
                return 409, {
                    "detail": "以下主机正在拨测中，请稍候："
                    + ", ".join(conflicts)
                }
            scenario = site_probe_state["run_scenario"]
            site_probe_state["run_scenario"] = "normal"
            snapshot = site_probe_build_run(
                scope=scope,
                target_entries=target_entries,
                egress_override=egress_override,
                lane=lane,
                scenario=scenario,
            )
            return 200, snapshot
        if parts and parts[0] == "runs" and len(parts) >= 2:
            run_id = parts[1]
            if len(parts) == 2 and method == "GET":
                return site_probe_progress(run_id)
            if len(parts) == 3 and parts[2] == "cancel" and method == "POST":
                if run_id in site_probe_state["stale_runs"]:
                    return 404, {"detail": f"拨测轮次不存在: {run_id}"}
                run = site_probe_state["runs"].get(run_id)
                if run is None:
                    return 404, {"detail": f"拨测轮次不存在: {run_id}"}
                snapshot = run["snapshot"]
                if snapshot["status"] in {
                    "done",
                    "cancelled",
                    "failed",
                    "interrupted",
                }:
                    return 409, {"detail": "拨测轮次已结束，不能取消"}
                if snapshot["status"] != "cancelling":
                    snapshot["status"] = "cancelling"
                    snapshot["can_cancel"] = False
                return 200, snapshot
            if len(parts) == 3 and parts[2] == "retry" and method == "POST":
                run = site_probe_state["runs"].get(run_id)
                if run is None:
                    return 404, {"detail": f"拨测轮次不存在: {run_id}"}
                snapshot = run["snapshot"]
                if snapshot["status"] in {"running", "cancelling"}:
                    return 409, {"detail": "拨测轮次尚未结束，不能重试"}
                retryable_items = [
                    item
                    for item in snapshot["items"]
                    if item.get("status") == "cancelled"
                    or (
                        item.get("status") == "done"
                        and item.get("verdict") == "probe_error"
                    )
                ]
                if not retryable_items:
                    return 400, {"detail": "没有可重试的探测失败或未完成项"}
                frozen = {
                    "doh_provider": snapshot["doh_provider"],
                    "probe_mode": snapshot["probe_mode"],
                    "ok_standard": snapshot.get("ok_standard", "any_http"),
                    "egress_mode": snapshot["egress_mode"],
                    "concurrency": snapshot.get("concurrency", 32),
                }
                target_entries: list[dict] = []
                for item in retryable_items:
                    site_id = item.get("site_id")
                    site = (
                        site_probe_find(int(site_id))
                        if site_id is not None
                        else None
                    )
                    target_entries.append(
                        {
                            "site": site,
                            "host": item["host"],
                            "egress_mode": item.get("egress_mode")
                            or snapshot["egress_mode"],
                            "probe_mode": item.get("probe_mode")
                            or snapshot["probe_mode"],
                            "ok_standard": item.get("ok_standard")
                            or snapshot.get("ok_standard", "any_http"),
                            "probe_path": item.get("probe_path")
                            or "/robots.txt",
                        }
                    )
                retry_lane = (
                    "single" if len(retryable_items) == 1 else "batch"
                )
                if (
                    retry_lane == "batch"
                    and site_probe_active_batch_run() is not None
                ):
                    return 409, {
                        "detail": "已有拨测轮次正在运行，请等待完成或先取消"
                    }
                conflicts = site_probe_host_conflicts(target_entries)
                if conflicts:
                    return 409, {
                        "detail": "以下主机正在拨测中，请稍候："
                        + ", ".join(conflicts)
                    }
                new_snapshot = site_probe_build_run(
                    scope=snapshot["scope"],
                    target_entries=target_entries,
                    egress_override=snapshot.get("egress_override", "inherit"),
                    lane=retry_lane,
                    retry_of=run_id,
                    frozen=frozen,
                    scenario="normal",
                )
                return 200, new_snapshot
        if len(parts) == 3 and parts[0] == "sites" and parts[2] == "history" and method == "GET":
            try:
                site_id = int(parts[1])
            except ValueError:
                return 404, {"detail": "站点不存在"}
            site = site_probe_find(site_id)
            if site is None:
                return 404, {"detail": f"站点不存在: {site_id}"}
            return 200, {
                "site_id": site_id,
                "host": site["host"],
                "limit": 50,
                "items": list(site_probe_state["histories"].get(site_id, [])),
            }
        if len(parts) == 2 and parts[0] == "sites":
            try:
                site_id = int(parts[1])
            except ValueError:
                return 404, {"detail": "站点不存在"}
            site = site_probe_find(site_id)
            if site is None:
                return 404, {"detail": f"站点不存在: {site_id}"}
            if method == "PATCH":
                if "note" in payload and payload["note"] is not None:
                    site["note"] = str(payload["note"]).strip()
                if "enabled" in payload and payload["enabled"] is not None:
                    site["enabled"] = bool(payload["enabled"])
                if payload.get("probe_mode_override") is not None:
                    mode_override = str(payload["probe_mode_override"])
                    if mode_override not in {
                        "inherit",
                        "standard",
                        "head",
                        "minimal",
                    }:
                        return 422, {"detail": "probe_mode_override 无效"}
                    site["probe_mode_override"] = mode_override
                if payload.get("ok_standard_override") is not None:
                    standard_override = str(payload["ok_standard_override"])
                    if standard_override not in {
                        "inherit",
                        "any_http",
                        "http_200",
                    }:
                        return 422, {"detail": "ok_standard_override 无效"}
                    site["ok_standard_override"] = standard_override
                if payload.get("probe_path_override") is not None:
                    path_value = str(payload["probe_path_override"]).strip()
                    if path_value:
                        invalid_path = (
                            len(path_value) > 200
                            or not path_value.startswith("/")
                            or path_value.startswith("//")
                            or any(ch in path_value for ch in "?#\\")
                            or any(ch.isspace() for ch in path_value)
                            or ".." in path_value.split("/")
                        )
                        if invalid_path:
                            return 400, {"detail": "探测路径格式错误"}
                    site["probe_path_override"] = path_value
                    site["probe_path"] = path_value or "/robots.txt"
                if payload.get("egress_override") is not None:
                    egress_override = str(payload["egress_override"])
                    if egress_override not in {"inherit", "direct", "proxy"}:
                        return 422, {"detail": "egress_override 无效"}
                    if (
                        egress_override == "proxy"
                        and not site_probe_proxy_view()["active"]
                    ):
                        return 400, {
                            "detail": "该站点覆盖为走拨测代理，需要至少一个启用的拨测代理，请先在出口配置中添加并启用代理"
                        }
                    site["egress_override"] = egress_override
                if set(payload.keys()) == set() or not any(
                    key in payload
                    for key in (
                        "note",
                        "enabled",
                        "probe_mode_override",
                        "probe_path_override",
                        "ok_standard_override",
                        "egress_override",
                    )
                ):
                    return 400, {"detail": "请提供要修改的字段"}
                site["updated_at"] = site_probe_now()
                return 200, site
            if method == "DELETE":
                site_probe_state["items"] = [
                    item
                    for item in site_probe_state["items"]
                    if item["id"] != site_id
                ]
                site_probe_state["histories"].pop(site_id, None)
                return 200, {"deleted": True}
        return 404, {"detail": f"not mocked: {method} {path}"}

    def api(route) -> None:
        request = route.request
        parsed = urlparse(request.url)
        path = parsed.path
        method = request.method
        query = parse_qs(parsed.query)
        data_requests.append((method, path))
        if path in hold_paths:
            held_routes.setdefault(path, []).append(route)
            return
        if path.endswith("/api/v1/proxy") and method == "GET":
            body = proxy_state
        elif path.endswith("/api/v1/proxy") and method == "PUT":
            payload = json.loads(request.post_data or "{}")
            enabled = bool(payload.get("enabled"))
            mode = str(payload.get("mode") or "round-robin")
            existing = {item["id"]: item for item in proxy_state["proxies"]}
            proxies: list[dict] = []
            for item in payload.get("proxies") or []:
                item_id = str(item.get("id") or "").strip()
                item_enabled = bool(item.get("enabled", True))
                raw_url = item.get("url")
                if item_id:
                    current = existing.get(item_id)
                    if current is None:
                        errors.append(f"unknown proxy id: {item_id}")
                        route.fulfill(
                            status=400,
                            content_type="application/json",
                            body=json.dumps(
                                {"detail": f"代理条目不存在: {item_id}"}
                            ),
                        )
                        return
                    url = (
                        str(raw_url).strip()
                        if raw_url and str(raw_url).strip()
                        else str(current["url"])
                    )
                else:
                    proxy_seq["n"] += 1
                    item_id = f"p{proxy_seq['n']}"
                    url = str(raw_url or "").strip()
                proxies.append(
                    {"id": item_id, "url": url, "enabled": item_enabled}
                )
            total = len(proxies)
            enabled_count = sum(1 for item in proxies if item["enabled"])
            count = enabled_count if enabled else 0
            proxy_state.update(
                {
                    "enabled": enabled,
                    "mode": mode,
                    "proxies": proxies,
                    "count": count,
                    "total": total,
                    "enabled_count": enabled_count,
                    "active": count > 0,
                    "persisted": False,
                }
            )
            meta_state["proxy"] = {
                "mode": proxy_state["mode"],
                "count": proxy_state["count"],
                "total": proxy_state["total"],
                "enabled": proxy_state["enabled"],
                "enabled_count": proxy_state["enabled_count"],
            }
            body = proxy_state
        elif path.endswith("/api/v1/proxy/test") and method == "POST":
            payload = json.loads(request.post_data or "{}")
            entries = payload.get("entries") or []
            if not entries or len(entries) > 50:
                route.fulfill(
                    status=400,
                    content_type="application/json",
                    body=json.dumps({"detail": "请提供要测试的代理"}),
                )
                return
            existing = {item["id"]: item for item in proxy_state["proxies"]}
            results: list[dict] = []
            for index, item in enumerate(entries):
                item_id = str(item.get("id") or "").strip()
                url_text = str(item.get("url") or "").strip()
                error = ""
                if item_id:
                    current = existing.get(item_id)
                    if current is None:
                        error = "代理条目不存在"
                    else:
                        url_text = url_text or str(current["url"])
                if not error:
                    if not url_text:
                        error = "缺少代理地址"
                    elif not url_text.lower().startswith(("http://", "https://")):
                        error = "代理地址格式错误，需为 http(s)://[user:pass@]host:port"
                    elif "9999" in url_text:
                        error = "代理连接失败"
                results.append(
                    {
                        "index": index,
                        "id": item_id,
                        "ok": not error,
                        "elapsed_ms": 21 if not error else 30,
                        "error": error,
                    }
                )
            body = {
                "results": results,
                "checked_at": datetime.now(timezone.utc).isoformat(
                    timespec="milliseconds"
                ),
            }
        elif path.endswith("/api/v1/meta"):
            body = meta_state
        elif path.endswith("/api/v1/accounts"):
            body = ACCOUNTS
        elif path.startswith("/api/v1/site-probes/"):
            status_code, body = site_probe_api(method, path, request, query)
            if status_code != 200:
                route.fulfill(
                    status=status_code,
                    content_type="application/json",
                    body=json.dumps(body),
                )
                return
        elif path.endswith("/api/v1/settings/zone-directory"):
            payload = (
                json.loads(request.post_data or "{}")
                if method == "PUT"
                else {}
            )
            zone_directory_settings["requests"].append((method, payload))
            if method == "GET":
                if zone_directory_settings["get_failures"] > 0:
                    zone_directory_settings["get_failures"] -= 1
                    route.fulfill(
                        status=502,
                        content_type="application/json",
                        body=json.dumps({"detail": "模拟设置读取失败"}),
                    )
                    return
                body = {
                    "auto_sync_enabled": zone_directory_settings[
                        "auto_sync_enabled"
                    ],
                    "auto_sync_interval_minutes": zone_directory_settings[
                        "auto_sync_interval_minutes"
                    ],
                    "sync_account_workers": zone_directory_settings[
                        "sync_account_workers"
                    ],
                    "sync_request_interval": zone_directory_settings[
                        "sync_request_interval"
                    ],
                    "updated_at": zone_directory_settings["updated_at"],
                }
            elif method == "PUT":
                if zone_directory_settings["put_failures"] > 0:
                    zone_directory_settings["put_failures"] -= 1
                    route.fulfill(
                        status=502,
                        content_type="application/json",
                        body=json.dumps({"detail": "模拟设置保存失败"}),
                    )
                    return
                if (
                    "auto_sync_enabled" not in payload
                    or "auto_sync_interval_minutes" not in payload
                    or "sync_account_workers" not in payload
                    or "sync_request_interval" not in payload
                ):
                    route.fulfill(
                        status=422,
                        content_type="application/json",
                        body=json.dumps(
                            {"detail": "请求参数格式错误：字段缺失"}
                        ),
                    )
                    return
                minutes = payload.get("auto_sync_interval_minutes")
                workers = payload.get("sync_account_workers")
                interval = payload.get("sync_request_interval")
                if (
                    isinstance(minutes, bool)
                    or not isinstance(minutes, int)
                    or minutes < 5
                    or minutes > 1440
                ):
                    route.fulfill(
                        status=400,
                        content_type="application/json",
                        body=json.dumps(
                            {"detail": "自动拉取间隔需为 5~1440 分钟"}
                        ),
                    )
                    return
                if (
                    isinstance(workers, bool)
                    or not isinstance(workers, int)
                    or workers < 1
                    or workers > 20
                ):
                    route.fulfill(
                        status=400,
                        content_type="application/json",
                        body=json.dumps(
                            {"detail": "同步账号并发需为 1~20 的整数"}
                        ),
                    )
                    return
                if (
                    isinstance(interval, bool)
                    or not isinstance(interval, (int, float))
                    or interval < 0.1
                    or interval > 5
                ):
                    route.fulfill(
                        status=400,
                        content_type="application/json",
                        body=json.dumps(
                            {"detail": "账号内请求间隔需为 0.1~5 秒"}
                        ),
                    )
                    return
                zone_directory_settings["auto_sync_enabled"] = bool(
                    payload.get("auto_sync_enabled")
                )
                zone_directory_settings["auto_sync_interval_minutes"] = minutes
                zone_directory_settings["sync_account_workers"] = int(workers)
                zone_directory_settings["sync_request_interval"] = float(
                    interval
                )
                zone_directory_settings["updated_at"] = (
                    "2026-12-25T10:00:00.000+00:00"
                )
                body = {
                    "auto_sync_enabled": zone_directory_settings[
                        "auto_sync_enabled"
                    ],
                    "auto_sync_interval_minutes": zone_directory_settings[
                        "auto_sync_interval_minutes"
                    ],
                    "sync_account_workers": zone_directory_settings[
                        "sync_account_workers"
                    ],
                    "sync_request_interval": zone_directory_settings[
                        "sync_request_interval"
                    ],
                    "updated_at": zone_directory_settings["updated_at"],
                }
            else:
                route.fulfill(
                    status=405,
                    content_type="application/json",
                    body=json.dumps({"detail": "method not allowed"}),
                )
                return
        elif path.endswith("/api/v1/zones/directory/export-offline.csv") and method == "GET":
            directory_offline_csv_response(route, query)
            return
        elif path.endswith("/api/v1/zones/directory/export-offline-selected.csv") and method == "POST":
            directory_requests.append(("POST", path, {}))
            directory_offline_selected_response(
                route, json.loads(request.post_data or "{}")
            )
            return
        elif path.endswith("/api/v1/zones/directory.csv") and method == "GET":
            directory_requests.append(("GET", path, {"query": query}))
            directory_csv_response(route, query)
            return
        elif path.endswith("/api/v1/zones/directory/sync/cancel") and method == "POST":
            directory_requests.append(("POST", path, {}))
            current = directory_state["sync"]
            if not current or current.get("status") not in {"pending", "running", "cancelling"}:
                route.fulfill(
                    status=409,
                    content_type="application/json",
                    body=json.dumps({"detail": "当前没有可取消的同步任务"}),
                )
                return
            if current["status"] != "cancelling":
                current["status"] = "cancelling"
                current["can_cancel"] = False
                current.setdefault("events", []).append(
                    {
                        "ts": "2026-11-15T17:00:02+08:00",
                        "level": "warning",
                        "account": "",
                        "message": "已请求取消，等待进行中的账号读取返回",
                    }
                )
            body = current
        elif path.endswith("/api/v1/zones/directory/sync") and method == "GET":
            directory_requests.append(("GET", path, {}))
            body = directory_sync_snapshot()
        elif path.endswith("/api/v1/zones/directory/sync") and method == "POST":
            payload = json.loads(request.post_data or "{}")
            directory_requests.append(("POST", path, payload))
            current = directory_state["sync"]
            if current and current.get("status") in {"pending", "running", "cancelling"}:
                body = current
            else:
                names = [
                    str(item.get("name") or "unknown")
                    for item in ACCOUNTS["items"]
                ]
                requested = [
                    str(name).strip()
                    for name in (payload.get("accounts") or [])
                    if str(name).strip()
                ]
                targets = [
                    name for name in names if not requested or name in requested
                ]
                if payload.get("stale_only"):
                    targets = [
                        name
                        for name in targets
                        if directory_state["account_state"]
                        .get(name, {})
                        .get("needs_sync", False)
                    ]
                    if not targets:
                        body = directory_sync_snapshot()
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps(body),
                        )
                        return
                directory_state["counter"] += 1
                sync_id = f"zs-{directory_state['counter']:04d}"
                rows = []
                for name in targets:
                    zones = directory_zone_rows(name)
                    rows.append(
                        {
                            "account": name,
                            "status": "done",
                            "zones_total": len(zones),
                            "error": "",
                            "error_kind": "",
                            "retryable": False,
                            "attempts": 0,
                            "retry_delay": 0.0,
                            "retry_until": "",
                            "retry_kind": "",
                            "started_at": "2026-11-15T17:00:01+08:00",
                            "finished_at": "2026-11-15T17:00:02+08:00",
                            "elapsed_ms": 1200,
                        }
                    )
                directory_state["revision"] += 1
                directory_state["account_state"] = {}
                directory_state["sync"] = {
                    "sync_id": sync_id,
                    "status": "done",
                    "stale_only": bool(payload.get("stale_only")),
                    "params": {
                        "account_workers": 4,
                        "interval": 0.5,
                        "max_retries": 5,
                    },
                    "accounts_total": len(rows),
                    "accounts_finished": len(rows),
                    "accounts_done": len(rows),
                    "accounts_failed": 0,
                    "accounts_cancelled": 0,
                    "zones_total": sum(
                        row["zones_total"] for row in rows
                    ),
                    "retryable_failed": 0,
                    "in_flight": [],
                    "can_cancel": False,
                    "can_retry": False,
                    "accounts": rows,
                    "events": [
                        {
                            "ts": "2026-11-15T17:00:00+08:00",
                            "level": "info",
                            "account": "",
                            "message": f"同步任务已创建，目标 {len(rows)} 个账号",
                        },
                        {
                            "ts": "2026-11-15T17:00:02+08:00",
                            "level": "success",
                            "account": "",
                            "message": f"同步完成：{len(rows)}/{len(rows)} 个账号，共 {sum(row['zones_total'] for row in rows)} 个域名",
                        },
                    ],
                    "error": "",
                    "started_at": "2026-11-15T17:00:01+08:00",
                    "finished_at": "2026-11-15T17:00:02+08:00",
                    "elapsed_ms": 1200,
                    "revision": directory_state["revision"],
                }
                body = directory_state["sync"]
        elif path.endswith("/api/v1/zones/directory/match") and method == "POST":
            payload = json.loads(request.post_data or "{}")
            directory_match_state["requests"].append(payload)
            if directory_match_state["mode"] == "error":
                route.fulfill(
                    status=400,
                    content_type="application/json",
                    body=json.dumps({"detail": "模拟匹配失败"}),
                )
                return
            override = directory_match_state["response"]
            if override is None:
                override = {
                    "revision": directory_state["revision"],
                    "scope": "all",
                    "account": "",
                    "normalize": True,
                    "accounts_total": 1,
                    "accounts_cached_total": 1,
                    "unsynced_accounts": [],
                    "entries_total": 0,
                    "account_entries_total": 0,
                    "duplicate_total": 0,
                    "invalid_total": 0,
                    "invalid_items": [],
                    "matched_entries_total": 0,
                    "matched_total": 0,
                    "items": [],
                    "missing": [],
                }
            body = dict(override)
            body["scope"] = "account" if payload.get("scope") == "account" else "all"
            body["account"] = (
                str(payload.get("account") or "")
                if body["scope"] == "account"
                else ""
            )
            body["normalize"] = bool(payload.get("normalize", True))
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(body),
            )
            return
        elif path.endswith("/api/v1/zones/directory") and method == "GET":
            directory_requests.append(("GET", path, {}))
            body = directory_snapshot_body()
        elif path.startswith("/api/v1/zones/list-removal"):
            status_code, body = list_api(method, path, request)
            if status_code != 200:
                route.fulfill(
                    status=status_code,
                    content_type="application/json",
                    body=json.dumps(body),
                )
                return
        elif path.startswith("/api/v1/zones/moved-removal-tasks"):
            status_code, body = moved_api(method, path, request)
            if status_code != 200:
                route.fulfill(
                    status=status_code,
                    content_type="application/json",
                    body=json.dumps(body),
                )
                return
        elif path.startswith("/api/v1/zones/batch-tasks"):
            status_code, body = zb_api(method, path, request)
            if status_code != 200:
                route.fulfill(
                    status=status_code,
                    content_type="application/json",
                    body=json.dumps(body),
                )
                return
        elif path.endswith("/api/v1/zones/activation-check") and method == "POST":
            payload = json.loads(request.post_data or "{}")
            activation_requests.append(payload)
            if activation_failures["remaining"] > 0:
                activation_failures["remaining"] -= 1
                route.fulfill(
                    status=502,
                    content_type="application/json",
                    body=json.dumps({"detail": "模拟催激活失败"}),
                )
                return
            body = {
                "account": payload.get("account"),
                "zone": payload.get("zone"),
                "triggered": True,
            }
        elif path.endswith("/api/v1/zones/delete") and method == "POST":
            payload = json.loads(request.post_data or "{}")
            zone_delete_requests.append(payload)
            delete_name = str(payload.get("zone") or "")
            existing_zone = next(
                (z for z in ZONES["items"] if z["name"] == delete_name), None
            )
            if existing_zone is None:
                route.fulfill(
                    status=404,
                    content_type="application/json",
                    body=json.dumps({"detail": f"域名不在该账号中: {delete_name}"}),
                )
                return
            if delete_name in zone_delete_fail_zones:
                route.fulfill(
                    status=502,
                    content_type="application/json",
                    body=json.dumps({"detail": "模拟移除失败"}),
                )
                return
            ZONES["items"] = [
                z for z in ZONES["items"] if z["name"] != delete_name
            ]
            ZONES["total"] = len(ZONES["items"])
            body = {
                "account": payload.get("account"),
                "zone": delete_name,
                "zone_id": existing_zone.get("id", ""),
                "deleted": True,
            }
        elif path.endswith("/api/v1/zones"):
            body = ZONES
        elif path.endswith("/api/v1/records/refresh") and method == "POST":
            body = {"account": "t1", "zone": "example.com", "refreshed": True}
        elif path.endswith("/api/v1/records/selection") and method == "GET":
            records_state["selection_requests"].append(
                {
                    "keys": sorted(query.keys()),
                    "query": {key: list(values) for key, values in query.items()},
                }
            )
            if records_state["selection_fail_remaining"] > 0:
                records_state["selection_fail_remaining"] -= 1
                route.fulfill(
                    status=502,
                    content_type="application/json",
                    body=json.dumps({"detail": "模拟选择快照失败"}),
                )
                return
            mode = records_state["mode"]
            if mode in {"limit", "server"}:
                rows = filter_state_records(
                    records_state["rows_by_mode"][mode], query
                )
            else:
                rows = filter_state_records(RECORDS["items"], query)
            body = {
                "account": query.get("account", ["t1"])[0],
                "zone": query.get("zone", ["example.com"])[0],
                "total": len(rows),
                "items": rows,
            }
        elif path.endswith("/api/v1/records") and method == "GET":
            if records_failures["remaining"] > 0:
                records_failures["remaining"] -= 1
                route.fulfill(
                    status=502,
                    content_type="application/json",
                    body=json.dumps({"detail": "模拟读取失败"}),
                )
                return
            mode = records_state["mode"]
            if mode in {"limit", "server"}:
                rows = filter_state_records(
                    records_state["rows_by_mode"][mode], query
                )
                account = query.get("account", ["t1"])[0]
                zone = query.get("zone", ["example.com"])[0]
                if str(query.get("all", ["false"])[0]).lower() == "true":
                    body = {
                        "total": len(rows),
                        "page": 1,
                        "per_page": len(rows) or 1,
                        "items": rows,
                        "truncated": False,
                        "account": account,
                        "zone": zone,
                    }
                else:
                    page = max(1, int(query.get("page", ["1"])[0]))
                    per_page = max(
                        1, min(200, int(query.get("per_page", ["50"])[0]))
                    )
                    start = (page - 1) * per_page
                    body = {
                        "total": len(rows),
                        "page": page,
                        "per_page": per_page,
                        "items": rows[start : start + per_page],
                        "account": account,
                        "zone": zone,
                    }
            else:
                records = RECORDS
                wanted = query.get("type", ["ALL"])[0]
                if wanted != "ALL":
                    records = {
                        **RECORDS,
                        "items": [r for r in RECORDS["items"] if r["type"] == wanted],
                    }
                body = records
        elif path.endswith("/api/v1/records") and method == "PATCH":
            body = {"status": "updated", "message": "已更新"}
        elif path.endswith("/api/v1/records") and method == "POST":
            record_posts.append(json.loads(request.post_data or "{}"))
            body = {"status": "added", "message": "已添加"}
        elif path.endswith("/api/v1/records/bulk-update"):
            bulk_update_posts.append(json.loads(request.post_data or "{}"))
            body = {"updated": ["r1", "r2"], "failed": [], "total": 2}
        elif path.endswith("/api/v1/records/bulk-delete"):
            body = {"deleted": [{"id": "r1"}], "failed": [], "total": 1}
        elif path.endswith("/api/v1/records/import"):
            payload = json.loads(request.post_data or "{}")
            body = (
                {"checked": len(payload.get("records", [])), "errors": [], "failed": [], "total": 0}
                if payload.get("dry_run")
                else {
                    "added": 1,
                    "updated": 0,
                    "unchanged": 0,
                    "failed": [],
                    "errors": [],
                    "total": 1,
                }
            )
        elif path.endswith("/api/v1/email-routing/addresses") and method == "GET":
            account_name = query.get("account", [""])[0]
            wanted = query.get("email", [""])[0].strip().lower()
            target = next(
                (
                    item
                    for item in email_addresses
                    if item["email"].lower() == wanted
                ),
                None,
            )
            body = {
                "account": account_name,
                "account_email": str(
                    email_control.get("account_email") or ""
                ).strip().lower(),
                "total": len(email_addresses),
                "items": email_addresses,
                "target": target,
            }
        elif path.endswith("/api/v1/email-routing/status"):
            zone_name = query.get("zone", ["example.com"])[0]
            body = {
                **copy.deepcopy(email_status),
                "account": query.get("account", [""])[0],
                "zone": zone_name,
                "zone_id": "z2" if zone_name == "shop.example.net" else "z1",
            }
        elif path.endswith("/api/v1/email-routing/addresses") and method == "POST":
            payload = json.loads(request.post_data or "{}")
            account_name = str(payload.get("account", ""))
            wanted = str(payload.get("email", "")).strip().lower()
            email_control["requests"].append(
                {"method": method, "path": path, "payload": payload}
            )
            existing = next(
                (
                    item
                    for item in email_addresses
                    if item["email"].lower() == wanted
                ),
                None,
            )
            if existing is not None:
                body = {
                    "account": account_name,
                    "email": wanted,
                    "found": True,
                    "verified": bool(existing["verified"]),
                    "created": False,
                    "message": "目标邮箱已存在；请检查验证状态。",
                }
            else:
                account_email = str(
                    email_control.get("account_email") or ""
                ).strip().lower()
                auto_verified = bool(
                    email_control.get("auto_verify_account_email")
                    and account_email
                    and wanted == account_email
                )
                item = {
                    "id": f"a{len(email_addresses) + 1}",
                    "email": wanted,
                    "verified": auto_verified,
                    "created": "",
                    "modified": "",
                }
                email_addresses.append(item)
                body = {
                    "account": account_name,
                    "email": wanted,
                    "found": True,
                    "verified": auto_verified,
                    "created": True,
                    "message": (
                        "已添加账号注册邮箱，Cloudflare 已自动标记验证通过。"
                        if auto_verified
                        else "已添加目标邮箱，Cloudflare 已发送验证邮件。"
                    ),
                }
        elif path.endswith("/api/v1/email-routing/complete"):
            payload = json.loads(request.post_data or "{}")
            target_email = str(payload.get("email", ""))
            email_control["requests"].append(
                {"method": method, "path": path, "payload": payload}
            )
            email_status["routing_enabled"] = True
            email_status["catch_all"] = {
                "enabled": True,
                "forward_to": [target_email],
                "name": "catch-all",
                "action_type": "forward",
            }
            body = {
                "account": str(payload.get("account", "")),
                "zone": str(payload.get("zone", "")),
                "email": target_email,
                "status": "ok",
                "message": f"邮箱转发已配置到 {target_email}",
                "records": ["MX example.com: ok"],
            }
        elif path.endswith("/api/v1/email-routing/disable") and method == "POST":
            payload = json.loads(request.post_data or "{}")
            email_control["requests"].append(
                {"method": method, "path": path, "payload": payload}
            )
            if int(email_control.get("fail_disable_remaining") or 0) > 0:
                email_control["fail_disable_remaining"] -= 1
                route.fulfill(
                    status=502,
                    content_type="application/json",
                    body=json.dumps({"detail": "模拟停用失败，请稍后重试"}),
                )
                return
            changed = bool(email_status.get("routing_enabled"))
            email_status["routing_enabled"] = False
            body = {
                "account": str(payload.get("account", "")),
                "zone": str(payload.get("zone", "example.com")),
                "changed": changed,
                "message": (
                    "已停用 Email Routing，并移除 Cloudflare 管理的路由 DNS 记录"
                    if changed
                    else "Email Routing 当前未启用，无需停用"
                ),
            }
        elif path.endswith("/api/v1/email-routing/settings") and method == "PUT":
            payload = json.loads(request.post_data or "{}")
            email_control["requests"].append(
                {"method": method, "path": path, "payload": payload}
            )
            if int(email_control.get("fail_settings_remaining") or 0) > 0:
                email_control["fail_settings_remaining"] -= 1
                route.fulfill(
                    status=502,
                    content_type="application/json",
                    body=json.dumps({"detail": "模拟子地址设置保存失败"}),
                )
                return
            email_status["support_subaddress"] = bool(
                payload.get("support_subaddress")
            )
            body = {
                "account": str(payload.get("account", "")),
                "zone": str(payload.get("zone", "example.com")),
                "enabled": bool(email_status.get("routing_enabled")),
                "support_subaddress": bool(
                    email_status.get("support_subaddress")
                ),
                "settings_status": str(
                    email_status.get("settings_status") or "ready"
                ),
            }
        elif path.endswith("/api/v1/email-routing/catch-all") and method == "PUT":
            payload = json.loads(request.post_data or "{}")
            email_control["requests"].append(
                {"method": method, "path": path, "payload": payload}
            )
            if bool(payload.get("enabled")):
                target = str(payload.get("email", "")).strip()
                email_status["catch_all"] = {
                    "enabled": True,
                    "forward_to": [target],
                    "name": "catch-all",
                    "action_type": "forward",
                }
                message = f"catch-all 已启用并转发到 {target}"
            else:
                current = copy.deepcopy(email_status.get("catch_all") or {})
                current["enabled"] = False
                current.setdefault("forward_to", [])
                current.setdefault("name", "catch-all")
                current.setdefault("action_type", "")
                email_status["catch_all"] = current
                message = "catch-all 已停用（保留现有动作）"
            body = {
                "account": str(payload.get("account", "")),
                "zone": str(payload.get("zone", "example.com")),
                "catch_all": email_status["catch_all"],
                "message": message,
            }
        elif (
            path.endswith("/api/v1/email-routing/rules") and method == "POST"
        ):
            payload = json.loads(request.post_data or "{}")
            email_control["requests"].append(
                {"method": method, "path": path, "payload": payload}
            )
            zone_name = str(payload.get("zone", "example.com")).strip().lower()
            raw_address = str(payload.get("address", "")).strip().lower()
            address = (
                raw_address
                if "@" in raw_address
                else f"{raw_address}@{zone_name}"
            )
            if any(
                str(rule.get("address", "")).strip().lower() == address
                for rule in email_status.get("rules", [])
            ):
                route.fulfill(
                    status=400,
                    content_type="application/json",
                    body=json.dumps(
                        {"detail": f"该收件地址已存在转发规则：{address}"}
                    ),
                )
                return
            target = str(payload.get("forward_to", "")).strip().lower()
            email_control["rule_seq"] = int(
                email_control.get("rule_seq") or 100
            ) + 1
            rule_id = f"rule-{email_control['rule_seq']}"
            rule = {
                "id": rule_id,
                "name": str(payload.get("name") or "").strip()
                or f"forward {address} to {target}",
                "enabled": bool(payload.get("enabled", True)),
                "matcher_type": "literal",
                "address": address,
                "action_type": "forward",
                "forward_to": [target],
                "source": "api",
                "priority": 10,
                "editable": True,
                "read_only_reason": "",
            }
            email_status.setdefault("rules", []).append(rule)
            body = {
                "account": str(payload.get("account", "")),
                "zone": zone_name,
                "rule": rule,
                "message": f"已创建转发规则 {address} → {target}",
            }
        elif (
            "/api/v1/email-routing/rules/" in path
            and method == "PUT"
        ):
            payload = json.loads(request.post_data or "{}")
            email_control["requests"].append(
                {"method": method, "path": path, "payload": payload}
            )
            rule_id = path.split("/api/v1/email-routing/rules/", 1)[1]
            rules = email_status.setdefault("rules", [])
            rule = next(
                (item for item in rules if item.get("id") == rule_id), None
            )
            if rule is None:
                route.fulfill(
                    status=404,
                    content_type="application/json",
                    body=json.dumps({"detail": f"路由规则不存在: {rule_id}"}),
                )
                return
            if not rule.get("editable"):
                route.fulfill(
                    status=400,
                    content_type="application/json",
                    body=json.dumps(
                        {
                            "detail": "规则不可修改："
                            + str(rule.get("read_only_reason") or "该规则只读")
                        }
                    ),
                )
                return
            zone_name = str(payload.get("zone", "example.com")).strip().lower()
            if payload.get("address") is not None:
                raw_address = str(payload.get("address", "")).strip().lower()
                rule["address"] = (
                    raw_address
                    if "@" in raw_address
                    else f"{raw_address}@{zone_name}"
                )
            if payload.get("forward_to") is not None:
                rule["forward_to"] = [
                    str(payload.get("forward_to", "")).strip().lower()
                ]
            if payload.get("enabled") is not None:
                rule["enabled"] = bool(payload.get("enabled"))
            body = {
                "account": str(payload.get("account", "")),
                "zone": zone_name,
                "rule": rule,
                "message": f"已保存转发规则 {rule['address']}",
            }
        elif (
            "/api/v1/email-routing/rules/" in path
            and method == "DELETE"
        ):
            rule_id = path.split("/api/v1/email-routing/rules/", 1)[1]
            account_name = query.get("account", [""])[0]
            zone_name = query.get("zone", ["example.com"])[0]
            email_control["requests"].append(
                {
                    "method": method,
                    "path": path,
                    "payload": {"account": account_name, "zone": zone_name},
                }
            )
            rules = email_status.setdefault("rules", [])
            rule = next(
                (item for item in rules if item.get("id") == rule_id), None
            )
            if rule is None:
                route.fulfill(
                    status=404,
                    content_type="application/json",
                    body=json.dumps({"detail": f"路由规则不存在: {rule_id}"}),
                )
                return
            if not rule.get("editable"):
                route.fulfill(
                    status=400,
                    content_type="application/json",
                    body=json.dumps(
                        {
                            "detail": "规则不可删除："
                            + str(rule.get("read_only_reason") or "该规则只读")
                        }
                    ),
                )
                return
            label = str(rule.get("address") or rule_id)
            email_status["rules"] = [
                item for item in rules if item.get("id") != rule_id
            ]
            body = {
                "account": account_name,
                "zone": zone_name,
                "id": rule_id,
                "deleted": True,
                "message": f"已删除转发规则 {label}",
            }
        elif path.endswith("/api/v1/jobs") and method == "GET":
            body = {"jobs": [*extra_jobs, JOB, PREVIEW_JOB]}
        elif path.endswith("/api/v1/jobs") and method == "POST":
            job_posts.append(json.loads(request.post_data or "{}"))
            body = {"job_id": "job-9002"}
        elif path.endswith("/api/v1/jobs/job-9002/execute") and method == "POST":
            if not any(job.get("job_id") == "job-9003" for job in extra_jobs):
                extra_jobs.insert(
                    0,
                    {
                        **PREVIEW_JOB,
                        "job_id": "job-9003",
                        "id": "job-9003",
                        "kind": "execute",
                        "label": "执行 update",
                        "dry_run": False,
                        "verdict": ["[VERDICT] 执行完成：更新 3 条记录"],
                    },
                )
            body = {"job_id": "job-9003"}
        elif path.endswith("/api/v1/jobs/job-9003") and method == "GET":
            body = next(
                (job for job in extra_jobs if job.get("job_id") == "job-9003"),
                {**PREVIEW_JOB, "job_id": "job-9003", "id": "job-9003", "kind": "execute"},
            )
        elif path.endswith("/api/v1/jobs/job-9003/logs"):
            body = {
                "job_id": "job-9003",
                "total": 1,
                "offset": 0,
                "logs": ["[job] job-9003 执行完成"],
                "events": [
                    {
                        "ts": "2026-11-16T10:00:03+00:00",
                        "level": "success",
                        "title": "任务完成",
                        "detail": "更新 3 条记录",
                        "account": "t1",
                        "zone": "example.com",
                        "meta": {},
                    }
                ],
            }
        elif path.endswith("/api/v1/jobs/job-9002/results"):
            body = {
                "total": len(PREVIEW_RESULTS),
                "page": int(query.get("page", ["1"])[0]),
                "per_page": int(query.get("per_page", ["50"])[0]),
                "items": PREVIEW_RESULTS,
            }
        elif path.endswith("/api/v1/jobs/job-9002/logs"):
            body = {
                "job_id": "job-9002",
                "total": 2,
                "offset": 0,
                "logs": ["[job] job-9002 已创建", "[progress] 3/3"],
                "events": [
                    {
                        "ts": "2026-11-16T10:00:00+00:00",
                        "level": "info",
                        "title": "任务开始",
                        "detail": "Cloudflare DNS 预览任务",
                        "account": "t1",
                        "zone": "example.com",
                        "meta": {"dry_run": "True"},
                    },
                    {
                        "ts": "2026-11-16T10:00:02+00:00",
                        "level": "success",
                        "title": "账号完成",
                        "detail": "",
                        "account": "t1",
                        "zone": "example.com",
                        "meta": {"updated": "3", "errors": "0"},
                    },
                ],
            }
        elif path.endswith("/api/v1/jobs/job-9002/exports"):
            body = {"job_id": "job-9002", "total": 0, "items": []}
        elif path.endswith("/api/v1/jobs/job-9002"):
            body = PREVIEW_JOB
        elif path.endswith("/api/v1/jobs/job-9001/logs"):
            body = {
                "job_id": "job-9001",
                "total": 1,
                "offset": 0,
                "logs": ["[job] running"],
                "events": [
                    {
                        "ts": "2026-11-16T10:00:00+00:00",
                        "level": "info",
                        "title": "任务开始",
                        "detail": "执行任务运行中",
                        "account": "t1",
                        "zone": "example.com",
                        "meta": {},
                    }
                ],
            }
        elif path.endswith("/api/v1/jobs/job-9001"):
            body = JOB
        elif path.endswith("/api/v1/jobs/job-9001/execute"):
            body = {"job_id": "job-9003"}
        elif path.endswith("/api/v1/jobs/job-9001/rerun"):
            body = {"job_id": "job-9004"}
        elif path.endswith("/api/v1/history"):
            body = {"items": HISTORY, "total": len(HISTORY), "limit": 50, "offset": 0}
        elif path.endswith("/api/v1/audit"):
            body = {"items": AUDIT, "total": len(AUDIT), "limit": 50, "offset": 0}
        elif path.endswith("/api/v1/find/domains-preview") and method == "POST":
            raw_text = request.post_data or ""
            find_batch_preview_posts.append(raw_text)
            preview = find_preview_body(raw_text)
            if preview["domains_total"] > 200:
                route.fulfill(
                    status=400,
                    content_type="application/json",
                    body=json.dumps(
                        {"detail": "域名数量超出上限（最多 200 个）"}
                    ),
                )
                return
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        key: value
                        for key, value in preview.items()
                        if not key.startswith("_")
                    }
                ),
            )
            return
        elif (
            path.endswith("/api/v1/find/batch-scans") and method == "POST"
        ):
            payload = json.loads(request.post_data or "{}")
            find_batch_posts.append(payload)
            parsed = find_preview_body(str(payload.get("text") or ""))
            scenario = find_batch_state.get("next_scenario", "normal")
            find_batch_state.update(
                {
                    "scenario": scenario,
                    "next_scenario": "normal",
                    "polls": 0,
                    "domains": parsed["_domains"] or ["example.com"],
                    "duplicate_total": parsed["duplicate_total"],
                    "invalid_total": parsed["invalid_total"],
                    "stop_on_first": bool(payload.get("stop_on_first", True)),
                    "continued": False,
                    "scan_id": "fb-9001",
                }
            )
            body = find_running_snapshot()
        elif (
            path.endswith("/api/v1/find/batch-scans/fb-9001")
            and method == "GET"
        ):
            find_batch_state["polls"] += 1
            scenario = find_batch_state["scenario"]
            if scenario == "cancel":
                body = find_running_snapshot()
            elif scenario == "cancelled":
                body = find_cancelled_snapshot()
            elif find_batch_state.get("continued"):
                body = find_continued_snapshot()
            elif find_batch_state["polls"] == 1:
                body = find_running_snapshot()
            else:
                body = find_final_snapshot()
        elif (
            path.endswith("/api/v1/find/batch-scans/fb-9001/continue")
            and method == "POST"
        ):
            find_batch_continue_posts.append(1)
            find_batch_state["continued"] = True
            find_batch_state["polls"] = 0
            body = find_continued_snapshot()
        elif (
            path.endswith("/api/v1/find/batch-scans/fb-9001/cancel")
            and method == "POST"
        ):
            find_batch_cancel_posts.append(1)
            find_batch_state["scenario"] = "cancelled"
            body = find_cancelled_snapshot()
        elif path.endswith("/api/v1/find/batch-scans/fb-expired"):
            route.fulfill(
                status=404,
                content_type="application/json",
                body=json.dumps({"detail": "扫描不存在: fb-expired"}),
            )
            return
        elif path.endswith("/api/v1/find/batch-scans/fb-offline"):
            route.abort()
            return
        elif path.endswith("/api/v1/whitelist-upload"):
            body = {
                "path": "/tmp/w.txt",
                "count": 2,
                "domains": ["example.com", "shop.example.net"],
            }
        elif path.endswith("/api/v1/resume-upload"):
            body = {"path": "/tmp/r.csv", "rows": 1, "zones": ["example.com"]}
        else:
            errors.append(f"not mocked: {method} {path}")
            route.fulfill(
                status=404,
                content_type="application/json",
                body=json.dumps({"detail": f"not mocked: {method} {path}"}),
            )
            return
        route.fulfill(
            status=200, content_type="application/json", body=json.dumps(body)
        )

    return SimpleNamespace(**locals())
