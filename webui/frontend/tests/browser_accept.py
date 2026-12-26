# -*- coding: utf-8 -*-
"""WebUI 浏览器验收：真实 FastAPI 静态托管 + Playwright 拦截 API 契约。

不访问 Cloudflare：所有 /api/v1 请求由 Playwright 用固定 JSON 响应。
覆盖：默认不选账号/不读取域名、顶栏账号与域名选择器分离并按需读取、加载态（域名选择器/管理页骨架、刷新保留旧数据、批量建域/设代理/预览执行忙态）、侧栏域名二级菜单默认折叠、从侧栏直接建 zone 不加载已有域名、
记录按总量分档（小 zone 本地、大 zone 服务端分页）、两态排序与工具栏重置、列宽键盘调整/还原/刷新持久化、复选框单元格无省略号、
搜索、预览真实结果、任务详情、单条编辑、批量内容/删除、侧栏高级工具分区与查找/历史/上传、查找命中详情弹窗（Zone 信息、DNS 记录加载/失败重试、390 无横滚）、
邮箱转发目标验证/完成 catch-all、Provision/Inspector 仅选已验证目标、域名管理批量建 zone 与 NS 结果、域名表排序/列宽与粘性列/布局量测、域名列表勾选与批量复制 NS/导出所选/批量催激活/移除域名（刷新后恢复勾选、二次确认、多域名弹窗列表滚动、并发移除请求与并发槽位/状态展示、进度动画、部分失败重试与行淡出）、跨账号域名目录与同步（缓存行先展示、stale_only 自动同步、并发槽位与账号明细、部分失败重试只提交失败账号、取消与重新同步、终态自动收起、账号列与本地分页、跨页选择、全部/所选 CSV、顶栏“当前账号/全部账号”跨账号选择、跨账号批量催激活与移除并发槽位/部分失败重试/`zone_id` 冲突提示、390 容器横滚与减少动效）、跨账号待迁移域名移除（范围选择当前账号/全部账号、最多 4 个账号并行扫描与并发槽位、账号扫描明细表与待迁移数量、扫描中实时发现表格与序号、扫描/删除进度日志、账号勾选与失败账号提示、勾选/全选、更换范围、390 预览、删除进行中并发槽位与紧凑明细表、状态变化跳过与部分失败重试、取消、刷新恢复与服务重启失效提示）、侧栏默认展开/页脚收起/Rail 悬停与键盘临时展开/Esc/快捷键、
390 窄屏无横滚与零 pageerror。
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)
START_PY = os.path.join(ROOT, "start_web_ui.py")
DIST = os.path.join(ROOT, "webui", "frontend", "dist", "index.html")
DETAIL_CSV_FIELDNAMES = [
    "account",
    "account_email",
    "name",
    "status",
    "zone_id",
    "nameservers",
    "cf_account_id",
    "cf_account_name",
    "plan_name",
    "zone_type",
    "paused",
    "development_mode",
    "created_on",
    "activated_on",
    "modified_on",
    "original_name_servers",
    "email_routing_enabled",
    "catch_all_enabled",
    "catch_all_forward_to",
    "email_routing_error",
    "source",
    "synced_at",
    "exported_at",
    "error",
]
OFFLINE_EMAIL_NOTE = "离线导出不包含邮箱转发信息"
DETAIL_EXPORTED_AT = "2026-11-15T17:00:05.000+00:00"

ACCOUNTS = {
    "items": [
        {
            "name": "t1",
            "auth": "token",
            "email": "不可用",
            "secret": "secr...",
            "has_secret": True,
        }
    ]
}
ZONES = {
    "total": 2,
    "page": 1,
    "per_page": 200,
    "items": [
        {
            "name": "example.com",
            "status": "active",
            "id": "z1",
            "name_servers": ["ns1.example.com", "ns2.example.com"],
        },
        {
            "name": "shop.example.net",
            "status": "active",
            "id": "z2",
            "name_servers": ["ns1.example.net", "ns2.example.net"],
        },
    ],
    "account": "t1",
}
RECORDS = {
    "total": 3,
    "page": 1,
    "per_page": 50,
    "items": [
        {
            "id": "r1",
            "type": "A",
            "name": "example.com",
            "content": "203.0.113.10",
            "ttl": 1,
            "proxied": True,
            "comment": "",
            "priority": None,
        },
        {
            "id": "r2",
            "type": "A",
            "name": "www.example.com",
            "content": "203.0.113.10",
            "ttl": 1,
            "proxied": True,
            "comment": "",
            "priority": None,
        },
        {
            "id": "r3",
            "type": "CNAME",
            "name": "api.example.com",
            "content": "origin.example.net",
            "ttl": 300,
            "proxied": False,
            "comment": "api",
            "priority": None,
        },
    ],
    "account": "t1",
    "zone": "example.com",
}
JOB = {
    "job_id": "job-9001",
    "id": "job-9001",
    "label": "预览 update",
    "kind": "preview",
    "mode": "update",
    "status": "running",
    "accounts_done": 0,
    "accounts_total": 1,
    "current_account": "t1",
    "account_status": {"t1": "running"},
    "zone_summary": {"t1": {"total": 1, "done": 0}},
    "result_count": 0,
    "failure_count": 0,
    "anomaly_count": 0,
    "dry_run": True,
    "scope": {
        "accounts": ["t1"],
        "domains": ["example.com"],
        "whitelist_count": 0,
        "add_domain": None,
        "delete_ip": None,
    },
    "exit_code": None,
    "error": "",
    "created_at": "2026-11-15T17:00:00+08:00",
    "finished_at": "",
    "verdict": [],
}
PREVIEW_JOB = {
    **JOB,
    "job_id": "job-9002",
    "id": "job-9002",
    "status": "done",
    "accounts_done": 1,
    "zone_summary": {"t1": {"total": 1, "done": 1}},
    "failure_count": 0,
    "result_count": 3,
    "finished_at": "2026-11-15T17:00:10+08:00",
    "verdict": ["预览完成：将更新 3 条记录"],
}
PREVIEW_RESULTS = [
    {
        "account": "t1",
        "zone": "example.com",
        "name": "example.com",
        "type": "A",
        "old": "203.0.113.10",
        "new": "198.51.100.77",
        "status": "dry_run_update",
        "message": "预览",
    },
    {
        "account": "t1",
        "zone": "example.com",
        "name": "www.example.com",
        "type": "A",
        "old": "203.0.113.10",
        "new": "198.51.100.77",
        "status": "dry_run_update",
        "message": "预览",
    },
    {
        "account": "t1",
        "zone": "example.com",
        "name": "api.example.com",
        "type": "CNAME",
        "old": "origin.example.net",
        "new": "198.51.100.77",
        "status": "dry_run_update",
        "message": "预览",
    },
]
HISTORY = [
    {
        "id": "job-9002",
        "mode": "update",
        "status": "done",
        "label": "预览 update x1账号",
        "accounts": "t1",
        "exit_code": 0,
        "created_at": "2026-11-15T17:00:00+08:00",
        "finished_at": "2026-11-15T17:00:10+08:00",
    },
    {
        "id": "job-9001",
        "mode": "update",
        "status": "failed",
        "label": "执行 update x1账号",
        "accounts": "t1",
        "exit_code": 1,
        "created_at": "2026-11-15T16:00:00+08:00",
        "finished_at": "2026-11-15T16:01:00+08:00",
    },
]
AUDIT = [
    {
        "id": 1,
        "ts": "2026-11-15T17:00:10+08:00",
        "kind": "bulk_update",
        "account": "t1",
        "detail": "example.com 更新 2 条，失败 0 条",
    }
]
META = {
    "version": "20260929",
    "speed_presets": {
        "eco": {"account_workers": 3, "workers": 2, "request_interval": 0.5}
    },
    "defaults": {},
    "dirs": {"backup_dir": "./cf_backup", "export_dir": "./cf_export"},
    "requires_auth": False,
    "config_path": os.path.join(
        os.path.expanduser("~"), "Desktop", "deploy_configs", "cf_config.csv"
    ).replace("\\", "/"),
    "proxy": {
        "mode": "round-robin",
        "count": 0,
        "total": 0,
        "enabled": False,
        "enabled_count": 0,
    },
}
EMAIL_ADDRESSES = [
    {
        "id": "a1",
        "email": "owner@example.com",
        "verified": True,
        "created": "",
        "modified": "",
    },
    {
        "id": "a2",
        "email": "pending@example.net",
        "verified": False,
        "created": "",
        "modified": "",
    },
]
EMAIL_STATUS = {
    "zone": "example.com",
    "zone_id": "z1",
    "zone_status": "active",
    "routing_enabled": True,
    "catch_all": {
        "enabled": False,
        "forward_to": [],
        "name": "catch-all",
    },
    "required_records": [
        {
            "type": "MX",
            "name": "example.com",
            "content": "route1.mx.cloudflare.net",
            "priority": 10,
        }
    ],
    "mx_records": [
        {
            "name": "example.com",
            "content": "route1.mx.cloudflare.net",
            "priority": 10,
        }
    ],
    "non_cloudflare_mx": [],
    "records_error": "",
}


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_ready(base: str, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base}/api/v1/meta", timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.4)
    raise RuntimeError("server not ready")


def main() -> None:
    if not os.path.exists(DIST):
        raise SystemExit(
            "缺少 dist/index.html：先执行 npm ci --prefix webui/frontend 与 "
            "npm --prefix webui/frontend run build"
        )
    from playwright.sync_api import sync_playwright

    shots = tempfile.mkdtemp(prefix="cf_ui_accept_")
    tmp = tempfile.mkdtemp(prefix="cf_ui_cfg_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as handle:
        handle.write('{"accounts":{"smoke":{"cf_api_token":"dummy"}}}')
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [
            sys.executable,
            "start_web_ui.py",
            "--port",
            str(port),
            "--config",
            cfg,
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    errors: list[str] = []
    expected_resource_errors = {"remaining": 0}
    email_addresses = [dict(item) for item in EMAIL_ADDRESSES]
    email_status = {
        **EMAIL_STATUS,
        "catch_all": {
            **EMAIL_STATUS["catch_all"],
            "forward_to": list(EMAIL_STATUS["catch_all"]["forward_to"]),
        },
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
    record_posts: list[dict] = []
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

    def directory_zone_rows(account: str) -> list[dict]:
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
            rows = directory_zone_rows(account)
            override = directory_state["account_state"].get(account, {})
            synced_at = override.get("synced_at", directory_synced_at())
            last_attempt_at = override.get("last_attempt_at", synced_at)
            last_error = override.get("last_error", "")
            stale = override.get("stale", False)
            needs_sync = override.get("needs_sync", False)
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
                    synced_at=synced.get(item["account"], ""),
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
                        item, synced_at=synced.get(account, "")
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
            "probe_mode": "head",
            "updated_at": "2026-12-24T00:00:00.000+00:00",
        },
        "proxies": [],
        "proxy_seq": 0,
        "runs": {},
        "active_run_id": None,
        "latest_run": None,
        "run_seq": 0,
        "run_scenario": "normal",
        "run_polls": 0,
        "stale_runs": set(),
        "histories": {},
        "requests": [],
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
        return {
            **settings,
            "next_run_at": (
                "2026-12-24T01:00:00.000+00:00"
                if settings["schedule_enabled"]
                else ""
            ),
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
            active_snapshot = site_probe_state["runs"][active_id]["snapshot"]
        return {
            "items": items,
            "counts": counts,
            "active_run": active_snapshot,
            "latest_run": site_probe_state["latest_run"],
            "settings": site_probe_settings_view(),
        }

    def site_probe_summary(snapshot: dict) -> dict:
        return {
            "run_id": snapshot["run_id"],
            "trigger": snapshot["trigger"],
            "status": snapshot["status"],
            "scope": snapshot["scope"],
            "egress_mode": snapshot["egress_mode"],
            "doh_provider": snapshot["doh_provider"],
            "probe_mode": snapshot["probe_mode"],
            "total": snapshot["total"],
            "counts": dict(snapshot["counts"]),
            "started_at": snapshot["started_at"],
            "finished_at": snapshot["finished_at"],
            "elapsed_ms": snapshot["elapsed_ms"],
            "error": snapshot["error"],
        }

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

    def site_probe_add_host(raw: str, note: str = "") -> tuple[dict | None, str]:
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
    ) -> dict:
        host = site["host"]
        probe_mode = str(run.get("probe_mode") or "standard")
        http_method = "GET" if probe_mode == "standard" else "HEAD"
        minimal = probe_mode == "minimal"
        reason_map = {
            "ok": (
                [
                    {
                        "code": "home_skipped",
                        "message": "极简模式跳过首页探测",
                    }
                ]
                if minimal
                else []
            ),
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
            "probe_error": [
                {
                    "code": "doh_unavailable",
                    "message": "DoH 主备解析器均不可达：请求超时",
                }
            ],
        }
        dns_ok = verdict in {"ok", "suspected_suspended", "web_unreachable"}
        dns = {
            "status": (
                "ok"
                if dns_ok
                else ("servfail" if verdict == "dns_error" else "unavailable")
            ),
            "rcode": (
                "NOERROR"
                if dns_ok
                else ("SERVFAIL" if verdict == "dns_error" else "")
            ),
            "a": ["203.0.113.10"] if dns_ok else [],
            "aaaa": ["2001:db8::10"] if dns_ok else [],
            "cname": [],
            "provider": run["doh_provider"],
            "fallback_used": False,
            "elapsed_ms": 42,
            "error": "" if dns_ok else "请求超时",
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
            "skipped": not dns_ok,
            "reachable": dns_ok and verdict != "web_unreachable",
            "protocol": "https" if dns_ok and verdict != "web_unreachable" else "",
            "method": "" if not dns_ok else http_method,
            "status_code": (
                200 if dns_ok and verdict != "web_unreachable" else None
            ),
            "final_url": (
                f"https://{host}/robots.txt"
                if dns_ok and verdict != "web_unreachable"
                else ""
            ),
            "elapsed_ms": 18 if dns_ok else 0,
            "error_kind": (
                "connection" if verdict == "web_unreachable" else ""
            ),
            "error": "连接失败" if verdict == "web_unreachable" else "",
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
            "elapsed_ms": 120 if not home_skipped else 0,
            "error_kind": "",
            "error": "",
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
            "site_id": site["id"],
            "host": host,
            "run_id": run["run_id"],
            "trigger": run["trigger"],
            "egress_mode": run["egress_mode"],
            "probe_mode": probe_mode,
            "checked_at": checked_at,
            "verdict": verdict,
            "reasons": reason_map[verdict],
            "dns": dns,
            "robots": robots,
            "home": home,
            "signatures": signatures,
        }

    def site_probe_verdict_for_host(host: str) -> str:
        if "probe" in host:
            return "probe_error"
        if "dns" in host or "servfail" in host:
            return "dns_error"
        if "down" in host or "offline" in host:
            return "web_unreachable"
        if "shop" in host or "parked" in host:
            return "suspected_suspended"
        return "ok"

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
            site = site_probe_find(item["site_id"])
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
        site_probe_state["latest_run"] = site_probe_summary(snapshot)
        if site_probe_state["active_run_id"] == snapshot["run_id"]:
            site_probe_state["active_run_id"] = None
        run["finished_at_marker"] = now

    def site_probe_progress(run_id: str) -> tuple[int, dict]:
        if run_id in site_probe_state["stale_runs"]:
            return 404, {"detail": f"拨测轮次不存在: {run_id}"}
        run = site_probe_state["runs"].get(run_id)
        if run is None:
            return 404, {"detail": f"拨测轮次不存在: {run_id}"}
        snapshot = run["snapshot"]
        if snapshot["status"] in {"done", "cancelled", "failed"}:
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
            snapshot["counts"] = site_probe_counts(snapshot["items"])
            snapshot["processed"] = sum(
                1 for item in snapshot["items"] if item["status"] == "done"
            )
            snapshot["current_hosts"] = []
            site_probe_finalize_run(run)
            return 200, snapshot
        scenario = run["scenario"]
        run["polls"] = int(run.get("polls", 0)) + 1
        if scenario == "hold":
            first = snapshot["items"][0] if snapshot["items"] else None
            if first is not None and first["status"] == "pending":
                checked = site_probe_now()
                result = site_probe_result(
                    site_probe_find(first["site_id"]) or {"id": first["site_id"], "host": first["host"]},
                    run=run,
                    verdict="ok",
                    checked_at=checked,
                )
                first.update(status="done", verdict="ok", result=result)
            for item in snapshot["items"][1:]:
                if item["status"] == "pending":
                    item["status"] = "running"
            snapshot["status"] = "running"
            snapshot["counts"] = site_probe_counts(snapshot["items"])
            snapshot["processed"] = sum(
                1 for item in snapshot["items"] if item["status"] == "done"
            )
            snapshot["current_hosts"] = [
                item["host"]
                for item in snapshot["items"]
                if item["status"] == "running"
            ]
            snapshot["elapsed_ms"] = 900
            return 200, snapshot
        # normal：首次轮询直接收敛，便于稳定断言终态结果与页面刷新后的历史。
        checked = site_probe_now()
        for item in snapshot["items"]:
            site = site_probe_find(item["site_id"]) or {
                "id": item["site_id"],
                "host": item["host"],
            }
            verdict = site_probe_verdict_for_host(item["host"])
            result = site_probe_result(
                site, run=run, verdict=verdict, checked_at=checked
            )
            item.update(status="done", verdict=verdict, result=result)
        snapshot["status"] = "done"
        snapshot["can_cancel"] = False
        snapshot["finished_at"] = checked
        snapshot["elapsed_ms"] = 2100
        snapshot["counts"] = site_probe_counts(snapshot["items"])
        snapshot["processed"] = snapshot["total"]
        snapshot["current_hosts"] = []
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
            added = 0
            existing = 0
            for host in hosts:
                if any(item["host"] == host for item in site_probe_state["items"]):
                    existing += 1
                    continue
                item, reason = site_probe_add_host(host, "")
                if item is None:
                    existing += 1
                else:
                    added += 1
            return 200, {
                "added": added,
                "existing": existing,
                "invalid": len(invalid),
                "invalid_items": invalid,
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
            return 200, {
                "candidates": [
                    {
                        "url": "http://127.0.0.1:7897",
                        "source": "mihomo_api",
                        "label": "Clash Verge 运行时 API · mixed-port",
                        "elapsed_ms": 18,
                    },
                    {
                        "url": "http://127.0.0.1:10808",
                        "source": "process",
                        "label": "xray.exe · 本机监听端口",
                        "elapsed_ms": 24,
                    },
                ],
                "discovered": 4,
                "skipped": 2,
                "elapsed_ms": 42,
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
            if site_probe_state["settings"]["egress_mode"] == "proxy" and not any(
                row["enabled"] for row in resolved
            ):
                return 400, {
                    "detail": "当前出口模式为走拨测代理，至少保留一个启用的拨测代理，或先切换为直连"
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
            return 200, {"results": results}
        if parts == ["settings"] and method == "GET":
            return 200, site_probe_settings_view()
        if parts == ["settings"] and method == "PUT":
            interval = int(payload.get("schedule_interval_minutes", 0))
            if interval < 5 or interval > 1440:
                return 400, {"detail": "定时间隔需在 5 到 1440 分钟之间"}
            egress_mode = str(payload.get("egress_mode") or "direct")
            if egress_mode == "proxy" and not site_probe_proxy_view()["active"]:
                return 400, {
                    "detail": "走拨测代理需要至少一个启用的拨测代理，请先在拨测设置中添加并启用代理"
                }
            probe_mode = str(payload.get("probe_mode") or "head")
            if probe_mode not in {"standard", "head", "minimal"}:
                return 422, {"detail": "probe_mode 无效"}
            site_probe_state["settings"].update(
                {
                    "schedule_enabled": bool(payload.get("schedule_enabled")),
                    "schedule_interval_minutes": interval,
                    "egress_mode": egress_mode,
                    "doh_provider": str(
                        payload.get("doh_provider") or "cloudflare"
                    ),
                    "probe_mode": probe_mode,
                    "updated_at": site_probe_now(),
                }
            )
            return 200, site_probe_settings_view()
        if parts == ["runs"] and method == "POST":
            active_id = site_probe_state["active_run_id"]
            if active_id and active_id in site_probe_state["runs"]:
                active_status = site_probe_state["runs"][active_id]["snapshot"][
                    "status"
                ]
                if active_status in {"running", "cancelling"}:
                    return 409, {"detail": "已有拨测轮次正在运行，请等待完成或先取消"}
            scope = str(payload.get("scope") or "all")
            requested = [int(value) for value in payload.get("site_ids") or []]
            if scope == "selected":
                targets = [
                    item
                    for item in site_probe_state["items"]
                    if item["id"] in requested and item["enabled"]
                ]
            else:
                targets = [
                    item for item in site_probe_state["items"] if item["enabled"]
                ]
            if not targets:
                return 400, {"detail": "没有启用的拨测站点"}
            settings = site_probe_state["settings"]
            if settings["egress_mode"] == "proxy" and not site_probe_proxy_view()["active"]:
                return 400, {
                    "detail": "走拨测代理需要至少一个启用的拨测代理，请先在拨测设置中添加并启用代理"
                }
            site_probe_state["run_seq"] += 1
            run_id = f"sp-{site_probe_state['run_seq']:04d}"
            now = site_probe_now()
            snapshot = {
                "run_id": run_id,
                "trigger": "manual",
                "status": "running",
                "scope": scope,
                "egress_mode": settings["egress_mode"],
                "doh_provider": settings["doh_provider"],
                "probe_mode": settings["probe_mode"],
                "total": len(targets),
                "processed": 0,
                "counts": site_probe_empty_counts(),
                "current_hosts": [],
                "items": [
                    {
                        "site_id": item["id"],
                        "host": item["host"],
                        "status": "pending",
                        "verdict": "",
                        "result": None,
                    }
                    for item in targets
                ],
                "started_at": now,
                "finished_at": "",
                "elapsed_ms": 0,
                "error": "",
                "can_cancel": True,
            }
            scenario = site_probe_state["run_scenario"]
            site_probe_state["run_scenario"] = "normal"
            site_probe_state["runs"][run_id] = {
                "snapshot": snapshot,
                "polls": 0,
                "scenario": scenario,
                "finalized": False,
                "run_id": run_id,
                "trigger": "manual",
                "egress_mode": settings["egress_mode"],
                "doh_provider": settings["doh_provider"],
                "probe_mode": settings["probe_mode"],
            }
            site_probe_state["active_run_id"] = run_id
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
                if snapshot["status"] in {"done", "cancelled", "failed"}:
                    return 409, {"detail": "拨测轮次已结束，不能取消"}
                if snapshot["status"] != "cancelling":
                    snapshot["status"] = "cancelling"
                    snapshot["can_cancel"] = False
                return 200, snapshot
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
                zone_directory_settings["auto_sync_enabled"] = bool(
                    payload.get("auto_sync_enabled")
                )
                zone_directory_settings["auto_sync_interval_minutes"] = minutes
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
        elif path.endswith("/api/v1/records") and method == "GET":
            if records_failures["remaining"] > 0:
                records_failures["remaining"] -= 1
                route.fulfill(
                    status=502,
                    content_type="application/json",
                    body=json.dumps({"detail": "模拟读取失败"}),
                )
                return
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
                "total": len(email_addresses),
                "items": email_addresses,
                "target": target,
            }
        elif path.endswith("/api/v1/email-routing/status"):
            body = {
                **email_status,
                "account": query.get("account", [""])[0],
                "zone": query.get("zone", ["example.com"])[0],
            }
        elif path.endswith("/api/v1/email-routing/addresses") and method == "POST":
            payload = json.loads(request.post_data or "{}")
            account_name = str(payload.get("account", ""))
            wanted = str(payload.get("email", "")).strip().lower()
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
                item = {
                    "id": f"a{len(email_addresses) + 1}",
                    "email": wanted,
                    "verified": False,
                    "created": "",
                    "modified": "",
                }
                email_addresses.append(item)
                body = {
                    "account": account_name,
                    "email": wanted,
                    "found": True,
                    "verified": False,
                    "created": True,
                    "message": "已添加目标邮箱，Cloudflare 已发送验证邮件。",
                }
        elif path.endswith("/api/v1/email-routing/complete"):
            payload = json.loads(request.post_data or "{}")
            target_email = str(payload.get("email", ""))
            email_status["catch_all"] = {
                "enabled": True,
                "forward_to": [target_email],
                "name": "catch-all",
            }
            body = {
                "account": str(payload.get("account", "")),
                "zone": str(payload.get("zone", "")),
                "email": target_email,
                "status": "ok",
                "message": f"邮箱转发已配置到 {target_email}",
                "records": ["MX example.com: ok"],
            }
        elif path.endswith("/api/v1/jobs") and method == "GET":
            body = {"jobs": [JOB, PREVIEW_JOB]}
        elif path.endswith("/api/v1/jobs") and method == "POST":
            job_posts.append(json.loads(request.post_data or "{}"))
            body = {"job_id": "job-9002"}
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

    try:
        wait_ready(base)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))

            def on_console(msg) -> None:
                if msg.type != "error":
                    return
                if (
                    expected_resource_errors["remaining"] > 0
                    and "Failed to load resource" in msg.text
                ):
                    expected_resource_errors["remaining"] -= 1
                    return
                errors.append(f"console-{msg.type}: {msg.text}")

            page.on("console", on_console)
            page.route("**/api/v1/**", api)

            def pick_account(target, account_name: str = "t1") -> None:
                """打开账号选择器并显式选中账号。"""
                target.locator("[data-account-picker]").click()
                target.wait_for_selector("[data-account-menu]", timeout=10_000)
                option = target.locator(
                    '[data-resource-kind="account"]', has_text=account_name
                ).first
                option.wait_for(timeout=10_000)
                option.click()
                target.wait_for_selector(
                    "[data-account-menu]", state="detached", timeout=5_000
                )

            def pick_zone(
                target,
                zone_name: str = "example.com",
                selector: str | None = None,
            ) -> None:
                """打开域名选择器并按需读取域名列表，选中指定域名。"""
                target.locator("[data-zone-picker]").click()
                target.wait_for_selector("[data-zone-menu]", timeout=10_000)
                option = target.locator(
                    '[data-resource-kind="zone"]', has_text=zone_name
                ).first
                option.wait_for(timeout=10_000)
                option.click()
                if selector:
                    target.wait_for_selector(selector, timeout=10_000)
                target.wait_for_selector(
                    "[data-zone-menu]", state="detached", timeout=5_000
                )

            def assert_table_baseline(target, table_selector: str) -> None:
                """量测 40/44/14px 表头与行基线、10px 把手热区与 2×20px 短分隔线。"""
                info = target.evaluate(
                    """(selector) => {
                      const table = document.querySelector(selector);
                      if (!table) return { error: 'missing-table' };
                      const thead = table.querySelector('thead');
                      const dataTh = [...(thead?.querySelectorAll('th') || [])].find(
                        (th) => Boolean(th.querySelector('.col-resizer')),
                      );
                      const row = table.querySelector('tbody tr:not(.skeleton-row)');
                      const dataTd = row
                        ? [...row.querySelectorAll('td')].find(
                            (td) =>
                              !td.classList.contains('check-cell') &&
                              !td.classList.contains('filler-cell') &&
                              !td.classList.contains('sticky-action'),
                          )
                        : null;
                      const resizer = dataTh?.querySelector('.col-resizer');
                      const before = resizer
                        ? getComputedStyle(resizer, '::before')
                        : null;
                      return {
                        tableFont: getComputedStyle(table).fontSize,
                        headerHeight: dataTh ? dataTh.getBoundingClientRect().height : null,
                        headerFont: dataTh ? getComputedStyle(dataTh).fontSize : null,
                        headerWeight: dataTh ? getComputedStyle(dataTh).fontWeight : null,
                        rowHeight: dataTd ? dataTd.getBoundingClientRect().height : null,
                        resizerWidth: resizer ? resizer.getBoundingClientRect().width : null,
                        handleWidth: before ? before.width : null,
                        handleHeight: before ? before.height : null,
                      };
                    }""",
                    table_selector,
                )
                if info.get("error"):
                    raise AssertionError(f"表头基线检查失败: {table_selector} {info}")
                if info.get("tableFont") != "14px":
                    raise AssertionError(f"{table_selector} 表格正文字号应为 14px: {info}")
                if abs((info.get("headerHeight") or 0) - 40) > 1.5:
                    raise AssertionError(f"{table_selector} 表头高度应为 40px: {info}")
                if info.get("headerFont") != "14px" or info.get("headerWeight") != "500":
                    raise AssertionError(f"{table_selector} 表头字号/字重异常: {info}")
                if abs((info.get("rowHeight") or 0) - 44) > 1.5:
                    raise AssertionError(f"{table_selector} 行高应为 44px: {info}")
                if abs((info.get("resizerWidth") or 0) - 10) > 0.5:
                    raise AssertionError(f"{table_selector} 列宽把手热区应为 10px: {info}")
                if info.get("handleWidth") != "2px" or info.get("handleHeight") != "20px":
                    raise AssertionError(
                        f"{table_selector} 列宽短分隔线应为 2×20px: {info}"
                    )

            page.goto(base, wait_until="networkidle")
            page.wait_for_selector("[data-account-picker]", timeout=10_000)
            if "选择账号" not in page.locator("[data-account-picker]").inner_text():
                raise AssertionError("账号不应默认选中")
            if "选择域名" not in page.locator("[data-zone-picker]").inner_text():
                raise AssertionError("域名不应默认选中")
            if any(path.endswith("/api/v1/zones") for _m, path in data_requests):
                raise AssertionError("默认加载不应读取账号域名列表")
            if not page.get_by_text("未选择域名", exact=True).first.is_visible():
                raise AssertionError("默认工作台应提示未选择域名")
            if not page.get_by_role(
                "button", name="选择已有域名", exact=True
            ).is_visible():
                raise AssertionError("未选择域名时缺少选择已有域名入口")
            page.screenshot(path=os.path.join(shots, "workspace_empty_1440.png"))
            if page.locator("[data-domain-manage]").is_visible():
                raise AssertionError("侧栏域名二级菜单默认应收起")
            page.locator("[data-domain-menu]").click()
            page.wait_for_selector(
                "[data-domain-manage]", state="visible", timeout=5_000
            )
            page.locator("[data-domain-add]").click()
            page.wait_for_selector(".zone-add-modal", timeout=10_000)
            if any(path.endswith("/api/v1/zones") for _m, path in data_requests):
                raise AssertionError("从侧栏添加域名不应读取已有域名列表")
            page.locator(".zone-add-modal .icon-button").click()
            page.wait_for_selector(
                ".zone-add-modal", state="detached", timeout=5_000
            )
            pick_account(page)
            if any(path.endswith("/api/v1/zones") for _m, path in data_requests):
                raise AssertionError("仅选择账号不应读取域名列表")
            pick_zone(page, selector=".records-table tbody tr:not(.skeleton-row)")
            page.wait_for_function(
                "document.querySelectorAll('.records-table tbody tr').length === 3",
                timeout=10_000,
            )
            if page.locator(".sidebar .nav-link").count() < 3:
                raise AssertionError("全局侧栏导航项数量不符合预期")
            if page.locator(".app.rail").count() != 0:
                raise AssertionError("桌面首次访问侧栏应默认展开")
            if page.get_by_role("button", name="展开侧栏").count() != 0:
                raise AssertionError("顶栏不应保留重复的侧栏折叠按钮")
            expanded_width = page.locator(".sidebar").evaluate(
                "el => Math.round(el.getBoundingClientRect().width)"
            )
            if expanded_width < 240:
                raise AssertionError(f"桌面展开侧栏宽度异常: {expanded_width}")
            sidebar_gaps = page.evaluate(
                """() => {
                  const groups = [...document.querySelectorAll('.sidebar .nav-group')];
                  const link = groups[0]?.querySelector('.nav-link.active');
                  const title = groups[1]?.querySelector('.nav-group-title');
                  const first = groups[1]?.querySelector('.nav-link');
                  if (!link || !title || !first) return null;
                  const lr = link.getBoundingClientRect();
                  const tr = title.getBoundingClientRect();
                  const fr = first.getBoundingClientRect();
                  const ts = getComputedStyle(title);
                  return {
                    above: Math.round(tr.top + parseFloat(ts.paddingTop) - lr.bottom),
                    below: Math.round(fr.top - (tr.bottom - parseFloat(ts.paddingBottom))),
                  };
                }"""
            )
            if not sidebar_gaps or sidebar_gaps["above"] < 8 or sidebar_gaps["below"] < 6:
                raise AssertionError(f"侧栏分组标题与相邻项间距不足: {sidebar_gaps}")
            page.screenshot(path=os.path.join(shots, "sidebar_expanded_1440.png"))
            # 切换器选中域名后焦点回到触发器；把焦点移回文档起点再验证 Tab 顺序。
            page.evaluate(
                "document.body.setAttribute('tabindex', '-1'); document.body.focus();"
            )
            page.keyboard.press("Tab")
            if not page.evaluate(
                "document.activeElement?.classList.contains('skip-link')"
            ):
                raise AssertionError("首个 Tab 未聚焦跳到主要内容")
            page.keyboard.press("Enter")
            page.wait_for_timeout(50)
            if not page.evaluate("document.activeElement?.id === 'main'"):
                raise AssertionError("跳到主要内容未把焦点移到 main")
            page.locator("[data-account-picker]").click()
            page.wait_for_selector("[data-account-menu]", timeout=10_000)
            if page.locator('[data-resource-kind="account"]').count() != 1:
                raise AssertionError("账号数量不符合预期")
            page.keyboard.press("Escape")
            page.wait_for_selector(
                "[data-account-menu]", state="detached", timeout=5_000
            )
            if not page.evaluate(
                "document.activeElement === document.querySelector('[data-account-picker]')"
            ):
                raise AssertionError("账号选择器关闭后焦点未回到触发器")
            page.locator("[data-zone-picker]").click()
            page.wait_for_selector("[data-zone-menu]", timeout=10_000)
            if page.locator('[data-resource-kind="zone"]').count() != 2:
                raise AssertionError("域名数量不符合预期")
            page.keyboard.press("Escape")
            page.wait_for_selector(
                "[data-zone-menu]", state="detached", timeout=5_000
            )
            if not page.evaluate(
                "document.activeElement === document.querySelector('[data-zone-picker]')"
            ):
                raise AssertionError("域名选择器关闭后焦点未回到触发器")
            if "共 3 条" not in page.locator(".records-footer span").first.inner_text():
                raise AssertionError("记录总数未正确显示")

            proxy_trigger = page.locator('[data-proxy-trigger="topbar"]')
            proxy_trigger.click()
            page.wait_for_selector("#proxy-settings-title", timeout=10_000)
            page.wait_for_function(
                'document.activeElement?.id === "proxy-add-url"',
                timeout=5_000,
            )
            page.keyboard.press("Escape")
            page.wait_for_selector(
                "#proxy-settings-title", state="detached", timeout=5_000
            )
            if not page.evaluate(
                'document.activeElement === document.querySelector(\'[data-proxy-trigger="topbar"]\')'
            ):
                raise AssertionError("代理设置弹窗关闭后焦点未回到顶栏徽标")

            # 新增但未保存：关闭应提示丢弃，且不影响当前生效配置。
            proxy_trigger.click()
            page.wait_for_selector("#proxy-settings-title", timeout=10_000)
            if page.locator(".proxy-edit-item").count() != 0:
                raise AssertionError("初始代理列表应为空")
            page.locator("#proxy-add-url").fill("http://127.0.0.1:7897")
            page.locator(".proxy-add-row").get_by_role("button", name="添加").click()
            if page.locator(".proxy-edit-item").count() != 1:
                raise AssertionError("添加代理后列表未更新")
            page.keyboard.press("Escape")
            if not page.get_by_text("再次关闭或按 Esc 将丢弃").is_visible():
                raise AssertionError("有未保存修改时关闭未提示")
            if "代理 0" not in proxy_trigger.inner_text():
                raise AssertionError("未保存的代理不应影响当前生效配置")
            page.keyboard.press("Escape")
            page.wait_for_selector(
                "#proxy-settings-title", state="detached", timeout=5_000
            )

            proxy_trigger.click()
            page.wait_for_selector("#proxy-settings-title", timeout=10_000)
            if page.locator(".proxy-edit-item").count() != 0:
                raise AssertionError("放弃修改后代理列表不应保留草稿")
            page.locator("#proxy-add-url").fill("socks5://127.0.0.1:1080")
            page.locator(".proxy-add-row").get_by_role("button", name="添加").click()
            if not page.get_by_text(
                "仅支持 http:// 或 https:// 代理"
            ).is_visible():
                raise AssertionError("非 http(s) 代理未在添加时拦截")

            for proxy_url in (
                "http://127.0.0.1:7897",
                "http://127.0.0.1:7898",
            ):
                page.locator("#proxy-add-url").fill(proxy_url)
                page.locator(".proxy-add-row").get_by_role(
                    "button", name="添加"
                ).click()
            if page.locator(".proxy-edit-item").count() != 2:
                raise AssertionError("批量添加代理后列表数量不符")
            page.locator(".proxy-edit-item .switch").nth(1).click()
            page.locator(".proxy-master .switch").click()
            page.locator("#proxy-mode").select_option("failover")
            page.wait_for_timeout(100)
            if not page.locator(".proxy-master input[type=checkbox]").is_checked():
                raise AssertionError("总开关未打开")
            if page.locator(".proxy-edit-item input[type=checkbox]").nth(1).is_checked():
                raise AssertionError("第二项单项开关未关闭")
            if not page.get_by_role("button", name="保存配置").is_enabled():
                raise AssertionError("有未保存修改时保存按钮应可用")
            page.screenshot(path=os.path.join(shots, "proxy_dialog_1440.png"))
            page.get_by_role("button", name="保存配置").click()
            page.wait_for_selector(
                "text=代理已启用：1/2 个（故障切换）", timeout=10_000
            )
            page.wait_for_selector(
                "#proxy-settings-title", state="detached", timeout=5_000
            )
            if "代理 1/2" not in proxy_trigger.inner_text():
                raise AssertionError("代理保存后顶栏数量未更新")

            proxy_trigger.click()
            page.wait_for_selector("#proxy-settings-title", timeout=10_000)
            if (
                "当前启用 1/2 · 故障切换"
                not in page.locator(".proxy-state").inner_text()
            ):
                raise AssertionError("代理弹窗当前状态未显示")
            if page.locator(".proxy-edit-item").count() != 2:
                raise AssertionError("已保存代理未在列表中保留")
            if not page.locator(".proxy-master input[type=checkbox]").is_checked():
                raise AssertionError("总开关状态未保留")
            if page.locator(".proxy-edit-item input[type=checkbox]").nth(1).is_checked():
                raise AssertionError("单项关闭状态未保留")
            if page.locator("#proxy-add-url").input_value() != "":
                raise AssertionError("新增输入框不应回填已保存地址")
            page.screenshot(path=os.path.join(shots, "proxy_active_1440.png"))

            # 关闭总开关：列表与单项开关保留，但当前不生效。
            page.locator(".proxy-master .switch").click()
            page.get_by_role("button", name="保存配置").click()
            page.wait_for_selector(
                "text=代理配置已保存：2 个（未启用）", timeout=10_000
            )
            page.wait_for_selector(
                "#proxy-settings-title", state="detached", timeout=5_000
            )
            if "代理 关" not in proxy_trigger.inner_text():
                raise AssertionError("总开关关闭后顶栏未显示关闭")

            proxy_trigger.click()
            page.wait_for_selector("#proxy-settings-title", timeout=10_000)
            if (
                "当前关闭（已保存 2 个）"
                not in page.locator(".proxy-state").inner_text()
            ):
                raise AssertionError("总开关关闭后已保存代理未保留")
            if page.locator(".proxy-edit-item").count() != 2:
                raise AssertionError("总开关关闭后代理列表丢失")
            if page.locator(".proxy-master input[type=checkbox]").is_checked():
                raise AssertionError("总开关关闭状态未保留")
            page.screenshot(path=os.path.join(shots, "proxy_saved_off_1440.png"))

            page.locator(".proxy-master .switch").click()
            page.locator(".proxy-edit-item .switch").nth(1).click()
            page.get_by_role("button", name="保存配置").click()
            page.wait_for_selector(
                "text=代理已启用：2/2 个（故障切换）", timeout=10_000
            )
            page.wait_for_selector(
                "#proxy-settings-title", state="detached", timeout=5_000
            )
            if "代理 2/2" not in proxy_trigger.inner_text():
                raise AssertionError("重新启用后顶栏数量未更新")

            proxy_trigger.click()
            page.wait_for_selector("#proxy-settings-title", timeout=10_000)
            page.get_by_role("button", name="清空列表").click()
            if page.locator(".proxy-edit-item").count() != 0:
                raise AssertionError("清空列表未清空草稿")
            page.get_by_role("button", name="保存配置").click()
            page.wait_for_selector("text=代理配置已清空", timeout=10_000)
            page.wait_for_selector(
                "#proxy-settings-title", state="detached", timeout=5_000
            )
            if "代理 0" not in proxy_trigger.inner_text():
                raise AssertionError("清空代理后顶栏数量未更新")
            if not any(
                method == "PUT" and path.endswith("/api/v1/proxy")
                for method, path in data_requests
            ):
                raise AssertionError("代理设置未提交 PUT 请求")

            check_cell = page.locator(".records-table tbody .check-cell").first
            if check_cell.evaluate("el => getComputedStyle(el).textOverflow") != "clip":
                raise AssertionError("复选框单元格仍在用省略号，会在右侧显示小点")

            records_before_sort = sum(
                1
                for method, path in data_requests
                if method == "GET" and path.endswith("/api/v1/records")
            )
            name_header = page.locator(".records-table thead th").filter(
                has=page.get_by_role("button", name="名称", exact=True)
            ).first
            name_button = name_header.get_by_role("button", name="名称", exact=True)
            if name_header.get_attribute("aria-sort") != "none":
                raise AssertionError("初始未排序时 aria-sort 应为 none")
            if page.locator(".sort-select").is_visible():
                raise AssertionError("桌面表头存在时不应重复显示工具栏排序下拉")
            name_button.click()
            page.wait_for_timeout(80)
            if name_header.get_attribute("aria-sort") != "ascending":
                raise AssertionError("第一次点击排序应为升序")
            page.screenshot(path=os.path.join(shots, "records_sorted_asc_1440.png"))
            name_button.click()
            page.wait_for_timeout(80)
            if name_header.get_attribute("aria-sort") != "descending":
                raise AssertionError("第二次点击排序应为降序")
            name_button.click()
            page.wait_for_timeout(80)
            if name_header.get_attribute("aria-sort") != "ascending":
                raise AssertionError("第三次点击排序应切回升序（两态，不回未排序）")
            page.get_by_role("button", name="重置排序").click()
            page.wait_for_timeout(80)
            if name_header.get_attribute("aria-sort") != "none":
                raise AssertionError("重置排序后 aria-sort 应回到 none")
            records_after_sort = sum(
                1
                for method, path in data_requests
                if method == "GET" and path.endswith("/api/v1/records")
            )
            if records_after_sort != records_before_sort:
                raise AssertionError(
                    "排序触发了记录接口请求，未使用本地数据"
                )

            resize_handle = page.locator('.col-resizer[data-column="name"]')
            name_th = page.locator(".records-table thead th").nth(1)
            width_before = name_th.bounding_box()["width"]
            resize_handle.focus()
            page.keyboard.press("ArrowRight")
            page.wait_for_timeout(80)
            width_after = name_th.bounding_box()["width"]
            if width_after < width_before + 7:
                raise AssertionError(
                    f"方向键未增加列宽: {width_before} -> {width_after}"
                )
            saved_width = json.loads(
                page.evaluate("localStorage.getItem('cf-records-cols')")
            )["widths"]["name"]
            if saved_width != round(width_after):
                raise AssertionError(
                    f"列宽未持久化: 实际 {width_after}，存储 {saved_width}"
                )
            resize_handle.focus()
            page.keyboard.press("Enter")
            page.wait_for_timeout(80)
            if abs(name_th.bounding_box()["width"] - 220) > 1:
                raise AssertionError("Enter 未把列宽恢复默认")

            assert_table_baseline(page, ".records-table")

            # 列宽拖动按 Esc 取消并恢复拖动前宽度。
            name_resizer = page.locator(
                '.records-table .col-resizer[data-column="name"]'
            )
            resizer_box = name_resizer.bounding_box()
            width_before_cancel = name_th.bounding_box()["width"]
            page.mouse.move(
                resizer_box["x"] + resizer_box["width"] / 2,
                resizer_box["y"] + resizer_box["height"] / 2,
            )
            page.mouse.down()
            page.mouse.move(resizer_box["x"] + 30, resizer_box["y"] + 10, steps=4)
            page.wait_for_timeout(60)
            preview_width = name_th.bounding_box()["width"]
            if preview_width < width_before_cancel + 10:
                raise AssertionError(
                    f"拖动列宽未即时预览: {width_before_cancel} -> {preview_width}"
                )
            preview_store = json.loads(
                page.evaluate("localStorage.getItem('cf-records-cols')")
            )
            if abs(preview_store["widths"]["name"] - width_before_cancel) > 1:
                raise AssertionError(f"拖动预览阶段不应写入列宽: {preview_store}")
            page.keyboard.press("Escape")
            page.mouse.up()
            page.wait_for_timeout(80)
            if abs(name_th.bounding_box()["width"] - width_before_cancel) > 1:
                raise AssertionError(
                    f"Esc 未取消列宽拖动: {width_before_cancel} -> {name_th.bounding_box()['width']}"
                )
            cancelled_store = json.loads(
                page.evaluate("localStorage.getItem('cf-records-cols')")
            )
            if abs(cancelled_store["widths"]["name"] - width_before_cancel) > 1:
                raise AssertionError(f"Esc 取消后存储列宽异常: {cancelled_store}")

            # 松手才提交列宽：预览阶段不写偏好，提交后界面与存储一致。
            page.mouse.move(
                resizer_box["x"] + resizer_box["width"] / 2,
                resizer_box["y"] + resizer_box["height"] / 2,
            )
            page.mouse.down()
            page.mouse.move(resizer_box["x"] + 30, resizer_box["y"] + 10, steps=4)
            page.wait_for_timeout(60)
            dragged_width = name_th.bounding_box()["width"]
            drag_preview_store = json.loads(
                page.evaluate("localStorage.getItem('cf-records-cols')")
            )
            if abs(drag_preview_store["widths"]["name"] - width_before_cancel) > 1:
                raise AssertionError(f"列宽预览阶段不应提交存储: {drag_preview_store}")
            page.mouse.up()
            page.wait_for_timeout(80)
            committed_store = json.loads(
                page.evaluate("localStorage.getItem('cf-records-cols')")
            )
            if round(dragged_width) != committed_store["widths"]["name"]:
                raise AssertionError(
                    f"列宽松手提交值与预览不一致: {dragged_width} vs {committed_store['widths']['name']}"
                )
            name_resizer.focus()
            page.keyboard.press("Enter")
            page.wait_for_timeout(80)
            if abs(name_th.bounding_box()["width"] - 220) > 1:
                raise AssertionError("恢复列宽后未回到默认 220")
            # 显示选项：显示列、列顺序、列宽三页签与恢复范围。
            display_trigger = page.locator(
                ".records-toolbar [data-table-display-trigger]"
            )
            display_trigger.click()
            panel = page.locator(".popover-panel.display-panel")
            panel.wait_for(state="visible", timeout=5_000)
            if panel.get_attribute("role") != "dialog":
                raise AssertionError("显示选项面板缺少 dialog 角色")
            page.wait_for_timeout(180)
            page.screenshot(path=os.path.join(shots, "records_display_panel_1440.png"))
            tab_labels = [
                text.strip()
                for text in panel.locator('[role="tab"]').all_inner_texts()
            ]
            if tab_labels != ["显示列", "列顺序", "列宽"]:
                raise AssertionError(f"显示选项页签异常: {tab_labels}")
            if (
                panel.get_by_role("tab", name="显示列", exact=True)
                .get_attribute("aria-selected")
                != "true"
            ):
                raise AssertionError("显示选项默认页签应为显示列")
            help_toggle = panel.locator(".display-help-toggle")
            if help_toggle.get_attribute("aria-expanded") != "false":
                raise AssertionError("显示选项操作说明默认应收起")
            if panel.locator(".display-guide").is_visible():
                raise AssertionError("显示选项操作说明默认不应展开")
            for label in ("恢复默认显示列", "恢复全部默认", "完成"):
                button = panel.get_by_role("button", name=label, exact=True)
                if button.locator("svg").count() != 1:
                    raise AssertionError(f"显示选项按钮缺少图标: {label}")
            comment_checkbox = panel.locator(
                ".display-item", has_text="备注"
            ).locator("input[type=checkbox]")
            comment_checkbox.uncheck()
            page.wait_for_timeout(80)
            if (
                page.locator(".records-table thead th .th-label")
                .filter(has_text="备注")
                .count()
                != 0
            ):
                raise AssertionError("隐藏备注列后表头仍存在")
            stored_hidden = json.loads(
                page.evaluate("localStorage.getItem('cf-records-cols')")
            )
            if stored_hidden["columns"].get("comment") is not False:
                raise AssertionError(f"列隐藏未持久化: {stored_hidden}")
            comment_checkbox.check()
            page.wait_for_timeout(80)
            if (
                page.locator(".records-table thead th .th-label")
                .filter(has_text="备注")
                .count()
                != 1
            ):
                raise AssertionError("重新显示备注列后表头缺失")

            panel.get_by_role("tab", name="列顺序", exact=True).click()
            order_default = page.locator(
                ".records-table thead th[data-column-key]"
            ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
            page.wait_for_timeout(160)
            page.screenshot(path=os.path.join(shots, "records_display_order_1440.png"))
            panel.get_by_role("button", name="下移名称", exact=True).click()
            order_moved = page.locator(
                ".records-table thead th[data-column-key]"
            ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
            if order_moved[:2] != ["type", "name"]:
                raise AssertionError(f"列顺序上移/下移未生效: {order_moved}")
            if "已将“名称”移动到第 2 列" not in panel.locator(
                '[role="status"]'
            ).inner_text():
                raise AssertionError("列顺序调整未播报")
            panel.get_by_role("button", name="恢复默认列顺序", exact=True).click()
            page.wait_for_timeout(60)
            if (
                page.locator(".records-table thead th[data-column-key]")
                .evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
                != order_default
            ):
                raise AssertionError("恢复默认列顺序未生效")
            if not panel.get_by_role(
                "button", name="恢复默认列顺序", exact=True
            ).is_disabled():
                raise AssertionError("默认列顺序时恢复按钮应禁用")
            panel.get_by_role("tab", name="列宽", exact=True).click()
            if "方向键" in panel.inner_text():
                raise AssertionError("操作说明收起时不应显示键盘说明")
            help_toggle.click()
            if help_toggle.get_attribute("aria-expanded") != "true":
                raise AssertionError("操作说明点击后应展开")
            if "方向键" not in panel.locator(".display-guide").inner_text():
                raise AssertionError("列宽页签缺少键盘操作说明")
            help_toggle.click()
            if panel.locator(".display-guide").is_visible():
                raise AssertionError("操作说明再次点击应收起")
            if not panel.get_by_role(
                "button", name="恢复默认列宽", exact=True
            ).is_disabled():
                raise AssertionError("默认列宽时恢复按钮应禁用")
            panel.get_by_role("button", name="完成", exact=True).click()
            panel.wait_for(state="detached", timeout=5_000)
            page.wait_for_timeout(60)
            if not page.evaluate(
                "document.activeElement?.hasAttribute('data-table-display-trigger')"
            ):
                raise AssertionError("完成关闭显示选项后焦点未回到触发按钮")

            # Esc 关闭并回焦；点外部关闭不把焦点抢回触发按钮。
            display_trigger.click()
            panel.wait_for(state="visible", timeout=5_000)
            page.keyboard.press("Escape")
            panel.wait_for(state="detached", timeout=5_000)
            page.wait_for_timeout(60)
            if not page.evaluate(
                "document.activeElement?.hasAttribute('data-table-display-trigger')"
            ):
                raise AssertionError("Esc 关闭显示选项后焦点未回到触发按钮")
            display_trigger.click()
            panel.wait_for(state="visible", timeout=5_000)
            search_input = page.locator(".records-toolbar .search-field input")
            search_input.click()
            panel.wait_for(state="detached", timeout=5_000)
            if page.evaluate(
                "document.activeElement?.hasAttribute('data-table-display-trigger')"
            ):
                raise AssertionError("点外部关闭显示选项不应抢回焦点")

            # 表头整格拖动调整列顺序：只改 columnOrder，不触发排序或列宽变化。
            widths_before_drag = json.loads(
                page.evaluate("localStorage.getItem('cf-records-cols')")
            )["widths"]
            name_key_th = page.locator(
                '.records-table thead th[data-column-key="name"]'
            )
            content_key_th = page.locator(
                '.records-table thead th[data-column-key="content"]'
            )
            name_box = name_key_th.bounding_box()
            content_box = content_key_th.bounding_box()
            start_x = name_box["x"] + name_box["width"] - 24
            start_y = name_box["y"] + name_box["height"] / 2
            end_x = content_box["x"] + content_box["width"] - 20
            page.mouse.move(start_x, start_y)
            page.mouse.down()
            page.mouse.move(start_x + 12, start_y, steps=3)
            page.mouse.move(end_x, start_y, steps=8)
            page.mouse.up()
            page.wait_for_timeout(100)
            dragged_order = page.locator(
                ".records-table thead th[data-column-key]"
            ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
            if dragged_order[:3] != ["type", "content", "name"]:
                raise AssertionError(f"表头拖动列顺序异常: {dragged_order}")
            stored_dragged = json.loads(
                page.evaluate("localStorage.getItem('cf-records-cols')")
            )
            if stored_dragged["columnOrder"][:3] != ["type", "content", "name"]:
                raise AssertionError("表头拖动列顺序未持久化")
            if stored_dragged["widths"] != widths_before_drag:
                raise AssertionError("表头拖动列顺序不应改变列宽")
            if name_key_th.get_attribute("aria-sort") != "none":
                raise AssertionError("表头拖动不应触发排序")
            display_trigger.click()
            panel.wait_for(state="visible", timeout=5_000)
            panel.get_by_role("tab", name="列顺序", exact=True).click()
            panel.get_by_role("button", name="恢复默认列顺序", exact=True).click()
            page.wait_for_timeout(60)
            if (
                page.locator(".records-table thead th[data-column-key]")
                .evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
                != ["name", "type", "content", "proxied", "ttl", "comment"]
            ):
                raise AssertionError("表头拖动后恢复默认列顺序失败")
            page.keyboard.press("Escape")
            panel.wait_for(state="detached", timeout=5_000)
            page.wait_for_timeout(60)

            # 分页底栏：共享吸底结构、每页条数和页码按钮。
            records_footer = page.locator(".records-footer")
            if "table-footer-sticky" not in (records_footer.get_attribute("class") or ""):
                raise AssertionError("DNS 记录分页底栏未启用 sticky")
            if records_footer.evaluate("el => getComputedStyle(el).position") != "sticky":
                raise AssertionError("DNS 记录分页底栏计算样式不是 sticky")
            if records_footer.get_by_label("每页条数").input_value() != "50":
                raise AssertionError("DNS 记录分页底栏缺少每页条数选择")
            if records_footer.locator('.page-btn[aria-current="page"]').inner_text().strip() != "1":
                raise AssertionError("DNS 记录分页底栏缺少当前页按钮")

            # 条件筛选：草稿隔离、应用、chips 移除与 Esc 丢弃草稿。
            condition_trigger = page.locator(".records-toolbar .filter-trigger")
            condition_trigger.click()
            condition_panel = page.locator(".popover-panel.filter-conditions-panel")
            condition_panel.wait_for(state="visible", timeout=5_000)
            page.wait_for_timeout(180)
            page.screenshot(path=os.path.join(shots, "records_condition_panel_1440.png"))
            if not condition_panel.get_by_role("button", name="应用筛选", exact=True).is_disabled():
                raise AssertionError("无有效条件时应用按钮应禁用")
            condition_panel.get_by_label("第 1 条筛选值").fill("www")
            condition_panel.get_by_role("button", name="应用筛选", exact=True).click()
            condition_panel.wait_for(state="detached", timeout=5_000)
            page.wait_for_function(
                "document.querySelectorAll('.records-table tbody tr').length === 1"
                " && !!document.querySelector('.records-table tbody tr')"
                " && document.querySelector('.records-table tbody tr').textContent.includes('www.example.com')",
                timeout=5_000,
            )
            if "1 项已生效" not in (condition_trigger.get_attribute("aria-label") or ""):
                raise AssertionError("条件筛选触发按钮未显示生效数量")
            chips_row = page.locator(".table-chips-row")
            if "名称 包含 www" not in chips_row.inner_text():
                raise AssertionError(f"条件 chips 文案异常: {chips_row.inner_text()}")
            chips_row.get_by_role(
                "button", name="移除筛选：名称 包含 www", exact=True
            ).click()
            page.wait_for_function(
                "document.querySelectorAll('.records-table tbody tr').length === 3",
                timeout=5_000,
            )
            if page.locator(".table-chips-row").count() != 0:
                raise AssertionError("清除条件后 chips 行未隐藏")
            condition_trigger.click()
            condition_panel = page.locator(".popover-panel.filter-conditions-panel")
            condition_panel.wait_for(state="visible", timeout=5_000)
            condition_panel.get_by_label("第 1 条筛选值").fill("api")
            page.keyboard.press("Escape")
            condition_panel.wait_for(state="detached", timeout=5_000)
            page.wait_for_timeout(60)
            if page.locator(".records-table tbody tr").count() != 3:
                raise AssertionError("Esc 关闭条件面板不应应用草稿")

            page.screenshot(path=os.path.join(shots, "workspace_1440.png"))
            page.get_by_role("button", name="切换到深色主题").click()
            page.wait_for_timeout(160)
            page.screenshot(path=os.path.join(shots, "workspace_dark_1440.png"))
            page.get_by_role("button", name="切换到浅色主题").click()

            page.get_by_role("button", name="收起侧栏").click(
                position={"x": 18, "y": 19}
            )
            page.wait_for_timeout(320)
            if page.locator(".app.rail").count() != 1:
                raise AssertionError("页脚收起侧栏失败")
            if page.locator(".sidebar").get_attribute("data-state") != "rail":
                raise AssertionError("手动收起后指针仍在 Rail 上，却立即弹回")
            rail_main_left = page.locator(".main").bounding_box()["x"]
            rail_width = page.locator(".sidebar").evaluate(
                "el => Math.round(el.getBoundingClientRect().width)"
            )
            if rail_width > 80:
                raise AssertionError(f"Rail 宽度异常: {rail_width}")
            page.screenshot(path=os.path.join(shots, "sidebar_rail_1440.png"))
            collapse_metrics = page.locator(".sidebar-collapse").evaluate(
                """el => ({
                  h: Math.round(el.getBoundingClientRect().height),
                  icon: Math.round(el.querySelector('svg').getBoundingClientRect().width),
                })"""
            )
            if collapse_metrics["h"] > 42 or collapse_metrics["icon"] < 16:
                raise AssertionError(f"Rail 页脚折叠按钮尺寸异常: {collapse_metrics}")
            rail_icon_y = page.locator(".sidebar .nav-link .nav-icon").first.evaluate(
                "el => el.getBoundingClientRect().y"
            )
            rail_top = page.locator(".sidebar").bounding_box()["y"]
            first_link_top = page.locator(".sidebar .nav-link").first.bounding_box()["y"]
            if first_link_top - rail_top > 22:
                raise AssertionError(
                    f"Rail 首项顶部空白过大: {first_link_top - rail_top}px"
                )
            rail_groups = page.evaluate(
                """() => {
                  const groups = Array.from(document.querySelectorAll('.sidebar .nav-group'));
                  if (groups.length < 2) return null;
                  const leftLinks = groups[0].querySelectorAll('.nav-link');
                  const rightLink = groups[1].querySelector('.nav-link');
                  if (!leftLinks.length || !rightLink) return null;
                  const a = leftLinks[leftLinks.length - 1].getBoundingClientRect();
                  const b = rightLink.getBoundingClientRect();
                  const line = getComputedStyle(groups[1], '::before');
                  return {
                    gap: Math.round(b.top - a.bottom),
                    lineHeight: line.height,
                    lineColor: line.backgroundColor,
                    lineContent: line.content,
                  };
                }"""
            )
            if not rail_groups:
                raise AssertionError("Rail 分组结构缺失")
            # 焦点环需要 6px 项间距和 32px 标题槽；组间空白上限按当前结构放宽到 36px。
            if rail_groups["gap"] > 36:
                raise AssertionError(f"Rail 组间空白过大: {rail_groups['gap']}px")
            if (
                rail_groups["lineContent"] == "none"
                or rail_groups["lineHeight"] != "1px"
                or rail_groups["lineColor"] == "rgba(0, 0, 0, 0)"
            ):
                raise AssertionError(f"Rail 组间缺少可见分隔线: {rail_groups}")

            page.mouse.move(900, 700)
            page.wait_for_timeout(80)
            page.locator(".sidebar").hover()
            page.wait_for_timeout(480)
            if page.locator(".sidebar").get_attribute("data-state") != "peek":
                raise AssertionError("Rail 悬停未进入临时展开")
            peek_width = page.locator(".sidebar").evaluate(
                "el => Math.round(el.getBoundingClientRect().width)"
            )
            if peek_width < 240:
                raise AssertionError(f"悬停展开宽度异常: {peek_width}")
            if abs(page.locator(".main").bounding_box()["x"] - rail_main_left) > 1:
                raise AssertionError("悬停展开推挤了主内容槽宽")
            peek_icon_y = page.locator(".sidebar .nav-link .nav-icon").first.evaluate(
                "el => el.getBoundingClientRect().y"
            )
            if abs(peek_icon_y - rail_icon_y) > 1:
                raise AssertionError(
                    f"悬停展开使导航图标位移: {rail_icon_y} -> {peek_icon_y}"
                )
            page.screenshot(path=os.path.join(shots, "sidebar_peek_1440.png"))
            page.get_by_role("link", name="运行参数", exact=True).click()
            page.wait_for_function(
                "window.location.pathname === '/advanced/runtime'", timeout=10_000
            )
            page.wait_for_selector("text=速度档位", timeout=10_000)
            if page.locator(".sidebar").get_attribute("data-state") != "peek":
                raise AssertionError("点击导航后不应立即收起，应在鼠标离开后再收起")
            page.get_by_role("link", name="DNS 记录", exact=True).click()
            page.wait_for_selector(".records-table tbody tr", timeout=10_000)
            page.locator("#main").focus()

            page.mouse.move(900, 700)
            page.wait_for_timeout(320)
            if page.locator(".sidebar").get_attribute("data-state") != "rail":
                raise AssertionError("指针离开后侧栏未回到 Rail")

            page.get_by_role("button", name="保持展开").click()
            page.wait_for_timeout(320)
            if page.locator(".app.rail").count() != 0:
                raise AssertionError("页脚保持展开失败")
            page.get_by_role("link", name="运行参数", exact=True).click()
            page.wait_for_function(
                "window.location.pathname === '/advanced/runtime'", timeout=10_000
            )
            page.wait_for_selector("text=速度档位", timeout=10_000)
            if page.locator(".sidebar").get_attribute("data-state") != "pinned":
                raise AssertionError("固定展开时点击导航不应收起侧栏")
            page.get_by_role("link", name="DNS 记录", exact=True).click()
            page.wait_for_selector(".records-table tbody tr", timeout=10_000)
            if page.locator(".sidebar").get_attribute("data-state") != "pinned":
                raise AssertionError("固定展开时点击导航不应收起侧栏")

            page.keyboard.press("[")
            page.wait_for_timeout(320)
            if page.locator(".app.rail").count() != 1:
                raise AssertionError("快捷键 [ 未收起侧栏")

            page.evaluate("document.activeElement?.blur()")
            page.locator(".sidebar-collapse").focus()
            page.wait_for_timeout(100)
            if page.locator(".sidebar").get_attribute("data-state") != "peek":
                raise AssertionError("键盘进入 Rail 未临时展开")

            page.keyboard.press("Escape")
            page.wait_for_timeout(120)
            if page.locator(".sidebar").get_attribute("data-state") != "rail":
                raise AssertionError("Esc 未收起临时展开")
            if not page.evaluate(
                "document.activeElement?.classList.contains('sidebar-collapse')"
            ):
                raise AssertionError("Esc 收起后焦点未回到侧栏折叠按钮")

            page.get_by_role("button", name="保持展开").click()
            page.wait_for_timeout(320)
            if page.locator(".app.rail").count() != 0:
                raise AssertionError("恢复展开侧栏失败")

            page.get_by_role("button", name="新增记录").click()
            page.wait_for_selector("#add-record-title", timeout=10_000)
            page.wait_for_timeout(80)
            if not page.evaluate(
                'document.activeElement?.id === "add-record-name"'
            ):
                raise AssertionError("新增记录弹窗首焦不在名称输入框")
            page.keyboard.press("Escape")
            page.wait_for_selector("#add-record-title", state="detached", timeout=5_000)
            page.wait_for_timeout(80)
            if not page.evaluate(
                'document.activeElement?.hasAttribute("data-add-record")'
            ):
                raise AssertionError("新增记录弹窗关闭后焦点未回到触发器")

            boxes = page.locator(".records-table tbody input[type=checkbox]")
            boxes.nth(0).check()
            boxes.nth(1).check()
            page.locator(".bulk-bar").get_by_role(
                "button", name="改选中内容"
            ).click()
            page.locator("#bulk-content-input").fill("198.51.100.88")
            page.get_by_role("button", name="确认写入").click()
            page.wait_for_selector("text=已更新 2 条记录内容", timeout=10_000)
            page.screenshot(path=os.path.join(shots, "bulk_content_1440.png"))

            boxes.nth(0).check()
            page.locator(".bulk-bar").get_by_role("button", name="删除", exact=True).click()
            page.get_by_text("我已核对范围，确认删除").click()
            page.get_by_role("button", name="删除 1 条").click()
            page.wait_for_selector("text=已删除 1 条记录", timeout=10_000)

            page.get_by_role("button", name="批量操作").click()
            page.wait_for_selector(".drawer.open", timeout=10_000)
            page.wait_for_timeout(80)
            if page.locator(".drawer").get_attribute("aria-modal") is not None:
                raise AssertionError("宽屏批量抽屉不应按模态打开")
            if not page.evaluate(
                'document.activeElement?.getAttribute("aria-label") === "关闭面板"'
            ):
                raise AssertionError("批量抽屉打开后首焦不在关闭按钮")
            page.get_by_role("button", name="关闭面板", exact=True).click()
            page.wait_for_timeout(240)
            if page.locator(".drawer.open").count() != 0:
                raise AssertionError("批量抽屉未关闭")
            if not page.evaluate(
                "document.activeElement?.textContent?.includes('批量操作')"
            ):
                raise AssertionError("批量抽屉关闭后焦点未回到触发器")
            page.get_by_role("button", name="批量操作").click()
            page.wait_for_selector(".drawer.open", timeout=10_000)
            page.wait_for_timeout(240)
            page.locator(".action-card", has_text="更新记录内容").click()
            page.locator(".drawer .inspector-body").get_by_placeholder(
                "198.51.100.10 或 target.example.net"
            ).fill("198.51.100.77")
            page.get_by_role("button", name="预览变更").click()
            page.wait_for_selector("text=预览 · 尚未执行", timeout=10_000)
            page.wait_for_selector("text=预览任务返回 3 条变更", timeout=10_000)
            if "job-9002" not in page.locator(".preview-job").inner_text():
                raise AssertionError("预览任务 ID 未显示")
            page.screenshot(path=os.path.join(shots, "preview_1440.png"))

            page.get_by_role("tab", name="任务").click()
            page.locator(".task-row", has_text="job-9002").click()
            page.wait_for_selector("text=TASK DETAIL", timeout=10_000)
            page.wait_for_selector("text=执行时间线", timeout=10_000)
            page.wait_for_selector("text=任务开始", timeout=10_000)
            page.wait_for_selector("text=账号完成", timeout=10_000)
            page.wait_for_selector("text=原始日志", timeout=10_000)
            page.screenshot(path=os.path.join(shots, "task_1440.png"))

            page.get_by_role("tab", name="操作").click()
            records_before_edit = sum(
                1
                for method, path in data_requests
                if method == "GET" and path.endswith("/api/v1/records")
            )
            page.locator(".records-table tbody .row-action").first.click()
            page.wait_for_selector("#edit-record-title", timeout=10_000)
            page.wait_for_timeout(80)
            if not page.evaluate(
                'document.activeElement?.id === "edit-record-name"'
            ):
                raise AssertionError("编辑记录弹窗首焦不在名称输入框")
            page.get_by_role("button", name="保存记录").click()
            page.wait_for_selector("text=记录已保存", timeout=10_000)
            page.wait_for_selector("#edit-record-title", state="detached", timeout=5_000)
            page.wait_for_timeout(80)
            records_after_edit = sum(
                1
                for method, path in data_requests
                if method == "GET" and path.endswith("/api/v1/records")
            )
            if records_after_edit != records_before_edit:
                raise AssertionError("编辑保存后重新拉取了整表记录")
            active_class = page.evaluate(
                "document.activeElement?.className || ''"
            )
            if "row-action" not in active_class and "records-panel" not in active_class:
                raise AssertionError("编辑记录弹窗关闭后焦点未回到行操作或记录区")

            row = page.locator(".records-table tbody tr").first
            row.locator(".row-action", has_text="删除").click()
            page.wait_for_selector("#bulk-delete-title", timeout=10_000)
            if page.locator("#bulk-delete-title").inner_text() != "删除记录":
                raise AssertionError("单条删除确认标题不正确")
            page.get_by_text("我已核对范围，确认删除").click()
            page.get_by_role("button", name="删除 1 条").click()
            page.wait_for_selector("text=已删除 1 条记录", timeout=10_000)
            page.wait_for_selector("#bulk-delete-title", state="detached", timeout=5_000)

            page.get_by_role("button", name="新增记录").click()
            page.wait_for_selector("#add-record-title", timeout=10_000)
            page.locator("#add-record-name").fill("_webui-accept-add")
            page.locator("#add-record-content").fill("198.51.100.99")
            jobs_before_add = len(job_posts)
            page.get_by_role("button", name="保存记录").click()
            page.wait_for_selector("text=记录已创建", timeout=10_000)
            page.wait_for_selector("#add-record-title", state="detached", timeout=5_000)
            if len(job_posts) != jobs_before_add:
                raise AssertionError("新增记录仍然提交了预览任务")
            if not record_posts:
                raise AssertionError("新增记录未直接写入 /api/v1/records")
            add_payload = record_posts[-1]
            if add_payload.get("zone") != "example.com":
                raise AssertionError("新增记录写入范围不是当前域名")
            if add_payload.get("name") != "_webui-accept-add":
                raise AssertionError("新增记录名称未提交")
            if add_payload.get("type") != "A":
                raise AssertionError("新增记录类型未提交")
            if add_payload.get("content") != "198.51.100.99":
                raise AssertionError("新增记录内容未提交")
            if add_payload.get("proxied") is not True:
                raise AssertionError("新增记录未提交代理状态")
            page.screenshot(path=os.path.join(shots, "add_record_1440.png"))

            page.screenshot(path=os.path.join(shots, "drawer_1440.png"))
            page.get_by_role("link", name="配置向导", exact=True).click()
            page.wait_for_function(
                "window.location.pathname === '/advanced/provision'", timeout=10_000
            )
            page.wait_for_function(
                "document.querySelector('.sidebar .nav-link[aria-current=\"page\"]')?.textContent?.includes('配置向导')",
                timeout=10_000,
            )
            if (
                page.get_by_role("link", name="配置向导", exact=True).get_attribute(
                    "aria-current"
                )
                != "page"
            ):
                raise AssertionError("侧栏高级工具默认项不是配置向导")
            page.screenshot(path=os.path.join(shots, "advanced_1440.png"), full_page=True)

            page.get_by_role("link", name="历史与审计", exact=True).click()
            page.wait_for_function(
                "window.location.pathname === '/advanced/history'", timeout=10_000
            )
            page.wait_for_selector("text=job-9002", timeout=10_000)
            page.get_by_role("button", name="审计日志").click()
            page.wait_for_selector("text=bulk_update", timeout=10_000)
            page.screenshot(
                path=os.path.join(shots, "advanced_history_1440.png"), full_page=True
            )

            # 旧 /advanced/find 重定向到域名管理页；跨账号查找移入页头弹窗。
            page.goto(base + "/advanced/find", wait_until="networkidle")
            page.wait_for_function(
                "window.location.pathname === '/zones'", timeout=10_000
            )
            page.wait_for_selector("[data-zones-page]", timeout=10_000)
            if page.get_by_role("link", name="跨账号查找", exact=True).count() != 0:
                raise AssertionError("高级工具仍保留旧跨账号查找入口")
            page.locator("[data-find-trigger]").click()
            page.wait_for_selector("[data-find-dialog]", timeout=10_000)
            find_input = page.locator("[data-find-input]")
            find_input.wait_for(timeout=10_000)
            if not find_input.evaluate(
                "el => document.activeElement === el"
            ):
                raise AssertionError("跨账号查找弹窗首焦不在域名清单输入框")
            find_input.fill(
                "example.com\nshop.example.net\nnot valid !!!\nexample.com"
            )
            page.locator("[data-find-parse]").click()
            page.wait_for_selector("[data-find-preview]", timeout=10_000)
            preview_text = page.locator("[data-find-preview]").inner_text()
            for expected in ["有效 2 个域名", "忽略重复 1 条", "无效 1 条"]:
                if expected not in preview_text:
                    raise AssertionError(f"清单解析预览缺少内容: {expected}")
            page.locator("[data-find-invalid] summary").click()
            if "not valid !!!" not in page.locator("[data-find-invalid]").inner_text():
                raise AssertionError("无效行明细未展示原始行")
            page.screenshot(
                path=os.path.join(shots, "find_batch_setup_1440.png"),
                full_page=True,
            )

            find_batch_state["next_scenario"] = "normal"
            page.locator("[data-find-start]").click()
            page.wait_for_selector("[data-find-summary]", timeout=10_000)
            page.wait_for_selector(
                '[data-find-summary][data-find-status="running"]',
                timeout=10_000,
            )
            if page.locator('[data-find-slot="active"]').count() < 1:
                raise AssertionError("运行中未展示活跃并发槽位")
            page.screenshot(
                path=os.path.join(shots, "find_batch_running_1440.png"),
                full_page=True,
            )
            page.wait_for_selector(
                '[data-find-domain-state="done"][data-find-domain="example.com"]',
                timeout=15_000,
            )
            if (
                not find_batch_posts
                or find_batch_posts[-1].get("stop_on_first") is not True
                or "shop.example.net" not in find_batch_posts[-1].get("text", "")
            ):
                raise AssertionError("跨账号查找未提交域名清单或默认未启用命中即停")
            if not find_batch_preview_posts:
                raise AssertionError("清单解析未调用后端预览接口")
            if page.locator("[data-find-summary]").get_attribute("data-find-status") != "done":
                raise AssertionError("批量查找未收敛为完成态")
            if "命中 1 个账号" not in page.locator("[data-find-stats]").inner_text():
                raise AssertionError("批量查找统计缺少命中计数")
            summary_rows = page.locator("[data-find-domain-table] tbody tr")
            if summary_rows.count() != 2:
                raise AssertionError("按域名汇总表行数异常")
            if (
                page.locator(
                    '[data-find-domain="example.com"]'
                ).get_attribute("data-find-domain-stopped")
                != "1"
            ):
                raise AssertionError("命中即停域名未标记提前停止")
            page.wait_for_selector('[data-find-outcome="done"]', timeout=10_000)

            # 命中结果单击打开详情弹窗：Zone 信息 + DNS 记录，不离开域名管理页。
            find_rows = page.locator(
                '[aria-label="跨账号查找命中结果"] tbody tr.find-result-row'
            )
            if find_rows.count() != 1:
                raise AssertionError("跨账号查找命中结果行数量异常")
            if find_rows.first.locator(".table-action", has_text="打开工作台").count() != 1:
                raise AssertionError("命中结果缺少原有“打开工作台”操作")
            find_rows.first.locator("td").nth(1).click()
            page.wait_for_selector("#find-detail-title", timeout=10_000)
            if page.locator("#find-detail-title").inner_text().strip() != "example.com":
                raise AssertionError("详情弹窗标题不是命中域名")
            page.wait_for_selector(".domain-records-table tbody tr", timeout=10_000)
            if page.locator(".domain-records-table tbody tr").count() != 3:
                raise AssertionError("详情弹窗 DNS 记录行数异常")
            detail_text = page.locator(".domain-detail-modal").inner_text()
            for expected in [
                "账号",
                "t1",
                "Zone ID",
                "z1",
                "已激活",
                "扫描耗时",
                "1.4 秒",
                "Nameservers",
                "ns1.example.com",
                "ns2.example.com",
                "DNS 记录",
                "共 3 条",
                "203.0.113.10",
                "origin.example.net",
            ]:
                if expected not in detail_text:
                    raise AssertionError(f"详情弹窗缺少内容: {expected}")
            if page.evaluate("window.location.pathname") != "/zones":
                raise AssertionError("打开详情弹窗不应离开域名管理页")
            page.screenshot(path=os.path.join(shots, "find_detail_1440.png"))
            page.keyboard.press("Escape")
            page.wait_for_selector("#find-detail-title", state="detached", timeout=5_000)

            # 域名按钮可键盘聚焦；关闭后焦点回到触发按钮。
            domain_link = page.locator(".find-domain-link").first
            domain_link.focus()
            page.keyboard.press("Enter")
            page.wait_for_selector("#find-detail-title", timeout=10_000)
            page.keyboard.press("Escape")
            page.wait_for_selector("#find-detail-title", state="detached", timeout=5_000)
            if not page.evaluate(
                "document.activeElement?.classList.contains('find-domain-link')"
            ):
                raise AssertionError("详情弹窗关闭后焦点未回到域名按钮")

            continue_button = page.locator('[data-find-primary-action="continue"]')
            if continue_button.count() != 1:
                raise AssertionError("命中即停终态缺少“继续查询剩余”主操作")
            continue_button.click()
            page.wait_for_selector('[data-find-outcome="done"]', timeout=10_000)
            page.wait_for_function(
                "document.querySelector('[data-find-stats]')?.innerText?.includes('4/4')",
                timeout=10_000,
            )
            if not find_batch_continue_posts:
                raise AssertionError("继续查询未调用后端")
            page.wait_for_selector(
                '[data-find-domain="example.com"][data-find-domain-stopped="0"]',
                timeout=10_000,
            )

            # 取消查找：活跃阶段禁止关闭，取消后保留已完成结果并可继续查询。
            page.locator("[data-find-reset]").click()
            page.wait_for_selector("[data-find-setup]", timeout=10_000)
            find_batch_state["next_scenario"] = "cancel"
            find_input = page.locator("[data-find-input]")
            find_input.fill("example.com\nshop.example.net")
            page.locator("[data-find-start]").click()
            page.wait_for_selector("[data-find-summary]", timeout=10_000)
            page.wait_for_selector('[data-find-cancel]', timeout=10_000)
            if page.locator("[data-find-dialog] .icon-button").is_enabled():
                raise AssertionError("查找进行中关闭按钮不应可用")
            page.keyboard.press("Escape")
            if "暂不能关闭弹窗" not in page.locator("[data-find-close-hint]").inner_text():
                raise AssertionError("查找进行中按 Esc 未提示禁止关闭")
            page.locator("[data-find-cancel]").click()
            page.wait_for_selector('[data-find-outcome="cancelled"]', timeout=10_000)
            if not find_batch_cancel_posts:
                raise AssertionError("取消查找未调用后端")
            page.locator(".find-actions button", has_text="关闭").click()
            page.wait_for_selector("[data-find-dialog]", state="detached", timeout=5_000)
            if page.evaluate("sessionStorage.getItem('cf-find-batch-scan')") is not None:
                raise AssertionError("关闭弹窗后未清理查找任务标识")

            # 服务重启后旧查找记录失效：自动清理并提示重新查找。
            expected_resource_errors["remaining"] = 1
            page.evaluate(
                "sessionStorage.setItem('cf-find-batch-scan', 'fb-expired')"
            )
            page.reload(wait_until="networkidle")
            page.wait_for_selector("[data-find-dialog]", timeout=10_000)
            page.wait_for_selector("text=上次查找记录已失效", timeout=10_000)
            if page.evaluate("sessionStorage.getItem('cf-find-batch-scan')") is not None:
                raise AssertionError("失效查找 ID 未从 sessionStorage 清理")
            if page.locator("[data-find-error]").count():
                raise AssertionError("失效查找仍显示红色错误")
            if not page.locator("[data-find-input]").is_visible():
                raise AssertionError("失效查找后清单输入表单不可用")
            page.screenshot(
                path=os.path.join(shots, "find_expired_1440.png"),
                full_page=True,
            )
            expected_resource_errors["remaining"] = 0

            # 后端离线：显示中文连接提示，而不是原始 Failed to fetch。
            expected_resource_errors["remaining"] = 2
            page.evaluate(
                "sessionStorage.setItem('cf-find-batch-scan', 'fb-offline')"
            )
            page.reload(wait_until="networkidle")
            page.wait_for_selector("[data-find-dialog]", timeout=10_000)
            page.wait_for_selector("text=无法连接服务", timeout=10_000)
            if page.get_by_text("Failed to fetch").count():
                raise AssertionError("仍显示原始 Failed to fetch")
            if not page.locator("[data-find-load-error]").is_visible():
                raise AssertionError("离线时未显示查找状态读取失败块")
            page.screenshot(
                path=os.path.join(shots, "find_offline_1440.png"),
                full_page=True,
            )
            expected_resource_errors["remaining"] = 0
            page.locator("[data-find-dialog] .icon-button").click()
            page.wait_for_selector("[data-find-dialog]", state="detached", timeout=5_000)
            pick_account(page)
            pick_zone(page)

            page.get_by_role("link", name="邮箱转发", exact=True).click()
            page.wait_for_selector("text=邮箱转发（Email Routing）", timeout=10_000)
            email_panel = page.locator("section.panel").filter(
                has_text="邮箱转发（Email Routing）"
            )
            email_panel.get_by_text("邮箱转发注意事项（首次配置必看）").click()
            if not email_panel.get_by_text("目标邮箱必须先验证").is_visible():
                raise AssertionError("邮箱转发注意事项未展开")
            if not email_panel.get_by_text(
                "owner@example.com", exact=True
            ).first.is_visible():
                raise AssertionError("账号级目标地址未显示")
            if not email_panel.get_by_text(
                "已验证 · 本账号域名可直接复用", exact=True
            ).first.is_visible():
                raise AssertionError("已验证目标地址未标记可复用")
            email_panel.get_by_role("button", name="添加新目标邮箱").click()
            email_panel.get_by_placeholder("you@example.com").fill("new@example.com")
            email_panel.get_by_role("button", name="添加并发送验证").click()
            page.wait_for_selector("text=已添加目标邮箱，Cloudflare 已发送验证邮件", timeout=10_000)
            email_panel.get_by_text("new@example.com", exact=True).first.wait_for(
                timeout=10_000
            )
            if not email_panel.get_by_text(
                "待验证 · 请检查收件箱和垃圾箱", exact=True
            ).first.is_visible():
                raise AssertionError("新目标邮箱未显示待验证状态")
            if not email_panel.get_by_text(
                "验证完成前不能完成 catch-all 配置；请不要先切换 MX。"
            ).is_visible():
                raise AssertionError("未启用的域名未阻止待验证目标")
            email_panel.get_by_text("owner@example.com", exact=True).first.click()
            page.wait_for_timeout(120)
            if not email_panel.get_by_role(
                "radio", name="选择 owner@example.com"
            ).is_checked():
                raise AssertionError("点击目标地址条目未选中对应单选")
            if not email_panel.get_by_role(
                "button", name="启用转发并设置 catch-all"
            ).is_visible():
                raise AssertionError("切回已验证地址后未恢复完成入口")
            email_panel.get_by_role(
                "button", name="启用转发并设置 catch-all"
            ).click()
            page.wait_for_selector("text=邮箱转发已配置到 owner@example.com", timeout=10_000)
            if not email_panel.get_by_text(
                "已启用", exact=True
            ).first.is_visible():
                raise AssertionError("完成配置后未显示已启用状态")
            pending_details = email_panel.locator("details.email-routing-more")
            if not pending_details.evaluate("el => el.open"):
                email_panel.get_by_text("账号内待验证地址（2）").click()
                page.wait_for_timeout(100)
            email_panel.get_by_role(
                "radio", name="选择 new@example.com"
            ).check()
            page.wait_for_timeout(120)
            if not email_panel.get_by_text(
                "尚未验证；验证完成前不会改动当前 catch-all。"
            ).is_visible():
                raise AssertionError("待验证目标邮箱未说明当前路由保持不变")
            if not email_panel.get_by_text(
                "catch-all → owner@example.com", exact=True
            ).is_visible():
                raise AssertionError("待验证目标邮箱未保留当前 catch-all 状态")
            for width in (1024, 768):
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_timeout(140)
                panel_overflow = page.evaluate(
                    "document.documentElement.scrollWidth - window.innerWidth"
                )
                if panel_overflow > 1:
                    raise AssertionError(
                        f"{width} 邮箱转发面板横滚 {panel_overflow}px"
                    )
                account_scope = email_panel.locator(
                    ".email-routing-scope"
                ).first.bounding_box()
                domain_scope = email_panel.locator(
                    ".email-routing-scope"
                ).nth(1).bounding_box()
                if (
                    not account_scope
                    or not domain_scope
                    or domain_scope["y"] < account_scope["y"] + account_scope["height"]
                ):
                    raise AssertionError(f"{width} 邮箱转发面板未按单列堆叠")
                page.screenshot(
                    path=os.path.join(shots, f"email_routing_{width}.png"),
                    full_page=True,
                )
            page.set_viewport_size({"width": 1440, "height": 900})
            page.wait_for_timeout(140)
            email_panel.scroll_into_view_if_needed()
            page.wait_for_timeout(120)
            page.screenshot(path=os.path.join(shots, "email_routing_view_1440.png"))
            page.screenshot(
                path=os.path.join(shots, "email_routing_1440.png"), full_page=True
            )
            page.get_by_role("button", name="切换到深色主题").click()
            page.wait_for_timeout(160)
            if page.locator("html").get_attribute("data-theme") != "dark":
                raise AssertionError("邮箱转发面板深色主题未生效")
            page.screenshot(
                path=os.path.join(shots, "email_routing_dark_1440.png"),
                full_page=True,
            )
            page.get_by_role("button", name="切换到浅色主题").click()
            page.wait_for_timeout(160)
            if page.locator("html").get_attribute("data-theme") != "light":
                raise AssertionError("邮箱转发面板浅色主题未恢复")

            page.get_by_role("link", name="配置向导", exact=True).click()
            page.wait_for_selector("text=域名配置向导", timeout=10_000)
            provision_panel = page.locator("section.panel").filter(
                has_text="域名配置向导"
            )
            provision_target = provision_panel.get_by_label("邮箱转发目标")
            provision_target.wait_for(timeout=10_000)
            provision_target.locator(
                'option[value="owner@example.com"]'
            ).wait_for(state="attached", timeout=10_000)
            option_texts = provision_target.locator("option").all_inner_texts()
            if "owner@example.com" not in option_texts:
                raise AssertionError("provision 未列出已验证目标地址")
            if "new@example.com" in option_texts:
                raise AssertionError("provision 列出了待验证目标地址")
            preview_button = provision_panel.get_by_role(
                "button", name="预览配置"
            )
            if not preview_button.is_disabled():
                raise AssertionError("provision 缺少已验证目标时仍可预览")
            if not provision_panel.get_by_text(
                "邮箱步骤已开启，请选择一个已验证目标地址"
            ).is_visible():
                raise AssertionError("provision 未说明需要选择已验证目标")
            if not provision_panel.get_by_role(
                "button", name="使用 owner@example.com"
            ).is_visible():
                raise AssertionError("provision 未提供使用已验证目标的快捷操作")
            page.screenshot(
                path=os.path.join(shots, "provision_email_blocked_1440.png")
            )
            provision_panel.get_by_role(
                "button", name="使用 owner@example.com"
            ).click()
            if provision_target.input_value() != "owner@example.com":
                raise AssertionError("provision 快捷选择未写入目标地址")
            if preview_button.is_disabled():
                raise AssertionError("provision 选择已验证目标后仍不可预览")
            provision_target.select_option("")
            provision_panel.get_by_role(
                "checkbox", name="邮箱", exact=True
            ).uncheck()
            if preview_button.is_disabled():
                raise AssertionError("provision 关闭邮箱步骤后仍不可预览")
            provision_panel.get_by_role(
                "checkbox", name="邮箱", exact=True
            ).check()
            if not preview_button.is_disabled():
                raise AssertionError("provision 重新开启邮箱步骤后未阻断")
            provision_target.select_option("owner@example.com")
            page.screenshot(
                path=os.path.join(shots, "provision_email_target_1440.png")
            )
            preview_button.click()
            page.wait_for_selector("text=provision 预览已提交", timeout=10_000)
            if not job_posts or job_posts[-1].get("forward_email") != "owner@example.com":
                raise AssertionError("provision 预览未携带已验证目标地址")
            if not job_posts[-1].get("do_email"):
                raise AssertionError("provision 预览未标记邮箱步骤")
            if not any(
                path.endswith("/api/v1/email-routing/complete")
                for _method, path in data_requests
            ):
                raise AssertionError("未提交邮箱转发完成请求")

            page.get_by_role("button", name="回到工作台").click()
            page.wait_for_selector(".records-table tbody tr", timeout=10_000)
            page.reload(wait_until="networkidle")
            pick_account(page)
            pick_zone(page, selector=".records-table tbody tr:not(.skeleton-row)")
            page.get_by_role("button", name="批量操作", exact=True).click()
            page.wait_for_selector(".drawer.open", timeout=10_000)
            drawer = page.locator(".drawer.open")
            drawer.locator(".action-card", has_text="域名配置向导").click()
            inspector_target = drawer.get_by_label("邮箱转发目标")
            inspector_target.wait_for(timeout=10_000)
            inspector_target.locator(
                'option[value="owner@example.com"]'
            ).wait_for(state="attached", timeout=10_000)
            inspector_options = inspector_target.locator("option").all_inner_texts()
            if "owner@example.com" not in inspector_options:
                raise AssertionError("Inspector 未列出已验证目标地址")
            if "new@example.com" in inspector_options:
                raise AssertionError("Inspector 列出了待验证目标地址")
            if drawer.get_by_placeholder("admin@example.com").count():
                raise AssertionError("Inspector 仍保留目标邮箱自由输入")
            inspector_target.select_option("owner@example.com")
            if drawer.get_by_role("button", name="预览变更").is_disabled():
                raise AssertionError("Inspector 选择已验证目标后不可预览")
            page.screenshot(path=os.path.join(shots, "inspector_provision_1440.png"))
            drawer.get_by_role("button", name="关闭面板", exact=True).click()
            page.wait_for_timeout(200)

            page.get_by_role("link", name="范围附件", exact=True).click()
            page.wait_for_selector("text=白名单 / 重跑清单", timeout=10_000)
            file_input = page.locator(".drop-zone input[type=file]").first
            with tempfile.NamedTemporaryFile(
                "w", suffix=".txt", delete=False, encoding="utf-8"
            ) as handle:
                handle.write("example.com\nshop.example.net\n")
                whitelist_file = handle.name
            file_input.set_input_files(whitelist_file)
            page.wait_for_selector("text=已附加 2 个域名", timeout=10_000)
            os.unlink(whitelist_file)

            page.get_by_role("button", name="回到工作台").click()
            page.wait_for_selector("text=白名单 2 域", timeout=10_000)
            page.screenshot(path=os.path.join(shots, "attachment_1440.png"))

            page.wait_for_selector(".records-table tbody tr", timeout=10_000)
            resize_handle = page.locator('.col-resizer[data-column="name"]')
            resize_handle.focus()
            page.keyboard.press("ArrowRight")
            page.keyboard.press("ArrowRight")
            page.wait_for_timeout(80)
            resized_width = round(
                page.locator(".records-table thead th").nth(1).bounding_box()["width"]
            )
            page.reload(wait_until="networkidle")
            pick_account(page)
            pick_zone(page, selector=".records-table tbody tr:not(.skeleton-row)")
            reloaded_width = round(
                page.locator(".records-table thead th").nth(1).bounding_box()["width"]
            )
            if reloaded_width != resized_width:
                raise AssertionError(
                    f"刷新后列宽未保持: {resized_width} -> {reloaded_width}"
                )
            page.locator('.col-resizer[data-column="name"]').focus()
            page.keyboard.press("Enter")
            page.wait_for_timeout(80)

            page.locator("[data-domain-menu]").click()
            page.locator("[data-domain-manage]").click()
            page.wait_for_function(
                "window.location.pathname === '/zones'", timeout=10_000
            )
            page.wait_for_selector("[data-zones-page]", timeout=10_000)
            page.wait_for_selector("[data-zone-row]", timeout=10_000)
            if page.locator("[data-zone-row]").count() != 2:
                raise AssertionError("域名管理页未显示账号域名")
            if "ns1.example.com" not in page.locator(
                '[data-zone-row="example.com"]'
            ).inner_text():
                raise AssertionError("域名管理页未显示 nameservers")
            page.locator("[data-add-zone]").click()
            page.wait_for_selector(".zone-add-modal", timeout=10_000)
            param_inputs = page.locator(".zone-params-grid input")
            if (
                param_inputs.nth(0).input_value() != "2"
                or param_inputs.nth(1).input_value() != "0.5"
                or param_inputs.nth(2).input_value() != "5"
            ):
                raise AssertionError("批量建域默认执行参数不符合保守档位")
            page.locator(".zone-add-modal textarea").fill(
                "new.example.org\nexample.com"
            )
            zone_batch_state["scenario"] = "normal"
            page.locator('.zone-add-modal button[type="submit"]').click()
            page.wait_for_selector(".zone-batch-body.is-result", timeout=10_000)
            result_text = page.locator(".zone-add-modal").inner_text()
            if "创建 1" not in result_text or "跳过 1" not in result_text:
                raise AssertionError(f"建域结果汇总异常: {result_text[:300]}")
            if "ns1.new.example.org" not in result_text:
                raise AssertionError("建域结果未显示新 nameservers")
            if "并发 2" not in result_text or "请求间隔 0.5 秒" not in result_text:
                raise AssertionError("建域结果未保留执行参数展示")
            page.screenshot(path=os.path.join(shots, "zones_add_1440.png"))
            page.locator(".zone-add-modal").get_by_role(
                "button", name="完成", exact=True
            ).click()
            page.wait_for_selector(".zone-add-modal", state="detached", timeout=5_000)
            page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 3",
                timeout=10_000,
            )
            zone_name_header = page.locator(".zones-table thead th").filter(
                has=page.get_by_role("button", name="域名", exact=True)
            ).first
            zone_name_button = zone_name_header.get_by_role(
                "button", name="域名", exact=True
            )
            if zone_name_header.get_attribute("aria-sort") != "none":
                raise AssertionError("域名表初始 aria-sort 应为 none")
            if page.locator(".zones-sort").is_visible():
                raise AssertionError("桌面域名表头存在时不应显示工具栏排序下拉")
            zone_name_button.click()
            page.wait_for_timeout(80)
            if zone_name_header.get_attribute("aria-sort") != "ascending":
                raise AssertionError("域名表首次点击排序应为升序")
            zone_order = page.locator("[data-zone-row]").evaluate_all(
                "(els) => els.map((el) => el.getAttribute('data-zone-row'))"
            )
            if zone_order != ["example.com", "new.example.org", "shop.example.net"]:
                raise AssertionError(f"域名按名称升序结果异常: {zone_order}")
            zone_name_button.click()
            page.wait_for_timeout(80)
            if zone_name_header.get_attribute("aria-sort") != "descending":
                raise AssertionError("域名表第二次点击排序应为降序")
            zone_order = page.locator("[data-zone-row]").evaluate_all(
                "(els) => els.map((el) => el.getAttribute('data-zone-row'))"
            )
            if zone_order != ["shop.example.net", "new.example.org", "example.com"]:
                raise AssertionError(f"域名按名称降序结果异常: {zone_order}")
            zone_name_button.click()
            page.wait_for_timeout(80)
            if zone_name_header.get_attribute("aria-sort") != "ascending":
                raise AssertionError("域名表第三次点击应切回升序（两态）")
            page.get_by_role("button", name="重置排序", exact=True).click()
            page.wait_for_timeout(80)
            if zone_name_header.get_attribute("aria-sort") != "none":
                raise AssertionError("域名表重置排序后 aria-sort 应回到 none")
            zone_order = page.locator("[data-zone-row]").evaluate_all(
                "(els) => els.map((el) => el.getAttribute('data-zone-row'))"
            )
            if zone_order != ["example.com", "new.example.org", "shop.example.net"]:
                raise AssertionError(f"域名重置排序后未回到默认顺序: {zone_order}")
            zone_status_button = (
                page.locator(".zones-table thead th")
                .filter(has=page.get_by_role("button", name="状态", exact=True))
                .first.get_by_role("button", name="状态", exact=True)
            )
            zone_status_button.click()
            page.wait_for_timeout(80)
            zone_order = page.locator("[data-zone-row]").evaluate_all(
                "(els) => els.map((el) => el.getAttribute('data-zone-row'))"
            )
            if zone_order != ["example.com", "shop.example.net", "new.example.org"]:
                raise AssertionError(f"域名按状态升序结果异常: {zone_order}")
            page.get_by_role("button", name="重置排序", exact=True).click()
            page.wait_for_timeout(80)
            if (
                page.locator(".zones-table thead .check-cell").evaluate(
                    "el => getComputedStyle(el).position"
                )
                != "sticky"
            ):
                raise AssertionError("域名表勾选列未粘左")
            if (
                page.locator(".zones-table thead .sticky-action").evaluate(
                    "el => getComputedStyle(el).position"
                )
                != "sticky"
            ):
                raise AssertionError("域名表操作列未粘右")
            resize_handle = page.locator(
                '.zones-table .col-resizer[data-column="name"]'
            )
            width_before = zone_name_header.bounding_box()["width"]
            resize_handle.focus()
            page.keyboard.press("ArrowRight")
            page.wait_for_timeout(80)
            width_after = zone_name_header.bounding_box()["width"]
            if width_after < width_before + 7:
                raise AssertionError(
                    f"域名表方向键未增加列宽: {width_before} -> {width_after}"
                )
            saved_width = json.loads(
                page.evaluate("localStorage.getItem('cf-zones-cols')")
            )["widths"]["name"]
            if saved_width != round(width_after):
                raise AssertionError(
                    f"域名表列宽未持久化: 实际 {width_after}，存储 {saved_width}"
                )
            resized_width = round(width_after)
            assert_table_baseline(page, ".zones-table")

            zone_display_trigger = page.locator(
                ".zones-toolbar [data-table-display-trigger]"
            )
            zone_display_trigger.click()
            zone_panel = page.locator(".popover-panel.display-panel")
            zone_panel.wait_for(state="visible", timeout=5_000)
            if [
                text.strip()
                for text in zone_panel.locator('[role="tab"]').all_inner_texts()
            ] != ["显示列", "列顺序", "列宽"]:
                raise AssertionError("域名表显示选项页签异常")
            nameservers_checkbox = zone_panel.locator(
                ".display-item", has_text="Nameservers"
            ).locator("input[type=checkbox]")
            nameservers_checkbox.uncheck()
            page.wait_for_timeout(80)
            if (
                page.locator(".zones-table thead th").filter(
                    has=page.get_by_role("button", name="Nameservers", exact=True)
                ).count()
                != 0
            ):
                raise AssertionError("域名表隐藏 Nameservers 后表头仍存在")
            if json.loads(
                page.evaluate("localStorage.getItem('cf-zones-cols')")
            )["columns"].get("nameservers") is not False:
                raise AssertionError("域名表列隐藏未持久化")
            nameservers_checkbox.check()
            page.wait_for_timeout(80)
            zone_panel.get_by_role("tab", name="列顺序", exact=True).click()
            zone_panel.get_by_role("button", name="下移域名", exact=True).click()
            zone_order_keys = page.locator(
                ".zones-table thead th[data-column-key]"
            ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
            if zone_order_keys[:2] != ["status", "name"]:
                raise AssertionError(f"域名表列顺序调整异常: {zone_order_keys}")
            zone_panel.get_by_role(
                "button", name="恢复默认列顺序", exact=True
            ).click()
            page.wait_for_timeout(60)
            zone_panel.get_by_role("button", name="完成", exact=True).click()
            zone_panel.wait_for(state="detached", timeout=5_000)
            page.wait_for_timeout(60)

            # 域名表条件筛选：按域名过滤、chips 移除恢复。
            zone_condition_trigger = page.locator(".zones-toolbar .filter-trigger")
            zone_condition_trigger.click()
            zone_condition_panel = page.locator(
                ".popover-panel.filter-conditions-panel"
            )
            zone_condition_panel.wait_for(state="visible", timeout=5_000)
            zone_condition_panel.get_by_label("第 1 条筛选值").fill("shop")
            zone_condition_panel.get_by_role(
                "button", name="应用筛选", exact=True
            ).click()
            zone_condition_panel.wait_for(state="detached", timeout=5_000)
            page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 1"
                " && !!document.querySelector('[data-zone-row=\"shop.example.net\"]')",
                timeout=5_000,
            )
            zone_chips = page.locator(".zones-panel .table-chips-row")
            if "域名 包含 shop" not in zone_chips.inner_text():
                raise AssertionError(f"域名条件 chips 异常: {zone_chips.inner_text()}")
            zone_chips.get_by_role(
                "button", name="移除筛选：域名 包含 shop", exact=True
            ).click()
            page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 3",
                timeout=5_000,
            )

            # 写入旧版平铺列宽，验证刷新后迁移为新偏好结构并保持宽度。
            page.evaluate(
                "(width) => localStorage.setItem('cf-zones-cols', JSON.stringify({ name: width }))",
                resized_width,
            )
            page.screenshot(path=os.path.join(shots, "zones_table_1440.png"))
            page.reload(wait_until="networkidle")
            page.wait_for_selector("[data-zones-page]", timeout=10_000)
            page.locator(".zones-account select").select_option("t1")
            page.wait_for_selector("[data-zone-row]", timeout=10_000)
            zone_name_header = page.locator(".zones-table thead th").filter(
                has=page.get_by_role("button", name="域名", exact=True)
            ).first
            if round(zone_name_header.bounding_box()["width"]) != resized_width:
                raise AssertionError(
                    f"刷新后域名表列宽未保持: {resized_width} -> {round(zone_name_header.bounding_box()['width'])}"
                )
            migrated_zone_store = json.loads(
                page.evaluate("localStorage.getItem('cf-zones-cols')")
            )
            if migrated_zone_store.get("widths", {}).get("name") != resized_width:
                raise AssertionError(
                    f"旧版平铺列宽未迁移: {migrated_zone_store}"
                )
            if not isinstance(migrated_zone_store.get("columnOrder"), list) or not isinstance(
                migrated_zone_store.get("columns"), dict
            ):
                raise AssertionError(
                    f"旧版列宽迁移后缺少完整偏好结构: {migrated_zone_store}"
                )
            page.locator('.zones-table .col-resizer[data-column="name"]').focus()
            page.keyboard.press("Enter")
            page.wait_for_timeout(80)
            if abs(zone_name_header.bounding_box()["width"] - 210) > 1:
                raise AssertionError("域名表 Enter 未把列宽恢复默认")

            def zone_table_layout_issues() -> list[str]:
                return page.evaluate(
                    """() => {
                      const table = document.querySelector('.zones-table');
                      if (!table) return ['missing-table'];
                      const issues = [];
                      for (const th of table.querySelectorAll('thead th')) {
                        const btn = th.querySelector('button');
                        const handle = th.querySelector('.col-resizer');
                        if (!btn || !handle) continue;
                        const b = btn.getBoundingClientRect();
                        const h = handle.getBoundingClientRect();
                        if (b.right > h.left + 0.5) {
                          issues.push('表头文字与把手重叠:' + (btn.textContent || '').trim());
                        }
                      }
                      for (const td of table.querySelectorAll('tbody td')) {
                        const box = td.getBoundingClientRect();
                        for (const el of td.querySelectorAll('button, input, code')) {
                          const r = el.getBoundingClientRect();
                          if (r.left < box.left - 0.5 || r.right > box.right + 0.5) {
                            issues.push('单元格内容越界:' + el.tagName + ':' + (el.textContent || '').trim().slice(0, 24));
                          }
                        }
                      }
                      return issues;
                    }"""
                )

            default_issues = zone_table_layout_issues()
            if default_issues:
                raise AssertionError(f"域名表默认列宽布局异常: {default_issues}")
            for column_id in ["name", "status", "id", "nameservers"]:
                column_handle = page.locator(
                    f'.zones-table .col-resizer[data-column="{column_id}"]'
                )
                column_handle.focus()
                page.keyboard.press("Home")
                page.wait_for_timeout(60)
                min_issues = zone_table_layout_issues()
                if min_issues:
                    raise AssertionError(
                        f"域名表 {column_id} 最小列宽布局异常: {min_issues}"
                    )
                column_handle.focus()
                page.keyboard.press("Enter")
                page.wait_for_timeout(60)
            page.context.grant_permissions(["clipboard-read", "clipboard-write"])
            page.locator('[data-zone-row="new.example.org"] .check-cell input').check()
            page.wait_for_selector(".zones-bulk-bar", timeout=5_000)
            zone_bulk = page.locator(".zones-bulk-bar")
            if "已选 1 个域名" not in zone_bulk.inner_text():
                raise AssertionError(f"域名批量条计数异常: {zone_bulk.inner_text()}")
            zone_header_check = page.locator(
                ".zones-table thead .check-cell input"
            )
            if not page.evaluate(
                "(el) => el.indeterminate", zone_header_check.element_handle()
            ):
                raise AssertionError("域名表头全选未显示半选状态")
            activate_button = zone_bulk.get_by_role(
                "button", name="批量催激活（1）", exact=True
            )
            activation_requests.clear()
            activate_button.click()
            page.wait_for_function(
                "document.querySelector('.toast')?.textContent.includes('已催激活 1 个域名')",
                timeout=10_000,
            )
            if activation_requests != [{"account": "t1", "zone": "new.example.org"}]:
                raise AssertionError(f"批量催激活请求异常: {activation_requests}")
            expected_resource_errors["remaining"] += 1
            activation_failures["remaining"] = 1
            zone_bulk.get_by_role(
                "button", name="批量催激活（1）", exact=True
            ).click()
            page.wait_for_function(
                "document.querySelector('.toast')?.textContent.includes('失败 1 个')",
                timeout=10_000,
            )
            if "已催激活 0 个" not in page.locator(".toast").inner_text():
                raise AssertionError("批量催激活失败汇总异常")
            zone_bulk.get_by_role("button", name="复制 NS", exact=True).click()
            page.wait_for_function(
                "document.querySelector('.toast')?.textContent.includes('已复制 1 个域名的 NS')",
                timeout=10_000,
            )
            copied_ns = page.evaluate("navigator.clipboard.readText()")
            if copied_ns != "new.example.org: ns1.new.example.org ns2.new.example.org":
                raise AssertionError(f"批量复制 NS 内容异常: {copied_ns!r}")
            selected_split = zone_bulk.locator(
                '[data-split-button="zones-export-selected"]'
            )
            selected_split.locator(".split-button-toggle").click()
            selected_split.locator(
                '[data-split-item="offline-selected"]'
            ).wait_for(timeout=5_000)
            if (
                selected_split.locator(".split-button-toggle").get_attribute(
                    "aria-expanded"
                )
                != "true"
            ):
                raise AssertionError("导出所选 split button 菜单未展开")
            with page.expect_download() as download_info:
                selected_split.locator(
                    '[data-split-item="offline-selected"]'
                ).click()
            download = download_info.value
            export_name = download.suggested_filename
            if not export_name.startswith(
                "zones_detail_offline_selected_"
            ) or not export_name.endswith(".csv"):
                raise AssertionError(f"离线导出所选文件名异常: {export_name}")
            with open(download.path(), "r", encoding="utf-8-sig") as export_file:
                exported = export_file.read()
            exported_rows = list(csv.DictReader(io.StringIO(exported)))
            if (
                list(exported_rows[0].keys()) != DETAIL_CSV_FIELDNAMES
                if exported_rows
                else True
            ):
                raise AssertionError(f"离线导出所选表头异常: {exported[:200]}")
            if (
                len(exported_rows) != 1
                or exported_rows[0]["account"] != "t1"
                or exported_rows[0]["name"] != "new.example.org"
                or exported_rows[0]["source"] != "offline_cache"
                or exported_rows[0]["email_routing_error"] != OFFLINE_EMAIL_NOTE
                or not exported_rows[0]["synced_at"]
                or not exported_rows[0]["exported_at"]
                or exported_rows[0]["error"] != ""
            ):
                raise AssertionError(f"离线导出所选 CSV 内容异常: {exported}")
            page.wait_for_function(
                "document.querySelector('.toast')?.textContent.includes('已离线导出所选缓存 1 行')",
                timeout=10_000,
            )
            zone_header_check.check()
            page.wait_for_function(
                "document.querySelector('.zones-bulk-bar .bulk-count')?.textContent.includes('3')",
                timeout=5_000,
            )
            if not zone_header_check.is_checked():
                raise AssertionError("域名表头全选未选中筛选内全部域名")
            page.locator(".zones-status select").select_option("pending")
            page.wait_for_selector(".zones-bulk-bar", state="detached", timeout=5_000)
            page.locator(".zones-status select").select_option("all")
            page.wait_for_selector("[data-zone-row]", timeout=5_000)
            page.screenshot(path=os.path.join(shots, "zones_1440.png"))

            page.locator('[data-zone-row="shop.example.net"] .check-cell input').check()
            page.locator('[data-zone-row="new.example.org"] .check-cell input').check()
            if "已选 2 个域名" not in page.locator(".zones-bulk-bar").inner_text():
                raise AssertionError("移除前域名选择计数异常")
            page.reload(wait_until="networkidle")
            page.wait_for_selector("[data-zones-page]", timeout=10_000)
            page.locator(".zones-account select").select_option("t1")
            page.wait_for_selector("[data-zone-row]", timeout=10_000)
            if (
                not page.locator(
                    '[data-zone-row="shop.example.net"] .check-cell input'
                ).is_checked()
                or not page.locator(
                    '[data-zone-row="new.example.org"] .check-cell input'
                ).is_checked()
                or page.locator(
                    '[data-zone-row="example.com"] .check-cell input'
                ).is_checked()
            ):
                raise AssertionError("刷新后未恢复已勾选域名")
            zone_bulk = page.locator(".zones-bulk-bar")
            if "已选 2 个域名" not in zone_bulk.inner_text():
                raise AssertionError("刷新后域名批量条计数异常")
            zone_bulk.get_by_role("button", name="移除域名", exact=True).click()
            remove_modal = page.locator(".remove-zones-modal")
            remove_modal.wait_for(timeout=10_000)
            modal_text = remove_modal.inner_text()
            if (
                "从账号移除域名" not in modal_text
                or "shop.example.net" not in modal_text
                or "new.example.org" not in modal_text
                or "待激活" not in modal_text
                or "已激活" not in modal_text
                or "最多同时移除 2 个域名" not in modal_text
            ):
                raise AssertionError(f"移除确认弹窗内容异常: {modal_text[:300]}")
            if (
                page.evaluate(
                    "getComputedStyle(document.querySelector('.remove-zones-modal')).animationName"
                )
                == "none"
            ):
                raise AssertionError("移除弹窗缺少入场过渡动画")
            page.wait_for_timeout(200)
            page.screenshot(path=os.path.join(shots, "zones_remove_confirm_1440.png"))
            remove_submit = remove_modal.get_by_role(
                "button", name="移除 2 个域名", exact=True
            )
            if remove_submit.is_disabled():
                raise AssertionError("二次确认弹窗内移除按钮应可直接点击")
            if remove_modal.locator("input").count() != 0:
                raise AssertionError("移除弹窗不应要求输入确认词")
            focused_text = page.evaluate(
                "document.activeElement?.textContent?.trim() ?? ''"
            )
            if focused_text != "取消":
                raise AssertionError(f"移除弹窗默认焦点应在取消按钮，实际: {focused_text}")
            zone_delete_requests.clear()
            zone_delete_fail_zones.add("new.example.org")
            expected_resource_errors["remaining"] += 1
            hold_paths.add("/api/v1/zones/delete")
            remove_submit.click()
            page.wait_for_selector(
                '.remove-zones-modal[aria-busy="true"]', timeout=5_000
            )
            page.wait_for_selector(
                '[data-remove-item="shop.example.net"][data-remove-status="running"]',
                timeout=5_000,
            )
            page.wait_for_selector(
                '[data-remove-item="new.example.org"][data-remove-status="running"]',
                timeout=5_000,
            )
            wait_until = time.time() + 5
            while (
                len(held_routes.get("/api/v1/zones/delete", [])) < 2
                and time.time() < wait_until
            ):
                page.wait_for_timeout(50)
            held_batch = list(held_routes.get("/api/v1/zones/delete", []))
            if len(held_batch) != 2:
                raise AssertionError(f"未按并发发出移除请求: {len(held_batch)}")
            live_panel = remove_modal.locator("[data-remove-live]")
            live_text = live_panel.inner_text()
            if (
                "正在并发移除" not in live_text
                or "并发 2" not in live_text
                or "进行中 2/2" not in live_text
                or "已移除 0" not in live_text
                or "等待 0" not in live_text
                or "%" in live_text
            ):
                raise AssertionError(f"移除并发状态展示异常: {live_text}")
            if (
                live_panel.get_attribute("data-remove-concurrency") != "2"
                or live_panel.get_attribute("data-remove-active") != "2"
                or live_panel.locator('[data-remove-slot="active"]').count() != 2
            ):
                raise AssertionError(
                    "移除并发槽位未展示 2 路同时进行: "
                    f"concurrency={live_panel.get_attribute('data-remove-concurrency')} "
                    f"active={live_panel.get_attribute('data-remove-active')}"
                )
            if not remove_modal.get_by_role("button", name="关闭", exact=True).is_disabled():
                raise AssertionError("移除进行中不应允许关闭弹窗")
            if not page.evaluate(
                "getComputedStyle(document.querySelector('.remove-zones-modal .progress-track span')).transitionProperty.includes('width')"
            ):
                raise AssertionError("移除进度条缺少宽度过渡动画")
            page.screenshot(path=os.path.join(shots, "zones_remove_running_1440.png"))
            held_payloads = {
                json.loads(route.request.post_data or "{}").get("zone"): route
                for route in held_batch
            }
            if sorted(held_payloads) != ["new.example.org", "shop.example.net"]:
                raise AssertionError(f"并发移除请求域名异常: {sorted(held_payloads)}")
            for name, held in held_payloads.items():
                payload = json.loads(held.request.post_data or "{}")
                expected_zone_id = "z2" if name == "shop.example.net" else "z3"
                if payload != {
                    "account": "t1",
                    "zone": name,
                    "zone_id": expected_zone_id,
                }:
                    raise AssertionError(f"移除请求载荷异常: {payload}")
            held_routes.pop("/api/v1/zones/delete", None)
            shop_delete = held_payloads["shop.example.net"]
            new_delete = held_payloads["new.example.org"]
            ZONES["items"] = [
                z for z in ZONES["items"] if z["name"] != "shop.example.net"
            ]
            ZONES["total"] = len(ZONES["items"])
            shop_delete.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "account": "t1",
                        "zone": "shop.example.net",
                        "zone_id": "z2",
                        "deleted": True,
                    }
                ),
            )
            page.wait_for_selector(
                '[data-remove-item="shop.example.net"][data-remove-status="removed"]',
                timeout=10_000,
            )
            if (
                not page.locator(
                    '[data-remove-item="new.example.org"][data-remove-status="running"]'
                ).count()
                or live_panel.locator('[data-remove-slot="active"]').count() != 1
                or "进行中 1/2" not in live_panel.inner_text()
                or "已移除 1" not in live_panel.inner_text()
            ):
                raise AssertionError("一项完成后并发状态未更新")
            hold_paths.discard("/api/v1/zones/delete")
            new_delete.fulfill(
                status=502,
                content_type="application/json",
                body=json.dumps({"detail": "模拟移除失败"}),
            )
            page.wait_for_selector(
                '[data-remove-item="new.example.org"][data-remove-status="error"]',
                timeout=10_000,
            )
            page.wait_for_selector(".remove-zones-result.is-warning", timeout=10_000)
            result_text = remove_modal.inner_text()
            if "已移除 1 个，1 个失败" not in result_text or "模拟移除失败" not in result_text:
                raise AssertionError(f"移除部分失败结果异常: {result_text[:300]}")
            page.wait_for_function(
                "document.querySelector('[data-zone-row=\"shop.example.net\"]') === null",
                timeout=5_000,
            )
            page.screenshot(path=os.path.join(shots, "zones_remove_result_1440.png"))
            zone_delete_fail_zones.discard("new.example.org")
            remove_modal.get_by_role(
                "button", name="重试失败项（1）", exact=True
            ).click()
            page.wait_for_selector(
                '[data-remove-item="new.example.org"][data-remove-status="removed"]',
                timeout=10_000,
            )
            page.wait_for_selector(".remove-zones-result.is-done", timeout=10_000)
            if "已移除 2 个域名" not in remove_modal.inner_text():
                raise AssertionError("重试失败项后移除汇总异常")
            if not page.evaluate(
                "document.querySelector('.remove-zones-modal .progress-track').classList.contains('done')"
            ):
                raise AssertionError("移除完成进度条未进入完成态")
            if zone_delete_requests != [
                {"account": "t1", "zone": "new.example.org", "zone_id": "z3"}
            ]:
                raise AssertionError(
                    f"重试失败项请求序列异常: {zone_delete_requests}"
                )
            remove_modal.get_by_role("button", name="完成", exact=True).click()
            page.wait_for_selector(".remove-zones-modal", state="detached", timeout=5_000)
            page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 1",
                timeout=5_000,
            )
            if page.locator(".zones-bulk-bar").count() != 0:
                raise AssertionError("移除完成后应清空已选域名")

            zones_snapshot = {
                "items": [dict(item) for item in ZONES["items"]],
                "total": ZONES["total"],
            }
            extra_zones = []
            for index in range(20):
                domain = f"stress-{index + 1:02d}.example.com"
                extra_zones.append(
                    {
                        "name": domain,
                        "status": ["moved", "pending", "active"][index % 3],
                        "id": f"zs{index + 1}",
                        "name_servers": [f"ns1.{domain}", f"ns2.{domain}"],
                    }
                )
            ZONES["items"] = [dict(item) for item in ZONES["items"]] + extra_zones
            ZONES["total"] = len(ZONES["items"])
            stress_page = browser.new_page(viewport={"width": 1440, "height": 1000})
            stress_page.on(
                "pageerror",
                lambda exc: errors.append(f"zones stress pageerror: {exc}"),
            )
            stress_page.route("**/api/v1/**", api)
            stress_page.goto(f"{base}/zones", wait_until="networkidle")
            stress_page.locator(".zones-account select").select_option("t1")
            stress_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 21",
                timeout=10_000,
            )
            stress_page.locator(
                ".zones-table thead .check-cell input"
            ).check()
            stress_page.locator(".zones-bulk-bar").get_by_role(
                "button", name="移除域名", exact=True
            ).click()
            stress_modal = stress_page.locator(".remove-zones-modal")
            stress_modal.wait_for(timeout=10_000)
            stress_page.wait_for_timeout(220)
            many_confirm = stress_page.evaluate(
                """() => {
                  const list = document.querySelector('.remove-zones-list');
                  const rows = [...list.querySelectorAll('.remove-zones-name-row')];
                  const box = list.getBoundingClientRect();
                  const heights = rows.map((row) => row.getBoundingClientRect().height);
                  const first = rows[0]?.getBoundingClientRect();
                  return {
                    count: rows.length,
                    minHeight: Math.min(...heights),
                    scrollHeight: list.scrollHeight,
                    clientHeight: list.clientHeight,
                    firstVisible: !!first && first.top >= box.top - 1 && first.bottom <= box.bottom + 1,
                  };
                }"""
            )
            if (
                many_confirm["count"] != 21
                or many_confirm["minHeight"] < 16
                or many_confirm["scrollHeight"] <= many_confirm["clientHeight"]
                or not many_confirm["firstVisible"]
            ):
                raise AssertionError(f"多域名移除确认列表渲染异常: {many_confirm}")
            stress_page.screenshot(
                path=os.path.join(shots, "zones_remove_many_1440.png")
            )
            stress_modal.get_by_role("button", name="取消", exact=True).click()
            stress_page.wait_for_selector(
                ".remove-zones-modal", state="detached", timeout=5_000
            )
            stress_page.set_viewport_size({"width": 390, "height": 900})
            stress_page.wait_for_timeout(120)
            stress_page.locator(".zones-bulk-bar").get_by_role(
                "button", name="移除域名", exact=True
            ).click()
            stress_modal.wait_for(timeout=10_000)
            stress_page.wait_for_timeout(220)
            many_confirm_mobile = stress_page.evaluate(
                """() => {
                  const list = document.querySelector('.remove-zones-list');
                  const rows = [...list.querySelectorAll('.remove-zones-name-row')];
                  const heights = rows.map((row) => row.getBoundingClientRect().height);
                  const modal = document.querySelector('.remove-zones-modal').getBoundingClientRect();
                  return {
                    count: rows.length,
                    minHeight: Math.min(...heights),
                    scrollHeight: list.scrollHeight,
                    clientHeight: list.clientHeight,
                    overflow: document.documentElement.scrollWidth - window.innerWidth,
                    modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
                  };
                }"""
            )
            if (
                many_confirm_mobile["count"] != 21
                or many_confirm_mobile["minHeight"] < 16
                or many_confirm_mobile["scrollHeight"]
                <= many_confirm_mobile["clientHeight"]
                or many_confirm_mobile["overflow"] > 1
                or not many_confirm_mobile["modalWithin"]
            ):
                raise AssertionError(
                    f"390 多域名移除确认弹窗异常: {many_confirm_mobile}"
                )
            stress_page.screenshot(
                path=os.path.join(shots, "zones_remove_many_390.png")
            )
            stress_modal.get_by_role("button", name="取消", exact=True).click()
            stress_page.wait_for_selector(
                ".remove-zones-modal", state="detached", timeout=5_000
            )
            stress_page.set_viewport_size({"width": 1440, "height": 1000})
            stress_page.wait_for_timeout(120)
            stress_page.locator(".zones-bulk-bar").get_by_role(
                "button", name="移除域名", exact=True
            ).click()
            stress_modal.wait_for(timeout=10_000)
            stress_page.wait_for_timeout(200)
            stress_modal.get_by_role(
                "button", name="移除 21 个域名", exact=True
            ).click()
            stress_page.wait_for_selector(
                ".remove-zones-result.is-done", timeout=20_000
            )
            many_done = stress_page.evaluate(
                """() => {
                  const list = document.querySelector('.remove-zones-items');
                  const rows = [...list.querySelectorAll('.remove-zones-item')];
                  const heights = rows.map((row) => row.getBoundingClientRect().height);
                  return {
                    count: rows.length,
                    minHeight: Math.min(...heights),
                    scrollHeight: list.scrollHeight,
                    clientHeight: list.clientHeight,
                    removed: rows.filter((row) => row.dataset.removeStatus === 'removed').length,
                  };
                }"""
            )
            if (
                many_done["count"] != 21
                or many_done["removed"] != 21
                or many_done["minHeight"] < 16
                or many_done["scrollHeight"] <= many_done["clientHeight"]
            ):
                raise AssertionError(f"多域名移除逐项明细渲染异常: {many_done}")
            stress_modal.get_by_role("button", name="完成", exact=True).click()
            stress_page.wait_for_selector(
                ".remove-zones-modal", state="detached", timeout=5_000
            )
            stress_page.close()
            ZONES["items"] = zones_snapshot["items"]
            ZONES["total"] = zones_snapshot["total"]

            # 按清单移除域名：解析预览、扫描匹配、确认勾选、删除重试、取消、恢复与失效。
            list_page = browser.new_page(viewport={"width": 1440, "height": 1000})
            list_page.on(
                "pageerror",
                lambda exc: errors.append(f"list removal pageerror: {exc}"),
            )
            list_page.route("**/api/v1/**", api)
            list_page.goto(f"{base}/zones", wait_until="networkidle")
            list_page.wait_for_selector("[data-zones-page]", timeout=10_000)
            list_page.locator("[data-list-removal-trigger]").click()
            list_modal = list_page.locator(".list-removal-modal")
            list_modal.wait_for(timeout=10_000)
            list_page.wait_for_selector(".list-removal-setup", timeout=10_000)
            list_setup_text = list_modal.inner_text()
            if (
                "按清单移除域名" not in list_setup_text
                or "清单中的域名是本次删除目标" not in list_setup_text
                or "扫描范围" not in list_setup_text
                or "选择 .txt / .csv 文件" not in list_setup_text
            ):
                raise AssertionError(f"按清单移除设置页异常: {list_setup_text[:500]}")
            if not list_modal.locator(
                'input[name="list-removal-scope"][value="account"]'
            ).is_disabled():
                raise AssertionError("未选择账号时按清单移除当前账号范围应禁用")
            if not list_modal.locator(
                'input[name="list-removal-scope"][value="all"]'
            ).is_checked():
                raise AssertionError("未选择账号时按清单移除默认范围应为全部账号")
            scan_btn = list_modal.get_by_role(
                "button", name="扫描匹配域名", exact=True
            )
            if not scan_btn.is_disabled():
                raise AssertionError("未解析清单前扫描按钮应禁用")
            list_page.screenshot(
                path=os.path.join(shots, "zones_list_setup_1440.png")
            )

            # 无效清单：解析预览报无效行并禁用扫描。
            list_modal.locator("textarea").fill("bad domain")
            list_modal.locator("[data-list-parse]").click()
            list_page.wait_for_selector("[data-list-preview]", timeout=10_000)
            invalid_preview_text = list_modal.inner_text()
            if (
                "有效 0 条" not in invalid_preview_text
                or "无效 1 条" not in invalid_preview_text
                or not scan_btn.is_disabled()
            ):
                raise AssertionError(f"无效清单解析预览异常: {invalid_preview_text[:500]}")
            list_modal.locator("details.moved-removal-errors summary").click()
            if "第 1 行" not in list_modal.inner_text():
                raise AssertionError("无效清单行号明细未展示")

            # 文件导入有效清单：自动解析并展示有效/重复/无效统计与样例。
            csv_bytes = (
                "account,zone\n"
                ",list-a.example.com\n"
                ",flip.example.com\n"
                ",rate.example.com\n"
                ",unselected.example.org\n"
                ",missing.example.com\n"
                "t3,only-t3.example.net\n"
                ",list-a.example.com\n"
                "bad,domain with space\n"
            ).encode("utf-8")
            list_modal.locator('input[type="file"]').set_input_files(
                {"name": "remove-list.csv", "mimeType": "text/csv", "buffer": csv_bytes}
            )
            list_page.wait_for_function(
                "document.querySelector('.list-removal-modal')?.innerText.includes('有效 6 条')",
                timeout=10_000,
            )
            list_preview_text = list_modal.inner_text()
            if (
                "其中 1 条限定账号" not in list_preview_text
                or "忽略重复 1 条，无效 1 条" not in list_preview_text
                or "remove-list.csv" not in list_preview_text
            ):
                raise AssertionError(f"清单文件解析结果异常: {list_preview_text[:500]}")
            if not list_modal.locator("textarea").input_value().count("list-a.example.com"):
                raise AssertionError("文件内容未填入清单文本框")
            list_modal.locator("details.moved-removal-errors summary").click()
            if "第 9 行" not in list_modal.inner_text() or "域名格式无效" not in list_modal.inner_text():
                raise AssertionError("无效清单明细异常")
            list_modal.locator("details").filter(has_text="查看有效条目").locator("summary").click()
            if "t3/only-t3.example.net" not in list_modal.inner_text():
                raise AssertionError("有效条目样例未展示 t3 限定账号")
            if list_state["previews"][-1].find("list-a.example.com") < 0:
                raise AssertionError("预览请求未携带清单原文")
            if scan_btn.is_disabled():
                raise AssertionError("有效清单解析后扫描按钮应可点击")
            list_page.screenshot(
                path=os.path.join(shots, "zones_list_preview_1440.png")
            )

            # 扫描阶段：并发槽位、账号明细、实时匹配与日志。
            scan_btn.click()
            list_page.wait_for_selector("[data-list-scan]", timeout=10_000)
            list_page.wait_for_selector('[data-moved-found-item="za1"]', timeout=10_000)
            list_scan_text = list_modal.inner_text()
            if (
                "正在按清单匹配全部账号的域名" not in list_scan_text
                or "已扫描 1/3" not in list_scan_text
                or "清单有效 6 条" not in list_scan_text
                or "已匹配 1" not in list_scan_text
                or "并发 4" not in list_scan_text
                or "正在扫描 2/4" not in list_scan_text
                or "账号扫描明细" not in list_scan_text
                or "扫描进度日志" not in list_scan_text
            ):
                raise AssertionError(f"按清单扫描态展示异常: {list_scan_text[:500]}")
            if list_state["tasks"]["zl-0001"]["scope"] != "all":
                raise AssertionError("按清单全部账号扫描未以 scope=all 创建任务")
            list_scan_metrics = list_page.evaluate(
                """() => {
                  const table = document.querySelector('.moved-removal-account-table');
                  const rows = [...(table?.querySelectorAll('tbody tr') ?? [])];
                  const accounts = Object.fromEntries(
                    rows.map((row) => [
                      row.dataset.movedAccountScan,
                      {
                        state: row.dataset.movedAccountState,
                        matched: row.dataset.movedAccountMoved,
                        text: row.innerText,
                      },
                    ])
                  );
                  const log = document.querySelector('[data-moved-log="scan"]');
                  const heights = rows.map((row) => row.getBoundingClientRect().height);
                  return {
                    header: [...(table?.querySelectorAll('thead th') ?? [])].map((th) => th.textContent?.trim()),
                    serials: rows.map((row) => row.querySelector('.moved-removal-seq')?.textContent?.trim()),
                    accounts,
                    slots: [...document.querySelectorAll('[data-list-scan-slot]')].map((el) => el.dataset.listScanSlot),
                    logCount: Number(log?.dataset.movedLogCount ?? 0),
                    logText: log?.innerText ?? '',
                    minHeight: Math.min(...heights),
                    maxHeight: Math.max(...heights),
                  };
                }"""
            )
            if (
                list_scan_metrics["header"]
                != ["序号", "账号", "状态", "Zone 总数", "匹配数", "说明"]
                or list_scan_metrics["serials"] != ["1", "2", "3"]
                or list_scan_metrics["slots"] != ["active", "active", "idle", "idle"]
                or list_scan_metrics["accounts"]["t1"]["state"] != "done"
                or list_scan_metrics["accounts"]["t1"]["matched"] != "1"
                or "已完成" not in list_scan_metrics["accounts"]["t1"]["text"]
                or list_scan_metrics["accounts"]["t2"]["state"] != "scanning"
                or list_scan_metrics["accounts"]["t2"]["matched"] != "0"
                or "正在读取账号 zone 列表" not in list_scan_metrics["accounts"]["t2"]["text"]
                or list_scan_metrics["logCount"] <= 0
                or "匹配到清单域名：list-a.example.com" not in list_scan_metrics["logText"]
                or list_scan_metrics["minHeight"] < 16
                or list_scan_metrics["maxHeight"] > 46
            ):
                raise AssertionError(f"按清单扫描明细异常: {list_scan_metrics}")
            if not list_modal.get_by_role("button", name="关闭").is_disabled():
                raise AssertionError("按清单扫描进行中不应允许关闭弹窗")
            list_page.screenshot(
                path=os.path.join(shots, "zones_list_scanning_1440.png")
            )

            # 刷新恢复活动任务。
            list_page.reload(wait_until="networkidle")
            list_page.wait_for_selector(".list-removal-modal", timeout=10_000)
            list_modal = list_page.locator(".list-removal-modal")
            list_page.wait_for_selector("[data-list-scan]", timeout=10_000)
            if (
                list_page.evaluate(
                    "sessionStorage.getItem('cf-list-removal-task') === 'zl-0001'"
                )
                is not True
            ):
                raise AssertionError("刷新后未保留按清单移除任务标识")

            # 390 窄屏：弹窗不撑宽页面，表格与日志在容器内滚动。
            list_page.set_viewport_size({"width": 390, "height": 900})
            list_page.wait_for_timeout(160)
            list_scan_mobile = list_page.evaluate(
                """() => {
                  const modal = document.querySelector('.list-removal-modal').getBoundingClientRect();
                  const wrap = document.querySelector('.moved-removal-table-wrap-account');
                  const wrapRect = wrap.getBoundingClientRect();
                  const log = document.querySelector('[data-moved-log="scan"]');
                  return {
                    overflow: document.documentElement.scrollWidth - window.innerWidth,
                    modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
                    wrapWithin: wrapRect.left >= modal.left - 1 && wrapRect.right <= modal.right + 1,
                    accountTableScrollable: wrap.scrollWidth > wrap.clientWidth,
                    logWithin: log ? log.getBoundingClientRect().right <= modal.right + 1 : false,
                  };
                }"""
            )
            if (
                list_scan_mobile["overflow"] > 1
                or not list_scan_mobile["modalWithin"]
                or not list_scan_mobile["wrapWithin"]
                or not list_scan_mobile["accountTableScrollable"]
                or not list_scan_mobile["logWithin"]
            ):
                raise AssertionError(f"390 按清单扫描态异常: {list_scan_mobile}")
            list_page.screenshot(
                path=os.path.join(shots, "zones_list_scanning_390.png")
            )
            list_page.set_viewport_size({"width": 1440, "height": 1000})
            list_page.wait_for_timeout(120)

            # 扫描完成：预览、未匹配原因、默认全选与按账号勾选。
            list_state["tasks"]["zl-0001"]["_release_scan"] = True
            list_page.wait_for_selector('[data-list-account="t1"]', timeout=10_000)
            list_preview_ready = list_modal.inner_text()
            if (
                "匹配到 4 个清单域名，分布在 2 个账号；另有 2 条清单未匹配"
                not in list_preview_ready
                or "list-a.example.com" not in list_preview_ready
                or "t3" not in list_preview_ready
                or "未匹配清单条目 2 条" not in list_preview_ready
            ):
                raise AssertionError(f"按清单预览内容异常: {list_preview_ready[:600]}")
            focused = list_page.evaluate(
                "document.activeElement?.textContent?.trim() ?? ''"
            )
            if focused != "取消":
                raise AssertionError(f"按清单预览默认焦点应在取消按钮，实际: {focused}")
            list_modal.locator(".moved-removal-account-warning summary").click()
            if "token invalid" not in list_modal.inner_text():
                raise AssertionError("按清单预览未展示失败账号原因")
            list_modal.locator("details.list-removal-unmatched summary").click()
            unmatched_text = list_modal.inner_text()
            if (
                "未找到同名域名" not in unmatched_text
                or "账号读取失败，无法确认" not in unmatched_text
                or list_modal.locator("[data-list-unmatched]").count() != 2
            ):
                raise AssertionError(f"未匹配清单原因展示异常: {unmatched_text[-500:]}")
            confirm_all = list_modal.get_by_role(
                "button", name="移除所选 4 个域名", exact=True
            )
            if confirm_all.is_disabled():
                raise AssertionError("按清单预览默认应可确认全部匹配目标")
            preview_table = list_page.evaluate(
                """() => {
                  const table = document.querySelector('.moved-removal-table-wrap-preview .moved-removal-table');
                  const rows = [...(table?.querySelectorAll('tbody tr') ?? [])];
                  return {
                    header: [...(table?.querySelectorAll('thead th') ?? [])].map((th) => th.textContent?.trim()),
                    serials: rows.map((row) => row.querySelector('.moved-removal-seq')?.textContent?.trim()),
                    firstHeight: rows[0]?.getBoundingClientRect().height ?? 0,
                  };
                }"""
            )
            if (
                preview_table["header"]
                != ["序号", "选择", "域名", "账号", "Zone ID", "状态"]
                or preview_table["serials"] != ["1", "2", "3", "4"]
                or not preview_table["firstHeight"] <= 40
            ):
                raise AssertionError(f"按清单预览表格异常: {preview_table}")
            list_modal.locator('[data-moved-item="za2"] input').uncheck()
            list_page.wait_for_function(
                "document.querySelector('.list-removal-modal')?.innerText.includes('移除所选 3 个域名')",
                timeout=5_000,
            )
            t1_group = list_modal.locator('[data-list-account="t1"] input')
            if not t1_group.evaluate("el => el.indeterminate"):
                raise AssertionError("按清单账号分组勾选未显示半选状态")
            t1_group.check()
            list_page.wait_for_function(
                "document.querySelector('.list-removal-modal')?.innerText.includes('移除所选 4 个域名')",
                timeout=5_000,
            )
            list_modal.get_by_role("button", name="清除选择", exact=True).click()
            if not list_modal.get_by_role(
                "button", name="移除所选 0 个域名", exact=True
            ).is_disabled():
                raise AssertionError("按清单清空选择后移除按钮仍可点击")
            list_modal.get_by_role("button", name="全选", exact=True).click()
            list_page.wait_for_function(
                "document.querySelector('.list-removal-modal')?.innerText.includes('已选 4 / 4 个域名')",
                timeout=5_000,
            )
            list_page.set_viewport_size({"width": 390, "height": 900})
            list_page.wait_for_timeout(160)
            list_preview_mobile = list_page.evaluate(
                """() => {
                  const modal = document.querySelector('.list-removal-modal').getBoundingClientRect();
                  const wrap = document.querySelector('.moved-removal-table-wrap-preview');
                  const wrapRect = wrap.getBoundingClientRect();
                  return {
                    overflow: document.documentElement.scrollWidth - window.innerWidth,
                    modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
                    wrapWithin: wrapRect.left >= modal.left - 1 && wrapRect.right <= modal.right + 1,
                    tableScrollable: wrap.scrollWidth > wrap.clientWidth,
                    modalLeft: modal.left,
                    modalRight: modal.right,
                    wrapLeft: wrapRect.left,
                    wrapRight: wrapRect.right,
                  };
                }"""
            )
            if (
                list_preview_mobile["overflow"] > 1
                or not list_preview_mobile["modalWithin"]
                or not list_preview_mobile["wrapWithin"]
                or not list_preview_mobile["tableScrollable"]
            ):
                raise AssertionError(f"390 按清单预览弹窗异常: {list_preview_mobile}")
            list_page.screenshot(
                path=os.path.join(shots, "zones_list_preview_390.png")
            )
            list_page.set_viewport_size({"width": 1440, "height": 1000})
            list_page.wait_for_timeout(120)
            list_page.screenshot(
                path=os.path.join(shots, "zones_list_preview_ready_1440.png")
            )
            list_modal.locator('[data-moved-item="zu1"] input').uncheck()
            list_page.wait_for_function(
                "document.querySelector('.list-removal-modal')?.innerText.includes('移除所选 3 个域名')",
                timeout=5_000,
            )

            # 确认删除、部分失败与失败重试。
            list_modal.get_by_role(
                "button", name="移除所选 3 个域名", exact=True
            ).click()
            list_page.wait_for_selector("[data-list-live]", timeout=10_000)
            list_live = list_modal.locator("[data-list-live]")
            list_live_text = list_live.inner_text()
            if (
                "正在移除清单域名" not in list_live_text
                or "并发 4" not in list_live_text
                or "进行中 1/4" not in list_live_text
                or "已移除 0" not in list_live_text
                or "%" in list_live_text
            ):
                raise AssertionError(f"按清单删除进行中展示异常: {list_live_text}")
            delete_log = list_modal.locator('[data-moved-log="delete"]')
            if delete_log.count() != 1:
                raise AssertionError("按清单删除进行中缺少进度日志面板")
            if (
                "已确认移除 3 个域名" not in delete_log.inner_text()
                or int(delete_log.get_attribute("data-moved-log-count") or "0") <= 0
            ):
                raise AssertionError("按清单删除进度日志异常")
            if list_state["confirm_payloads"][-1] != [
                {"account": "t1", "zone_id": "za1"},
                {"account": "t1", "zone_id": "za2"},
                {"account": "t1", "zone_id": "zr1"},
            ]:
                raise AssertionError(
                    f"按清单确认目标载荷异常: {list_state['confirm_payloads'][-1]}"
                )
            if (
                list_modal.locator('[data-moved-row="za1"]').get_attribute(
                    "data-moved-status"
                )
                != "in_flight"
                or list_modal.locator('[data-moved-row="zr1"]').get_attribute(
                    "data-moved-status"
                )
                != "queued"
                or list_modal.locator('[data-moved-row="zu1"]').get_attribute(
                    "data-moved-status"
                )
                != "skipped"
            ):
                raise AssertionError("按清单删除逐项状态未体现进行中、等待与未选择跳过")
            list_page.screenshot(
                path=os.path.join(shots, "zones_list_running_1440.png")
            )
            list_state["tasks"]["zl-0001"]["_release_delete"] = True
            list_page.wait_for_selector(
                ".remove-zones-result.is-warning", timeout=10_000
            )
            list_partial_text = list_modal.inner_text()
            if (
                "已移除 1 个，跳过 2 个，失败 1 个" not in list_partial_text
                or "域名信息已变化，未执行删除" not in list_partial_text
                or "HTTP 429: rate limit exceeded" not in list_partial_text
                or "重试失败项（1）" not in list_partial_text
            ):
                raise AssertionError(f"按清单部分失败结果异常: {list_partial_text[:600]}")
            if (
                list_modal.locator('[data-moved-row="za1"]').get_attribute(
                    "data-moved-status"
                )
                != "removed"
                or list_modal.locator('[data-moved-row="za2"]').get_attribute(
                    "data-moved-status"
                )
                != "skipped"
                or list_modal.locator('[data-moved-row="zr1"]').get_attribute(
                    "data-moved-status"
                )
                != "error"
                or list_modal.locator('[data-moved-row="zu1"]').get_attribute(
                    "data-moved-status"
                )
                != "skipped"
            ):
                raise AssertionError("按清单部分失败逐项状态异常")
            list_page.screenshot(
                path=os.path.join(shots, "zones_list_result_1440.png")
            )
            list_modal.get_by_role(
                "button", name="重试失败项（1）", exact=True
            ).click()
            list_page.wait_for_selector("[data-list-live]", timeout=10_000)
            list_state["tasks"]["zl-0001"]["_release_retry"] = True
            list_page.wait_for_function(
                "document.querySelector('.list-removal-modal')?.innerText.includes('重试 1 次后成功')",
                timeout=10_000,
            )
            list_retry_text = list_modal.inner_text()
            if (
                "已移除 2 个，跳过 2 个，1 个账号扫描失败" not in list_retry_text
                or "重试失败项" in list_retry_text
            ):
                raise AssertionError(f"按清单重试结果异常: {list_retry_text[:600]}")
            list_modal.get_by_role("button", name="完成", exact=True).click()
            list_page.wait_for_selector(
                ".list-removal-modal", state="detached", timeout=5_000
            )

            # 服务重启/任务失效：保留过期提示并重新选择清单与范围。
            list_page.evaluate(
                "sessionStorage.setItem('cf-list-removal-task', 'zl-missing')"
            )
            list_page.reload(wait_until="networkidle")
            list_page.wait_for_selector(".list-removal-modal", timeout=10_000)
            list_modal = list_page.locator(".list-removal-modal")
            expired_text = list_modal.inner_text()
            if (
                "上次任务已失效" not in expired_text
                or "重新选择清单与范围" not in expired_text
            ):
                raise AssertionError(f"按清单失效任务提示异常: {expired_text[:400]}")
            list_modal.get_by_role(
                "button", name="重新选择清单与范围", exact=True
            ).click()
            list_page.wait_for_selector(".list-removal-setup", timeout=10_000)
            if list_modal.locator("textarea").input_value() != "":
                raise AssertionError("重新选择清单与范围后应清空已解析内容")
            list_modal.get_by_role("button", name="取消", exact=True).click()
            list_page.wait_for_selector(
                ".list-removal-modal", state="detached", timeout=5_000
            )
            list_page.close()

            # 当前账号范围与“更换清单/范围”取消等待确认任务。
            list_scope_page = browser.new_page(
                viewport={"width": 1440, "height": 1000}
            )
            list_scope_page.on(
                "pageerror",
                lambda exc: errors.append(f"list scope pageerror: {exc}"),
            )
            list_scope_page.route("**/api/v1/**", api)
            list_scope_page.goto(f"{base}/zones", wait_until="networkidle")
            list_scope_page.wait_for_selector("[data-zones-page]", timeout=10_000)
            pick_account(list_scope_page, "t1")
            list_scope_page.locator(".zones-account select").select_option("t1")
            list_scope_page.wait_for_function(
                "document.querySelector('.zones-account select')?.value === 't1'",
                timeout=5_000,
            )
            list_scope_page.locator("[data-list-removal-trigger]").click()
            list_scope_page.wait_for_selector(".list-removal-modal", timeout=10_000)
            list_scope_page.wait_for_selector(".list-removal-setup", timeout=10_000)
            scope_modal = list_scope_page.locator(".list-removal-modal")
            if not scope_modal.locator(
                'input[name="list-removal-scope"][value="account"]'
            ).is_checked():
                raise AssertionError("已选账号时按清单移除默认范围应为当前账号")
            if "当前账号：t1" not in scope_modal.inner_text():
                raise AssertionError("按清单当前账号范围未展示账号名")
            scope_modal.locator("textarea").fill(
                "account,zone\n,list-a.example.com\n,flip.example.com\nt2,two.example.net"
            )
            scope_modal.locator("[data-list-parse]").click()
            list_scope_page.wait_for_selector("[data-list-preview]", timeout=10_000)
            scope_modal.get_by_role(
                "button", name="扫描匹配域名", exact=True
            ).click()
            list_scope_page.wait_for_selector("[data-list-scan]", timeout=10_000)
            list_scope_page.wait_for_selector(
                '[data-moved-found-item="za1"]', timeout=10_000
            )
            if "正在按清单匹配当前账号 t1 的域名" not in scope_modal.inner_text():
                raise AssertionError("按清单当前账号扫描进度未展示账号名")
            list_state["tasks"]["zl-0002"]["_release_scan"] = True
            list_scope_page.wait_for_selector('[data-list-account="t1"]', timeout=10_000)
            scope_preview_text = scope_modal.inner_text()
            if (
                "当前账号 t1 · " not in scope_preview_text
                or "匹配到 2 个清单域名" not in scope_preview_text
                or scope_modal.locator('[data-list-account="t2"]').count() != 0
                or "账号扫描失败" in scope_preview_text
            ):
                raise AssertionError(f"按清单当前账号预览异常: {scope_preview_text[:500]}")
            scope_modal.locator("details.list-removal-unmatched summary").click()
            if "不在所选范围" not in scope_modal.inner_text():
                raise AssertionError("按清单当前账号范围未展示范围外未匹配原因")
            list_scope_page.screenshot(
                path=os.path.join(shots, "zones_list_account_scope_1440.png")
            )
            scope_modal.locator("[data-list-change-scope]").click()
            list_scope_page.wait_for_selector(".list-removal-setup", timeout=10_000)
            if not scope_modal.locator(
                'input[name="list-removal-scope"][value="account"]'
            ).is_checked():
                raise AssertionError("更换清单/范围后未保留当前账号选择")
            if scope_modal.locator("textarea").input_value() != "":
                raise AssertionError("更换清单/范围后应清空已解析清单")
            deadline = time.time() + 5
            while "zl-0002" not in list_state["cancels"] and time.time() < deadline:
                time.sleep(0.05)
            if "zl-0002" not in list_state["cancels"]:
                raise AssertionError("更换清单/范围未取消等待确认的按清单任务")
            scope_modal.get_by_role("button", name="取消", exact=True).click()
            list_scope_page.wait_for_selector(
                ".list-removal-modal", state="detached", timeout=5_000
            )
            list_scope_page.close()

            moved_page = browser.new_page(viewport={"width": 1440, "height": 1000})
            moved_page.on(
                "pageerror",
                lambda exc: errors.append(f"moved removal pageerror: {exc}"),
            )
            moved_page.route("**/api/v1/**", api)
            moved_page.goto(f"{base}/zones", wait_until="networkidle")
            moved_page.wait_for_selector("[data-zones-page]", timeout=10_000)
            moved_page.locator("[data-moved-removal-trigger]").click()
            moved_modal = moved_page.locator(".moved-removal-modal")
            moved_modal.wait_for(timeout=10_000)
            moved_page.wait_for_selector(".moved-removal-scope", timeout=10_000)
            setup_text = moved_modal.inner_text()
            if (
                "扫描范围" not in setup_text
                or "当前账号" not in setup_text
                or "全部账号" not in setup_text
                or "请先在域名管理页选择账号" not in setup_text
            ):
                raise AssertionError(f"待迁移范围选择页异常: {setup_text[:400]}")
            moved_page.wait_for_timeout(220)
            account_scope_radio = moved_modal.locator(
                'input[name="moved-removal-scope"][value="account"]'
            )
            all_scope_radio = moved_modal.locator(
                'input[name="moved-removal-scope"][value="all"]'
            )
            if not account_scope_radio.is_disabled():
                raise AssertionError("未选择账号时当前账号范围应禁用")
            if not all_scope_radio.is_checked():
                raise AssertionError("未选择账号时默认范围应为全部账号")
            moved_page.screenshot(
                path=os.path.join(shots, "zones_moved_setup_1440.png")
            )
            moved_modal.get_by_role(
                "button", name="扫描待迁移域名", exact=True
            ).click()
            moved_page.wait_for_selector("[data-moved-scan]", timeout=10_000)
            moved_page.wait_for_selector(
                '[data-moved-found-item="za1"]', timeout=10_000
            )
            scan_text = moved_modal.inner_text()
            if (
                "正在扫描全部账号中的待迁移域名" not in scan_text
                or "已扫描 1/3" not in scan_text
                or "已发现 1 个待迁移域名" not in scan_text
                or "moved-a.example.com" not in scan_text
                or "按账号实时列出" not in scan_text
                or "并发 4" not in scan_text
                or "正在扫描 2/4" not in scan_text
                or "账号扫描明细" not in scan_text
                or "扫描进度日志" not in scan_text
            ):
                raise AssertionError(f"待迁移扫描态展示异常: {scan_text[:500]}")
            scan_progress = moved_page.evaluate(
                """() => {
                  const table = document.querySelector('.moved-removal-account-table');
                  const rows = [...(table?.querySelectorAll('tbody tr') ?? [])];
                  const accounts = Object.fromEntries(
                    rows.map((row) => [
                      row.dataset.movedAccountScan,
                      {
                        state: row.dataset.movedAccountState,
                        moved: row.dataset.movedAccountMoved,
                        text: row.innerText,
                      },
                    ])
                  );
                  const log = document.querySelector('[data-moved-log="scan"]');
                  const logRows = [...(log?.querySelectorAll('.scan-event') ?? [])];
                  const heights = rows.map((row) => row.getBoundingClientRect().height);
                  const cellOverflow = rows
                    .flatMap((row) => [...row.querySelectorAll('td')])
                    .filter((td) => {
                      const box = td.getBoundingClientRect();
                      return [...td.querySelectorAll('*')].some((el) => {
                        const rect = el.getBoundingClientRect();
                        return (
                          rect.left < box.left - 1 ||
                          rect.right > box.right + 1 ||
                          rect.top < box.top - 1 ||
                          rect.bottom > box.bottom + 1
                        );
                      });
                    }).length;
                  const titled = rows.every(
                    (row) =>
                      row.querySelector('.moved-removal-account')?.getAttribute('title') &&
                      row.querySelector('.moved-removal-message')?.getAttribute('title')
                  );
                  return {
                    header: [...(table?.querySelectorAll('thead th') ?? [])].map((th) => th.textContent?.trim()),
                    serials: rows.map((row) => row.querySelector('.moved-removal-seq')?.textContent?.trim()),
                    accounts,
                    slots: [...document.querySelectorAll('[data-moved-scan-slot]')].map((el) => el.dataset.movedScanSlot),
                    logCount: Number(log?.dataset.movedLogCount ?? 0),
                    logRows: logRows.length,
                    logText: log?.innerText ?? '',
                    logScrollable: log ? log.scrollHeight > log.clientHeight : false,
                    minHeight: Math.min(...heights),
                    maxHeight: Math.max(...heights),
                    cellOverflow,
                    titled,
                  };
                }"""
            )
            if (
                scan_progress["header"]
                != ["序号", "账号", "状态", "Zone 总数", "待迁移", "说明"]
                or scan_progress["serials"] != ["1", "2", "3"]
                or scan_progress["slots"] != ["active", "active", "idle", "idle"]
                or scan_progress["accounts"]["t1"]["state"] != "done"
                or scan_progress["accounts"]["t1"]["moved"] != "1"
                or "已完成" not in scan_progress["accounts"]["t1"]["text"]
                or scan_progress["accounts"]["t2"]["state"] != "scanning"
                or scan_progress["accounts"]["t2"]["moved"] != "0"
                or "正在读取账号 zone 列表" not in scan_progress["accounts"]["t2"]["text"]
                or scan_progress["accounts"]["t3"]["state"] != "scanning"
                or scan_progress["logCount"] <= 0
                or scan_progress["logRows"] != scan_progress["logCount"]
                or "发现待迁移域名：moved-a.example.com" not in scan_progress["logText"]
                or "开始扫描账号 t2" not in scan_progress["logText"]
                or scan_progress["minHeight"] < 16
                or scan_progress["maxHeight"] > 46
                or scan_progress["cellOverflow"] != 0
                or not scan_progress["titled"]
            ):
                raise AssertionError(f"扫描并行与账号进度展示异常: {scan_progress}")
            if moved_state["tasks"]["zr-0001"]["scope"] != "all":
                raise AssertionError("全部账号扫描未以 scope=all 创建任务")
            scan_table = moved_page.evaluate(
                """() => {
                  const wrap = document.querySelector('.moved-removal-live-found .moved-removal-table-wrap');
                  const table = wrap?.querySelector('table');
                  const rows = [...(table?.querySelectorAll('tbody tr') ?? [])];
                  return {
                    header: [...(table?.querySelectorAll('thead th') ?? [])].map((th) => th.textContent?.trim()),
                    rows: rows.length,
                    firstSeq: rows[0]?.querySelector('.moved-removal-seq')?.textContent?.trim(),
                    firstHeight: rows[0]?.getBoundingClientRect().height ?? 0,
                    firstAccount: rows[0]?.querySelector('.moved-removal-account')?.textContent?.trim(),
                  };
                }"""
            )
            if (
                scan_table["header"] != ["序号", "域名", "账号", "Zone ID", "状态"]
                or scan_table["rows"] != 1
                or scan_table["firstSeq"] != "1"
                or not scan_table["firstHeight"] <= 40
                or scan_table["firstAccount"] != "t1"
            ):
                raise AssertionError(f"扫描中实时列表表格异常: {scan_table}")
            if not moved_modal.get_by_role("button", name="关闭").is_disabled():
                raise AssertionError("扫描进行中不应允许关闭待迁移弹窗")
            moved_page.screenshot(
                path=os.path.join(shots, "zones_moved_scanning_1440.png")
            )
            moved_page.set_viewport_size({"width": 390, "height": 900})
            moved_page.wait_for_timeout(160)
            scan_mobile = moved_page.evaluate(
                """() => {
                  const modal = document.querySelector('.moved-removal-modal').getBoundingClientRect();
                  const wrap = document.querySelector('.moved-removal-table-wrap-account');
                  const wrapRect = wrap.getBoundingClientRect();
                  const log = document.querySelector('[data-moved-log="scan"]');
                  return {
                    overflow: document.documentElement.scrollWidth - window.innerWidth,
                    modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
                    wrapWithin: wrapRect.left >= modal.left - 1 && wrapRect.right <= modal.right + 1,
                    accountTableScrollable: wrap.scrollWidth > wrap.clientWidth,
                    logWithin: log ? log.getBoundingClientRect().right <= modal.right + 1 : false,
                  };
                }"""
            )
            if (
                scan_mobile["overflow"] > 1
                or not scan_mobile["modalWithin"]
                or not scan_mobile["wrapWithin"]
                or not scan_mobile["accountTableScrollable"]
                or not scan_mobile["logWithin"]
            ):
                raise AssertionError(f"390 待迁移扫描态异常: {scan_mobile}")
            moved_page.screenshot(
                path=os.path.join(shots, "zones_moved_scanning_390.png")
            )
            moved_page.set_viewport_size({"width": 1440, "height": 1000})
            moved_page.wait_for_timeout(120)
            moved_state["tasks"]["zr-0001"]["_release_scan"] = True
            moved_page.wait_for_selector(
                '[data-moved-account="t1"]', timeout=10_000
            )
            preview_text = moved_modal.inner_text()
            if (
                "发现 3 个待迁移域名，分布在 2 个账号" not in preview_text
                or "moved-a.example.com" not in preview_text
                or "moved-b.example.net" not in preview_text
                or "待迁移" not in preview_text
                or "t3" not in preview_text
            ):
                raise AssertionError(f"待迁移预览内容异常: {preview_text[:500]}")
            focused = moved_page.evaluate(
                "document.activeElement?.textContent?.trim() ?? ''"
            )
            if focused != "取消":
                raise AssertionError(f"待迁移预览默认焦点应在取消按钮，实际: {focused}")
            moved_modal.get_by_text("查看失败账号", exact=True).click()
            if "token invalid" not in moved_modal.inner_text():
                raise AssertionError("待迁移失败账号明细未展示错误原因")
            if moved_modal.locator('[data-moved-account="t2"]').count() != 1:
                raise AssertionError("待迁移预览未按账号分组")
            if (
                moved_page.evaluate(
                    "getComputedStyle(document.querySelector('.moved-removal-modal')).animationName"
                )
                == "none"
            ):
                raise AssertionError("待迁移弹窗缺少入场动画")
            confirm_btn = moved_modal.get_by_role(
                "button", name="移除所选 3 个域名", exact=True
            )
            if confirm_btn.is_disabled():
                raise AssertionError("待迁移预览默认应可确认全部目标")
            preview_table = moved_page.evaluate(
                """() => {
                  const table = document.querySelector('.moved-removal-table-wrap-preview .moved-removal-table');
                  const rows = [...(table?.querySelectorAll('tbody tr') ?? [])];
                  return {
                    header: [...(table?.querySelectorAll('thead th') ?? [])].map((th) => th.textContent?.trim()),
                    serials: rows.map((row) => row.querySelector('.moved-removal-seq')?.textContent?.trim()),
                    firstHeight: rows[0]?.getBoundingClientRect().height ?? 0,
                  };
                }"""
            )
            if (
                preview_table["header"]
                != ["序号", "选择", "域名", "账号", "Zone ID", "状态"]
                or preview_table["serials"] != ["1", "2", "3"]
                or not preview_table["firstHeight"] <= 40
            ):
                raise AssertionError(f"待迁移预览表格异常: {preview_table}")
            moved_modal.locator('[data-moved-item="za2"] input').uncheck()
            moved_page.wait_for_function(
                "document.querySelector('.moved-removal-modal')?.innerText.includes('移除所选 2 个域名')",
                timeout=5_000,
            )
            t1_group_checkbox = moved_modal.locator(
                '[data-moved-account="t1"] input'
            )
            if not t1_group_checkbox.evaluate("el => el.indeterminate"):
                raise AssertionError("账号分组勾选未显示半选状态")
            t1_group_checkbox.check()
            moved_page.wait_for_function(
                "document.querySelector('.moved-removal-modal')?.innerText.includes('移除所选 3 个域名')",
                timeout=5_000,
            )
            moved_modal.get_by_role("button", name="清除选择", exact=True).click()
            if not moved_modal.get_by_role(
                "button", name="移除所选 0 个域名", exact=True
            ).is_disabled():
                raise AssertionError("清空选择后移除按钮仍可点击")
            moved_modal.get_by_role("button", name="全选", exact=True).click()
            moved_page.wait_for_function(
                "document.querySelector('.moved-removal-modal')?.innerText.includes('已选 3 / 3 个域名')",
                timeout=5_000,
            )
            moved_page.screenshot(
                path=os.path.join(shots, "zones_moved_preview_1440.png")
            )
            moved_page.set_viewport_size({"width": 390, "height": 900})
            moved_page.wait_for_timeout(160)
            moved_preview_mobile = moved_page.evaluate(
                """() => {
                  const modal = document.querySelector('.moved-removal-modal').getBoundingClientRect();
                  const wrap = document.querySelector('.moved-removal-table-wrap-preview');
                  const wrapRect = wrap.getBoundingClientRect();
                  return {
                    overflow: document.documentElement.scrollWidth - window.innerWidth,
                    modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
                    wrapWithin: wrapRect.left >= modal.left - 1 && wrapRect.right <= modal.right + 1,
                    tableScrollable: wrap.scrollWidth > wrap.clientWidth,
                  };
                }"""
            )
            if (
                moved_preview_mobile["overflow"] > 1
                or not moved_preview_mobile["modalWithin"]
                or not moved_preview_mobile["wrapWithin"]
                or not moved_preview_mobile["tableScrollable"]
            ):
                raise AssertionError(
                    f"390 待迁移预览弹窗异常: {moved_preview_mobile}"
                )
            moved_page.screenshot(
                path=os.path.join(shots, "zones_moved_preview_390.png")
            )
            moved_page.set_viewport_size({"width": 1440, "height": 1000})
            moved_page.wait_for_timeout(120)
            moved_modal.get_by_role(
                "button", name="移除所选 3 个域名", exact=True
            ).click()
            moved_page.wait_for_selector("[data-moved-live]", timeout=10_000)
            live = moved_modal.locator("[data-moved-live]")
            live_text = live.inner_text()
            if (
                "正在移除待迁移域名" not in live_text
                or "并发 4" not in live_text
                or "进行中 1/4" not in live_text
                or "已移除 0" not in live_text
                or "%" in live_text
            ):
                raise AssertionError(f"待迁移删除进行中展示异常: {live_text}")
            delete_log = moved_modal.locator('[data-moved-log="delete"]')
            if delete_log.count() != 1:
                raise AssertionError("待迁移删除进行中缺少进度日志面板")
            delete_log_text = delete_log.inner_text()
            if (
                "删除进度日志" not in delete_log_text
                or "已确认移除 3 个域名" not in delete_log_text
                or int(delete_log.get_attribute("data-moved-log-count") or "0") <= 0
            ):
                raise AssertionError(f"待迁移删除进度日志异常: {delete_log_text[:300]}")
            running_table = moved_page.evaluate(
                """() => {
                  const table = document.querySelector('.moved-removal-table-wrap-progress .moved-removal-table');
                  const rows = [...(table?.querySelectorAll('tbody tr') ?? [])];
                  return {
                    header: [...(table?.querySelectorAll('thead th') ?? [])].map((th) => th.textContent?.trim()),
                    serials: rows.map((row) => row.querySelector('.moved-removal-seq')?.textContent?.trim()),
                    firstHeight: rows[0]?.getBoundingClientRect().height ?? 0,
                  };
                }"""
            )
            if (
                running_table["header"]
                != ["序号", "域名", "账号", "Zone ID", "状态", "说明"]
                or running_table["serials"] != ["1", "2", "3"]
                or not running_table["firstHeight"] <= 40
            ):
                raise AssertionError(f"待迁移删除进度表格异常: {running_table}")
            if (
                moved_modal.locator('[data-moved-row="za1"]').get_attribute(
                    "data-moved-status"
                )
                != "in_flight"
                or moved_modal.locator('[data-moved-row="zb1"]').get_attribute(
                    "data-moved-status"
                )
                != "queued"
            ):
                raise AssertionError("待迁移删除逐项状态未体现进行中与等待")
            if moved_state["confirm_payloads"][-1] != [
                {"account": "t1", "zone_id": "za1"},
                {"account": "t1", "zone_id": "za2"},
                {"account": "t2", "zone_id": "zb1"},
            ]:
                raise AssertionError(
                    f"确认目标载荷异常: {moved_state['confirm_payloads'][-1]}"
                )
            moved_page.screenshot(
                path=os.path.join(shots, "zones_moved_running_1440.png")
            )
            moved_state["tasks"]["zr-0001"]["_release_delete"] = True
            moved_page.wait_for_selector(
                ".remove-zones-result.is-warning", timeout=10_000
            )
            partial_text = moved_modal.inner_text()
            if (
                "已移除 1 个，跳过 1 个，失败 1 个" not in partial_text
                or "状态已变为 active，未执行删除" not in partial_text
                or "HTTP 429: rate limit exceeded" not in partial_text
                or "重试失败项（1）" not in partial_text
            ):
                raise AssertionError(f"待迁移部分失败结果异常: {partial_text[:600]}")
            if (
                moved_modal.locator('[data-moved-row="za1"]').get_attribute(
                    "data-moved-status"
                )
                != "removed"
                or moved_modal.locator('[data-moved-row="za2"]').get_attribute(
                    "data-moved-status"
                )
                != "skipped"
                or moved_modal.locator('[data-moved-row="zb1"]').get_attribute(
                    "data-moved-status"
                )
                != "error"
            ):
                raise AssertionError("待迁移部分失败逐项状态异常")
            moved_page.screenshot(
                path=os.path.join(shots, "zones_moved_partial_1440.png")
            )
            moved_modal.get_by_role(
                "button", name="重试失败项（1）", exact=True
            ).click()
            moved_page.wait_for_selector("[data-moved-live]", timeout=10_000)
            moved_state["tasks"]["zr-0001"]["_release_retry"] = True
            moved_page.wait_for_function(
                "document.querySelector('.moved-removal-modal')?.innerText.includes('重试 1 次后成功')",
                timeout=10_000,
            )
            retry_text = moved_modal.inner_text()
            if (
                "已移除 2 个，跳过 1 个" not in retry_text
                or "账号扫描失败" not in retry_text
                or "执行记录" not in retry_text
            ):
                raise AssertionError(f"待迁移重试完成结果异常: {retry_text[:600]}")
            if (
                moved_modal.locator('[data-moved-row="zb1"]').get_attribute(
                    "data-moved-status"
                )
                != "removed"
            ):
                raise AssertionError("重试失败项后未移除成功")
            moved_page.wait_for_timeout(260)
            moved_page.screenshot(
                path=os.path.join(shots, "zones_moved_done_1440.png")
            )
            moved_modal.get_by_role("button", name="完成", exact=True).click()
            moved_page.wait_for_selector(
                ".moved-removal-modal", state="detached", timeout=5_000
            )

            # 服务重启后任务失效恢复与刷新恢复任务：无效 ID -> 重新选择范围 -> 刷新恢复 -> 取消任务。
            moved_page.evaluate(
                "sessionStorage.setItem('cf-moved-removal-task', 'zr-missing')"
            )
            moved_page.reload(wait_until="networkidle")
            moved_page.wait_for_selector(".moved-removal-modal", timeout=10_000)
            moved_page.wait_for_selector("text=上次任务已失效", timeout=10_000)
            moved_modal = moved_page.locator(".moved-removal-modal")
            moved_modal.get_by_role(
                "button", name="重新选择范围", exact=True
            ).click()
            moved_page.wait_for_selector(".moved-removal-scope", timeout=10_000)
            moved_modal.get_by_role(
                "button", name="扫描待迁移域名", exact=True
            ).click()
            moved_page.wait_for_selector("[data-moved-scan]", timeout=10_000)
            moved_page.wait_for_function(
                "sessionStorage.getItem('cf-moved-removal-task') === 'zr-0002'",
                timeout=10_000,
            )
            moved_page.reload(wait_until="networkidle")
            moved_page.wait_for_selector(".moved-removal-modal", timeout=10_000)
            moved_page.wait_for_selector("[data-moved-scan]", timeout=10_000)
            if "正在扫描全部账号中的待迁移域名" not in moved_modal.inner_text():
                raise AssertionError("刷新后未恢复待迁移扫描任务")
            moved_modal.get_by_role("button", name="取消任务", exact=True).click()
            moved_page.wait_for_selector(
                ".remove-zones-result.is-warning", timeout=10_000
            )
            if "任务已取消" not in moved_modal.inner_text():
                raise AssertionError("取消待迁移任务后未显示取消结果")
            moved_modal.get_by_role("button", name="完成", exact=True).click()
            moved_page.wait_for_selector(
                ".moved-removal-modal", state="detached", timeout=5_000
            )
            if moved_page.evaluate(
                "sessionStorage.getItem('cf-moved-removal-task')"
            ):
                raise AssertionError("关闭待迁移弹窗后未清理会话任务标识")
            if "zr-0002" not in moved_state["cancels"]:
                raise AssertionError("取消任务未调用取消接口")

            # 代表性规模：30 个域名紧凑明细表在弹窗内限高滚动并显示 1–30 序号，390 表格容器内横滚且页面不横滚；关闭等待确认的弹窗会取消任务。
            moved_state["scenario"] = "stress"
            moved_page.locator("[data-moved-removal-trigger]").click()
            moved_page.wait_for_selector(".moved-removal-modal", timeout=10_000)
            moved_page.wait_for_selector(".moved-removal-scope", timeout=10_000)
            moved_modal = moved_page.locator(".moved-removal-modal")
            moved_modal.get_by_role(
                "button", name="扫描待迁移域名", exact=True
            ).click()
            moved_page.wait_for_selector("[data-moved-scan]", timeout=10_000)
            moved_page.wait_for_function(
                "sessionStorage.getItem('cf-moved-removal-task') === 'zr-0003'",
                timeout=10_000,
            )
            moved_state["tasks"]["zr-0003"]["_release_scan"] = True
            moved_page.wait_for_selector(
                '[data-moved-account="t3"]', timeout=10_000
            )
            moved_modal = moved_page.locator(".moved-removal-modal")
            many_preview = moved_page.evaluate(
                """() => {
                  const wrap = document.querySelector('.moved-removal-table-wrap-preview');
                  const table = wrap.querySelector('.moved-removal-table');
                  const rows = [...table.querySelectorAll('tbody tr')];
                  const heights = rows.map((row) => row.getBoundingClientRect().height);
                  const serials = rows.map((row) => row.querySelector('.moved-removal-seq')?.textContent?.trim());
                  const cellOverflow = rows
                    .flatMap((row) => [...row.querySelectorAll('td')])
                    .filter((td) => {
                      const box = td.getBoundingClientRect();
                      return [...td.querySelectorAll('*')].some((el) => {
                        const rect = el.getBoundingClientRect();
                        return (
                          rect.left < box.left - 1 ||
                          rect.right > box.right + 1 ||
                          rect.top < box.top - 1 ||
                          rect.bottom > box.bottom + 1
                        );
                      });
                    }).length;
                  const titled = rows.every(
                    (row) =>
                      row.querySelector('.moved-removal-domain')?.getAttribute('title') &&
                      row.querySelector('.moved-removal-zoneid code')?.getAttribute('title')
                  );
                  const modal = document.querySelector('.moved-removal-modal').getBoundingClientRect();
                  return {
                    count: rows.length,
                    header: [...table.querySelectorAll('thead th')].map((th) => th.textContent?.trim()),
                    serials,
                    cellOverflow,
                    titled,
                    minHeight: Math.min(...heights),
                    scrollHeight: wrap.scrollHeight,
                    clientHeight: wrap.clientHeight,
                    scrollWidth: wrap.scrollWidth,
                    clientWidth: wrap.clientWidth,
                    modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
                  };
                }"""
            )
            if (
                many_preview["count"] != 30
                or many_preview["header"]
                != ["序号", "选择", "域名", "账号", "Zone ID", "状态"]
                or many_preview["serials"] != [str(i) for i in range(1, 31)]
                or many_preview["cellOverflow"] != 0
                or not many_preview["titled"]
                or many_preview["minHeight"] < 16
                or many_preview["scrollHeight"] <= many_preview["clientHeight"]
                or many_preview["scrollWidth"] > many_preview["clientWidth"] + 1
                or not many_preview["modalWithin"]
            ):
                raise AssertionError(f"30 个待迁移域名预览列表异常: {many_preview}")
            if "已选 30 / 30 个域名" not in moved_modal.inner_text():
                raise AssertionError("多域名预览默认全选计数异常")
            moved_page.screenshot(
                path=os.path.join(shots, "zones_moved_many_1440.png")
            )
            moved_page.set_viewport_size({"width": 390, "height": 900})
            moved_page.wait_for_timeout(160)
            many_mobile = moved_page.evaluate(
                """() => {
                  const wrap = document.querySelector('.moved-removal-table-wrap-preview');
                  const rows = [...wrap.querySelectorAll('tbody tr')];
                  const heights = rows.map((row) => row.getBoundingClientRect().height);
                  const modal = document.querySelector('.moved-removal-modal').getBoundingClientRect();
                  const wrapRect = wrap.getBoundingClientRect();
                  return {
                    count: rows.length,
                    minHeight: Math.min(...heights),
                    scrollHeight: wrap.scrollHeight,
                    clientHeight: wrap.clientHeight,
                    overflow: document.documentElement.scrollWidth - window.innerWidth,
                    tableScrollable: wrap.scrollWidth > wrap.clientWidth,
                    wrapWithin: wrapRect.left >= modal.left - 1 && wrapRect.right <= modal.right + 1,
                    modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
                  };
                }"""
            )
            if (
                many_mobile["count"] != 30
                or many_mobile["minHeight"] < 16
                or many_mobile["scrollHeight"] <= many_mobile["clientHeight"]
                or many_mobile["overflow"] > 1
                or not many_mobile["tableScrollable"]
                or not many_mobile["wrapWithin"]
                or not many_mobile["modalWithin"]
            ):
                raise AssertionError(f"390 多域名待迁移预览异常: {many_mobile}")
            moved_page.screenshot(
                path=os.path.join(shots, "zones_moved_many_390.png")
            )
            moved_modal.get_by_role("button", name="取消", exact=True).click()
            moved_page.wait_for_selector(
                ".moved-removal-modal", state="detached", timeout=5_000
            )
            deadline = time.time() + 5
            while "zr-0003" not in moved_state["cancels"] and time.time() < deadline:
                time.sleep(0.05)
            if "zr-0003" not in moved_state["cancels"]:
                raise AssertionError("关闭等待确认的弹窗未取消待迁移任务")
            moved_page.close()

            # 当前账号范围：默认选中当前账号，仅扫描该账号，预览后可通过“更换范围”返回范围选择。
            scope_page = browser.new_page(viewport={"width": 1440, "height": 1000})
            scope_page.on(
                "pageerror",
                lambda exc: errors.append(f"moved scope pageerror: {exc}"),
            )
            scope_page.route("**/api/v1/**", api)
            scope_page.goto(f"{base}/zones", wait_until="networkidle")
            scope_page.wait_for_selector("[data-zones-page]", timeout=10_000)
            pick_account(scope_page, "t1")
            scope_page.locator(".zones-account select").select_option("t1")
            scope_page.wait_for_function(
                "document.querySelector('.zones-account select')?.value === 't1'",
                timeout=5_000,
            )
            scope_page.locator("[data-moved-removal-trigger]").click()
            scope_page.wait_for_selector(".moved-removal-modal", timeout=10_000)
            scope_page.wait_for_selector(".moved-removal-scope", timeout=10_000)
            scope_modal = scope_page.locator(".moved-removal-modal")
            if not scope_modal.locator(
                'input[name="moved-removal-scope"][value="account"]'
            ).is_checked():
                raise AssertionError("已选账号时默认范围应为当前账号")
            if "当前账号：t1" not in scope_modal.inner_text():
                raise AssertionError("当前账号范围未展示账号名")
            scope_modal.get_by_role(
                "button", name="扫描待迁移域名", exact=True
            ).click()
            scope_page.wait_for_selector("[data-moved-scan]", timeout=10_000)
            scope_page.wait_for_function(
                "sessionStorage.getItem('cf-moved-removal-task') === 'zr-0004'",
                timeout=10_000,
            )
            if (
                moved_state["tasks"]["zr-0004"]["scope"] != "account"
                or moved_state["tasks"]["zr-0004"]["account"] != "t1"
                or moved_state["tasks"]["zr-0004"]["accounts_total"] != 1
            ):
                raise AssertionError(
                    f"当前账号扫描任务参数异常: {moved_state['tasks']['zr-0004']}"
                )
            scope_page.wait_for_selector(
                '[data-moved-found-account="t1"]', timeout=10_000
            )
            if "正在扫描当前账号 t1 中的待迁移域名" not in scope_modal.inner_text():
                raise AssertionError("当前账号扫描进度未展示账号名")
            moved_state["tasks"]["zr-0004"]["_release_scan"] = True
            scope_page.wait_for_selector(
                '[data-moved-item="za1"]', timeout=10_000
            )
            scope_preview_text = scope_modal.inner_text()
            if (
                "当前账号 t1 · " not in scope_preview_text
                or "发现 2 个待迁移域名" not in scope_preview_text
                or scope_modal.locator('[data-moved-item="za2"]').count() != 1
                or scope_modal.locator('[data-moved-item="zb1"]').count() != 0
                or "账号扫描失败" in scope_preview_text
            ):
                raise AssertionError(
                    f"当前账号预览内容异常: {scope_preview_text[:500]}"
                )
            scope_page.screenshot(
                path=os.path.join(shots, "zones_moved_account_scope_1440.png")
            )
            scope_modal.locator("[data-moved-change-scope]").click()
            scope_page.wait_for_selector(".moved-removal-scope", timeout=10_000)
            if not scope_modal.locator(
                'input[name="moved-removal-scope"][value="account"]'
            ).is_checked():
                raise AssertionError("更换范围后未保留当前账号选择")
            scope_modal.get_by_role("button", name="取消", exact=True).click()
            scope_page.wait_for_selector(
                ".moved-removal-modal", state="detached", timeout=5_000
            )
            deadline = time.time() + 5
            while "zr-0004" not in moved_state["cancels"] and time.time() < deadline:
                time.sleep(0.05)
            if "zr-0004" not in moved_state["cancels"]:
                raise AssertionError("更换范围未取消等待确认的待迁移任务")
            scope_page.close()

            page.get_by_role("link", name="DNS 记录", exact=True).click()
            page.wait_for_function(
                "window.location.pathname === '/'", timeout=10_000
            )
            page.wait_for_selector(".records-table tbody tr", timeout=10_000)

            tablet = browser.new_page(viewport={"width": 768, "height": 900})
            tablet.on("pageerror", lambda exc: errors.append(f"tablet pageerror: {exc}"))
            tablet.route("**/api/v1/**", api)
            tablet.goto(base, wait_until="networkidle")
            pick_account(tablet)
            pick_zone(tablet, selector=".record-card:not(.skeleton-card)")
            tablet.wait_for_selector(".record-card", state="visible", timeout=10_000)
            tablet_overflow = tablet.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if tablet_overflow > 1:
                raise AssertionError(f"768 页面横滚 {tablet_overflow}px")
            tablet.screenshot(path=os.path.join(shots, "workspace_768.png"))
            if not tablet.locator(".sort-select").is_visible():
                raise AssertionError("768 卡片视图缺少工具栏排序入口")
            tablet.locator(".sort-select select").select_option("-name")
            tablet.wait_for_timeout(120)
            first_card = tablet.locator(".record-card .record-name").first.inner_text()
            if first_card != "www":
                raise AssertionError(f"卡片视图按名称降序后首条应为 www，实际 {first_card}")
            if not tablet.get_by_role("button", name="重置排序").is_visible():
                raise AssertionError("卡片视图排序激活后缺少重置排序入口")
            tablet.screenshot(path=os.path.join(shots, "records_sorted_768.png"))
            tablet.close()

            compact = browser.new_page(viewport={"width": 1024, "height": 900})
            compact.on("pageerror", lambda exc: errors.append(f"1024 pageerror: {exc}"))
            compact.route("**/api/v1/**", api)
            compact.goto(base, wait_until="networkidle")
            pick_account(compact)
            pick_zone(compact)
            compact.wait_for_selector(".records-table tbody tr", timeout=10_000)
            if not compact.locator(".table-wrap").is_visible():
                raise AssertionError("1024 记录表未显示")
            compact_overflow = compact.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if compact_overflow > 1:
                raise AssertionError(f"1024 页面横滚 {compact_overflow}px")
            compact.screenshot(path=os.path.join(shots, "workspace_1024.png"))
            compact.close()

            desktop = browser.new_page(viewport={"width": 1280, "height": 900})
            desktop.on("pageerror", lambda exc: errors.append(f"1280 pageerror: {exc}"))
            desktop.route("**/api/v1/**", api)
            desktop.goto(base, wait_until="networkidle")
            pick_account(desktop)
            pick_zone(desktop, selector=".records-table tbody tr:not(.skeleton-row)")
            desktop.wait_for_selector(".records-table tbody tr", timeout=10_000)
            desktop_overflow = desktop.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if desktop_overflow > 1:
                raise AssertionError(f"1280 页面横滚 {desktop_overflow}px")
            desktop.locator(".records-toolbar [data-table-display-trigger]").click()
            desktop_panel = desktop.locator(".popover-panel.display-panel")
            desktop_panel.wait_for(state="visible", timeout=5_000)
            desktop.wait_for_timeout(180)
            desktop_panel_box = desktop_panel.bounding_box()
            if (
                desktop_panel_box["x"] < 0
                or desktop_panel_box["x"] + desktop_panel_box["width"] > 1280
            ):
                raise AssertionError(f"1280 显示选项面板越出视口: {desktop_panel_box}")
            desktop.screenshot(path=os.path.join(shots, "workspace_1280.png"))
            desktop.keyboard.press("Escape")
            desktop_panel.wait_for(state="detached", timeout=5_000)
            desktop.close()

            mobile = browser.new_page(viewport={"width": 390, "height": 900})
            mobile.on("pageerror", lambda exc: errors.append(f"mobile pageerror: {exc}"))
            mobile.route("**/api/v1/**", api)
            mobile.goto(base, wait_until="networkidle")
            pick_account(mobile)
            pick_zone(mobile, selector=".record-card:not(.skeleton-card)")
            mobile.wait_for_selector(".record-card", state="visible", timeout=10_000)
            overflow = mobile.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if overflow > 1:
                raise AssertionError(f"390 页面横滚 {overflow}px")
            mobile.screenshot(path=os.path.join(shots, "workspace_390.png"))
            mobile.locator(".records-toolbar [data-table-display-trigger]").click()
            mobile_panel = mobile.locator(".popover-panel.display-panel")
            mobile_panel.wait_for(state="visible", timeout=5_000)
            mobile_panel_box = mobile_panel.bounding_box()
            if (
                mobile_panel_box["x"] < 0
                or mobile_panel_box["x"] + mobile_panel_box["width"] > 390
            ):
                raise AssertionError(f"390 显示选项面板越出视口: {mobile_panel_box}")
            mobile_panel.locator(".display-item", has_text="内容").locator(
                "input[type=checkbox]"
            ).uncheck()
            mobile.wait_for_timeout(80)
            if mobile.locator(".record-card .record-card-content").count() != 0:
                raise AssertionError("390 卡片视图未同步隐藏内容列")
            mobile_panel.locator(".display-item", has_text="内容").locator(
                "input[type=checkbox]"
            ).check()
            mobile.wait_for_timeout(80)
            mobile.screenshot(path=os.path.join(shots, "records_display_panel_390.png"))
            mobile_panel.get_by_role("button", name="完成", exact=True).click()
            mobile_panel.wait_for(state="detached", timeout=5_000)

            # 390 条件筛选面板：视口内、两行条件网格、无页面横滚。
            mobile.locator(".records-toolbar .filter-trigger").click()
            mobile_condition_panel = mobile.locator(
                ".popover-panel.filter-conditions-panel"
            )
            mobile_condition_panel.wait_for(state="visible", timeout=5_000)
            mobile.wait_for_timeout(180)
            mobile_condition_box = mobile_condition_panel.bounding_box()
            if (
                mobile_condition_box["x"] < 0
                or mobile_condition_box["x"] + mobile_condition_box["width"] > 390
            ):
                raise AssertionError(
                    f"390 条件筛选面板越出视口: {mobile_condition_box}"
                )
            field_box = mobile_condition_panel.locator(
                ".filter-condition-field"
            ).bounding_box()
            value_box = mobile_condition_panel.locator(
                ".filter-condition-value"
            ).bounding_box()
            if not value_box or not field_box or value_box["y"] <= field_box["y"]:
                raise AssertionError(
                    f"390 条件筛选控件未切换为两行布局: {field_box} / {value_box}"
                )
            condition_overflow = mobile.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if condition_overflow > 1:
                raise AssertionError(f"390 条件筛选面板横滚 {condition_overflow}px")
            mobile.screenshot(
                path=os.path.join(shots, "records_condition_panel_390.png")
            )
            mobile.keyboard.press("Escape")
            mobile_condition_panel.wait_for(state="detached", timeout=5_000)

            mobile.goto(f"{base}/zones", wait_until="networkidle")
            mobile.wait_for_selector(".zone-card", state="visible", timeout=10_000)
            mobile.locator(".zones-account select").select_option("t1")
            mobile.wait_for_selector(".zone-card", state="visible", timeout=10_000)
            zones_overflow = mobile.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if zones_overflow > 1:
                raise AssertionError(f"390 域名管理横滚 {zones_overflow}px")
            if mobile.locator(".zones-table-wrap").is_visible():
                raise AssertionError("390 域名管理不应显示桌面表格")
            if not mobile.locator(".zones-sort select").is_visible():
                raise AssertionError("390 域名卡片视图缺少排序下拉")
            mobile.locator(".zones-sort select").select_option("-name")
            mobile.wait_for_timeout(80)
            if mobile.locator(".zones-sort select").input_value() != "-name":
                raise AssertionError("390 域名排序下拉选择未生效")
            mobile.locator(".zones-sort select").select_option("")
            if mobile.locator(".zone-card .checkbox-hit input").first.is_hidden():
                raise AssertionError("390 域名卡片缺少勾选框")
            mobile.locator(".zone-card .checkbox-hit input").first.check()
            mobile.wait_for_selector(".zones-bulk-bar", timeout=5_000)
            mobile_overflow = mobile.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if mobile_overflow > 1:
                raise AssertionError(f"390 域名批量条横滚 {mobile_overflow}px")
            mobile.screenshot(path=os.path.join(shots, "zones_390.png"))
            mobile.locator(".zones-bulk-bar").get_by_role(
                "button", name="移除域名", exact=True
            ).click()
            mobile.wait_for_selector(".remove-zones-modal", timeout=5_000)
            mobile.wait_for_timeout(220)
            mobile_modal_overflow = mobile.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if mobile_modal_overflow > 1:
                raise AssertionError(
                    f"390 移除域名弹窗横滚 {mobile_modal_overflow}px"
                )
            mobile.screenshot(path=os.path.join(shots, "zones_remove_390.png"))
            mobile.locator(".remove-zones-modal").get_by_role(
                "button", name="取消", exact=True
            ).click()
            mobile.wait_for_selector(
                ".remove-zones-modal", state="detached", timeout=5_000
            )
            mobile.goto(base, wait_until="networkidle")
            pick_account(mobile)
            pick_zone(mobile, selector=".record-card:not(.skeleton-card)")
            mobile.wait_for_selector(".record-card", state="visible", timeout=10_000)

            mobile.get_by_role("button", name="打开导航", exact=True).click()
            mobile.wait_for_timeout(220)
            if mobile.locator(".app.nav-open").count() != 1:
                raise AssertionError("390 侧栏未打开")
            if not mobile.get_by_role(
                "link", name="DNS 记录", exact=True
            ).is_visible():
                raise AssertionError("390 侧栏展开后导航链接不可见")
            mobile.screenshot(path=os.path.join(shots, "nav_390.png"))
            mobile.get_by_role("button", name="关闭导航", exact=True).click()
            mobile.wait_for_timeout(220)
            if mobile.locator(".app.nav-open").count() != 0:
                raise AssertionError("390 侧栏未关闭")
            if (
                mobile.locator(".sidebar").evaluate(
                    "el => getComputedStyle(el).visibility"
                )
                != "hidden"
            ):
                raise AssertionError("390 侧栏关闭后仍可见")

            mobile.get_by_role("button", name="打开导航", exact=True).click()
            mobile.wait_for_timeout(220)
            mobile.locator('[data-proxy-trigger="sidebar"]').click()
            mobile.wait_for_selector("#proxy-settings-title", timeout=10_000)
            mobile.screenshot(path=os.path.join(shots, "proxy_dialog_390.png"))
            proxy_box = mobile.locator(".proxy-modal").bounding_box()
            if (
                not proxy_box
                or proxy_box["x"] < 0
                or proxy_box["x"] + proxy_box["width"] > 391
            ):
                raise AssertionError(f"390 代理弹窗超出视口: {proxy_box}")
            mobile_proxy_overflow = mobile.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if mobile_proxy_overflow > 1:
                raise AssertionError(
                    f"390 代理弹窗横滚 {mobile_proxy_overflow}px"
                )
            mobile.get_by_role("button", name="关闭代理设置").click()
            mobile.wait_for_selector(
                "#proxy-settings-title", state="detached", timeout=5_000
            )
            mobile.get_by_role("button", name="关闭导航", exact=True).click()
            mobile.wait_for_timeout(220)
            if mobile.locator(".app.nav-open").count() != 0:
                raise AssertionError("390 代理弹窗关闭后侧栏未关闭")

            mobile.get_by_role("button", name="批量操作", exact=True).click()
            mobile.wait_for_selector(".drawer.open", timeout=10_000)
            mobile.wait_for_timeout(240)
            if mobile.locator(".drawer").get_attribute("aria-modal") != "true":
                raise AssertionError("390 批量抽屉未按模态打开")
            drawer_box = mobile.locator(".drawer").bounding_box()
            if not drawer_box or drawer_box["width"] < 380:
                raise AssertionError(f"390 批量抽屉宽度异常: {drawer_box}")
            if drawer_box["x"] > 1:
                raise AssertionError(f"390 批量抽屉未贴边: {drawer_box}")
            mobile.screenshot(path=os.path.join(shots, "drawer_390.png"))
            mobile.get_by_role("button", name="关闭面板", exact=True).click()
            mobile.wait_for_timeout(220)
            if mobile.locator(".drawer.open").count() != 0:
                raise AssertionError("390 批量抽屉未关闭")

            mobile.goto(base + "/advanced", wait_until="networkidle")
            mobile.wait_for_function(
                "window.location.pathname === '/advanced/provision'", timeout=10_000
            )
            mobile.wait_for_function(
                "document.querySelector('.sidebar .nav-link[aria-current=\"page\"]')?.textContent?.includes('配置向导')",
                timeout=10_000,
            )
            mobile_overflow = mobile.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if mobile_overflow > 1:
                raise AssertionError(f"390 高级页横滚 {mobile_overflow}px")

            # 390 域名管理页跨账号查找弹窗与命中详情：宽度贴合视口，表格只在自身容器内横滚。
            mobile.goto(f"{base}/zones", wait_until="networkidle")
            mobile.wait_for_selector("[data-zones-page]", timeout=10_000)
            mobile.locator("[data-find-trigger]").click()
            mobile.wait_for_selector("[data-find-dialog]", timeout=10_000)
            find_modal_box = mobile.locator(".find-modal").bounding_box()
            if (
                not find_modal_box
                or find_modal_box["x"] < 0
                or find_modal_box["x"] + find_modal_box["width"] > 391
            ):
                raise AssertionError(f"390 查找弹窗超出视口: {find_modal_box}")
            if (
                mobile.evaluate(
                    "document.documentElement.scrollWidth - window.innerWidth"
                )
                > 1
            ):
                raise AssertionError("390 查找弹窗出现页面横滚")
            mobile.locator("[data-find-input]").fill("example.com")
            find_batch_state["next_scenario"] = "normal"
            mobile.locator("[data-find-start]").click()
            mobile.wait_for_selector(".find-result-row", timeout=15_000)
            if (
                mobile.locator(".find-modal .modal-body").evaluate(
                    "el => el.scrollWidth - el.clientWidth"
                )
                > 1
            ):
                raise AssertionError("390 查找弹窗正文出现横向溢出")
            mobile_overflow = mobile.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if mobile_overflow > 1:
                raise AssertionError(f"390 查找弹窗横滚 {mobile_overflow}px")
            mobile.screenshot(path=os.path.join(shots, "find_batch_390.png"))
            mobile.locator(".find-result-row td").nth(1).click()
            mobile.wait_for_selector("#find-detail-title", timeout=10_000)
            mobile.wait_for_selector(".domain-records-table tbody tr", timeout=10_000)
            detail_box = mobile.locator(".domain-detail-modal").bounding_box()
            if not detail_box or detail_box["x"] < 0 or detail_box["width"] > 390:
                raise AssertionError(f"390 详情弹窗宽度异常: {detail_box}")
            if (
                mobile.evaluate(
                    "document.documentElement.scrollWidth - window.innerWidth"
                )
                > 1
            ):
                raise AssertionError("390 详情弹窗出现页面横滚")
            if (
                mobile.locator(".domain-detail-modal .modal-body").evaluate(
                    "el => el.scrollWidth - el.clientWidth"
                )
                > 1
            ):
                raise AssertionError("390 详情弹窗正文出现横向溢出")
            mobile.screenshot(path=os.path.join(shots, "find_detail_390.png"))
            mobile.keyboard.press("Escape")
            mobile.wait_for_selector(
                "#find-detail-title", state="detached", timeout=5_000
            )
            mobile.locator("[data-find-dialog] .icon-button").click()
            mobile.wait_for_selector(
                "[data-find-dialog]", state="detached", timeout=5_000
            )

            mobile.get_by_role("button", name="打开导航", exact=True).click()
            mobile.wait_for_timeout(220)
            mobile.get_by_role("link", name="运行参数", exact=True).click()
            mobile.wait_for_function(
                "window.location.pathname === '/advanced/runtime'", timeout=10_000
            )
            mobile.wait_for_selector("text=速度档位", timeout=10_000)
            mobile.wait_for_function(
                "document.querySelector('.sidebar .nav-link[aria-current=\"page\"]')?.textContent?.includes('运行参数')",
                timeout=10_000,
            )
            mobile.wait_for_timeout(220)
            if mobile.locator(".app.nav-open").count() != 0:
                raise AssertionError("390 选择高级工具后侧栏未收起")
            active_nav = (
                mobile.locator('.sidebar .nav-link[aria-current="page"]').text_content()
                or ""
            )
            if "运行参数" not in active_nav:
                raise AssertionError("390 高级工具路由切换未生效")
            mobile.screenshot(
                path=os.path.join(shots, "advanced_390.png"), full_page=True
            )

            mobile.get_by_role("button", name="打开导航", exact=True).click()
            mobile.wait_for_timeout(220)
            mobile.get_by_role("link", name="邮箱转发", exact=True).click()
            mobile.wait_for_function(
                "window.location.pathname === '/advanced/email-routing'", timeout=10_000
            )
            mobile.wait_for_selector("text=邮箱转发（Email Routing）", timeout=10_000)
            mobile.wait_for_timeout(220)
            mobile_email_overflow = mobile.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if mobile_email_overflow > 1:
                raise AssertionError(
                    f"390 邮箱转发面板横滚 {mobile_email_overflow}px"
                )
            mobile_email_panel = mobile.locator("section.panel").filter(
                has_text="邮箱转发（Email Routing）"
            )
            account_box = mobile_email_panel.locator(
                ".email-routing-scope"
            ).first.bounding_box()
            domain_box = mobile_email_panel.locator(
                ".email-routing-scope"
            ).nth(1).bounding_box()
            if (
                not account_box
                or not domain_box
                or domain_box["y"] < account_box["y"] + account_box["height"]
            ):
                raise AssertionError("390 邮箱转发面板未按单列堆叠")
            mobile.screenshot(
                path=os.path.join(shots, "email_routing_390.png"), full_page=True
            )

            hash_page = browser.new_page(viewport={"width": 390, "height": 900})
            hash_page.on("pageerror", lambda exc: errors.append(f"hash pageerror: {exc}"))
            hash_page.route("**/api/v1/**", api)
            hash_page.goto(
                base + "/advanced/history#/advanced/transfer",
                wait_until="networkidle",
            )
            hash_page.wait_for_function(
                "window.location.pathname === '/advanced/transfer'", timeout=10_000
            )
            hash_page.wait_for_selector(".advanced-page h1", timeout=10_000)
            if hash_page.locator(".advanced-page h1").inner_text() != "导入 / 导出":
                raise AssertionError("hash 链接未跳转到对应分区")
            hash_page.close()

            large_items = [
                {
                    "id": f"L{i}",
                    "type": "A",
                    "name": f"host{i}.example.com",
                    "content": f"203.0.113.{i % 250}",
                    "ttl": 1,
                    "proxied": False,
                    "comment": "",
                    "priority": None,
                }
                for i in range(620)
            ]

            def large_records(route) -> None:
                request = route.request
                parsed = urlparse(request.url)
                if not (
                    request.method == "GET"
                    and parsed.path.endswith("/api/v1/records")
                ):
                    route.fallback()
                    return
                data_requests.append((request.method, parsed.path))
                query = parse_qs(parsed.query)
                page_no = int(query.get("page", ["1"])[0])
                per_page = int(query.get("per_page", ["50"])[0])
                if "all" in query:
                    items = large_items
                else:
                    start = (page_no - 1) * per_page
                    items = large_items[start : start + per_page]
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(
                        {
                            "total": len(large_items),
                            "page": page_no,
                            "per_page": per_page,
                            "items": items,
                        }
                    ),
                )

            large = browser.new_page(viewport={"width": 1440, "height": 900})
            large.on("pageerror", lambda exc: errors.append(f"large pageerror: {exc}"))
            large.route("**/api/v1/**", api)
            large.route("**/api/v1/**", large_records)
            large.goto(base, wait_until="networkidle")
            pick_account(large)
            pick_zone(large)
            large.wait_for_function(
                "document.querySelectorAll('.records-table tbody tr:not(.skeleton-row)').length === 50",
                timeout=10_000,
            )
            if "共 620 条" not in large.locator(".records-footer span").first.inner_text():
                raise AssertionError("大 zone 未进入服务端分页模式")
            before_large_sort = sum(
                1
                for method, path in data_requests
                if method == "GET" and path.endswith("/api/v1/records")
            )
            large.get_by_role("button", name="名称", exact=True).click()
            large.wait_for_timeout(300)
            after_large_sort = sum(
                1
                for method, path in data_requests
                if method == "GET" and path.endswith("/api/v1/records")
            )
            if after_large_sort <= before_large_sort:
                raise AssertionError("大 zone 排序未走服务端分页请求")
            large.screenshot(
                path=os.path.join(shots, "workspace_large_server_1440.png")
            )
            large.close()

            # 加载态：域名列表（选择器/管理页）、批量建域、批量设代理、预览转执行。
            loading = browser.new_page(viewport={"width": 1440, "height": 900})
            loading.on(
                "pageerror", lambda exc: errors.append(f"loading pageerror: {exc}")
            )
            loading.on("console", on_console)
            loading.route("**/api/v1/**", api)
            zone_count = len(ZONES["items"])
            try:
                hold_paths.add("/api/v1/zones/directory")
                loading.goto(base, wait_until="networkidle")
                pick_account(loading)
                loading.locator("[data-zone-picker]").click()
                loading.wait_for_selector("[data-zone-menu]", timeout=10_000)
                loading.wait_for_selector("text=正在读取该账号的域名…", timeout=10_000)
                if loading.locator("[data-zone-menu] .resource-skeleton-row").count() < 4:
                    raise AssertionError("域名选择器加载态缺少骨架行")
                header_text = loading.locator(
                    "[data-zone-menu] .resource-section-actions"
                ).inner_text()
                if "0" in header_text:
                    raise AssertionError("域名选择器加载中不应显示 0")
                if (
                    loading.locator("[data-zone-menu] .resource-list").get_attribute(
                        "aria-busy"
                    )
                    != "true"
                ):
                    raise AssertionError("域名选择器加载列表未标记 aria-busy")
                if loading.locator('[data-resource-kind="zone"]').count() != 0:
                    raise AssertionError("域名未返回前不应显示域名项")
                loading.screenshot(
                    path=os.path.join(shots, "loading_zone_picker_1440.png")
                )
                release_held("/api/v1/zones/directory", directory_snapshot_body())
                loading.wait_for_function(
                    f"document.querySelectorAll('[data-resource-kind=\"zone\"]').length === {zone_count}",
                    timeout=10_000,
                )
                if loading.locator("[data-zone-menu] .resource-skeleton-row").count() != 0:
                    raise AssertionError("域名返回后骨架行未移除")
                if str(zone_count) not in loading.locator(
                    "[data-zone-menu] .resource-section-actions"
                ).inner_text():
                    raise AssertionError("域名加载完成后数量未显示")
                loading.keyboard.press("Escape")
                loading.wait_for_selector("[data-zone-menu]", state="detached", timeout=5_000)

                hold_paths.add("/api/v1/zones/directory")
                loading.goto(base + "/zones", wait_until="domcontentloaded")
                loading.wait_for_selector(".zones-account select", timeout=10_000)
                loading.locator(".zones-account select").select_option("t1")
                loading.wait_for_selector(".zones-loading", timeout=10_000)
                if loading.locator(".zone-skeleton-row").count() != 5:
                    raise AssertionError("域名管理页加载态缺少表格骨架")
                context_text = loading.locator(".zones-context").inner_text()
                if "正在读取账号域名" not in context_text or "0 个域名" in context_text:
                    raise AssertionError(f"域名管理页加载态计数文案异常: {context_text}")
                if loading.locator(".zones-count").inner_text().strip() != "读取中…":
                    raise AssertionError("域名管理页加载态数量不应显示 0")
                if not loading.locator(".zones-search input").is_disabled():
                    raise AssertionError("域名加载中搜索框应禁用")
                loading.screenshot(
                    path=os.path.join(shots, "loading_zones_page_1440.png")
                )
                release_held("/api/v1/zones/directory", directory_snapshot_body())
                loading.wait_for_function(
                    f"document.querySelectorAll('[data-zone-row]').length === {zone_count}",
                    timeout=10_000,
                )
                if loading.locator(".zones-loading").count() != 0:
                    raise AssertionError("域名返回后表格骨架未移除")
                if f"显示 {zone_count}/{zone_count}" not in loading.locator(
                    ".zones-count"
                ).inner_text():
                    raise AssertionError("域名管理页加载完成后计数未恢复")

                # 刷新保留旧数据并显示刷新中。
                hold_paths.add("/api/v1/zones/directory/sync")
                loading.get_by_role("button", name="刷新", exact=True).click()
                loading.wait_for_selector("text=刷新中…", timeout=10_000)
                if loading.locator("[data-zone-row]").count() != zone_count:
                    raise AssertionError("域名列表刷新中不应清空旧数据")
                if loading.locator(".zones-panel").get_attribute("aria-busy") != "true":
                    raise AssertionError("域名列表刷新中未标记 aria-busy")
                release_held("/api/v1/zones/directory/sync", directory_sync_snapshot())
                loading.wait_for_function(
                    "document.querySelector('.zones-panel')?.getAttribute('aria-busy') !== 'true'",
                    timeout=10_000,
                )

                # 批量建域执行中：真实进度、并发参数、当前项与限流退避；取消后继续完成。
                pick_account(loading, "t1")
                loading.locator("[data-add-zone]").click()
                loading.wait_for_selector(".zone-add-modal", timeout=10_000)
                loading.locator(".zone-add-modal textarea").fill(
                    "new.example.org\nnew2.example.org"
                )
                zone_batch_state["scenario"] = "hold"
                loading.locator('.zone-add-modal button[type="submit"]').click()
                loading.wait_for_selector(".zone-batch-body.is-running", timeout=10_000)
                loading.wait_for_selector(".zone-batch-chip.is-retrying", timeout=10_000)
                busy_text = loading.locator(".zone-add-modal").inner_text()
                if "正在创建域名" not in busy_text or "已用时" not in busy_text:
                    raise AssertionError(f"建域执行中状态文案缺失: {busy_text[:300]}")
                params_text = loading.locator(".zone-batch-params").inner_text()
                if (
                    "并发 2" not in params_text
                    or "请求间隔 0.5 秒" not in params_text
                    or "最大重试 5 次" not in params_text
                ):
                    raise AssertionError(f"建域执行中未展示执行参数: {params_text}")
                counts_text = loading.locator(".zone-batch-counts").inner_text()
                if "已处理" not in counts_text or "进行中" not in counts_text:
                    raise AssertionError(f"建域执行中计数不完整: {counts_text}")
                chips = loading.locator(".zone-batch-chip")
                if chips.count() != 1 or "new2.example.org" not in chips.first.inner_text():
                    raise AssertionError("正在处理区域未显示当前域名")
                chip_text = chips.first.inner_text()
                if "重试" not in chip_text:
                    raise AssertionError(f"限流退避项缺少重试提示: {chip_text}")
                active_note = loading.locator(".zone-batch-retry-note").inner_text()
                if "限流" not in active_note or "退避重试" not in active_note:
                    raise AssertionError(f"缺少限流退避说明: {active_note}")
                table_text = loading.locator(".zone-batch-table").inner_text()
                if "已创建" not in table_text or "限流退避" not in table_text:
                    raise AssertionError(f"逐项明细未实时展示状态: {table_text[:200]}")
                if loading.locator(".zone-batch-filter").count() != 0:
                    raise AssertionError("执行中不应显示结果筛选")
                if loading.locator('.zone-add-modal button[type="submit"]').count() != 0:
                    raise AssertionError("建域执行中不应保留创建提交按钮")
                if loading.locator(".zone-add-modal .icon-button").is_enabled():
                    raise AssertionError("建域执行中不应允许关闭弹窗")
                if loading.locator(".zone-add-modal").get_attribute("aria-busy") != "true":
                    raise AssertionError("建域执行中弹窗未标记 aria-busy")
                progress_now = loading.locator(
                    ".zone-batch-body .progress-track"
                ).get_attribute("aria-valuenow")
                if progress_now != "1":
                    raise AssertionError(f"真实进度未按已处理项推进: {progress_now}")
                loading.locator(".zone-batch-events summary").click()
                loading.wait_for_selector(
                    ".zone-batch-events .scan-event.warning", timeout=5_000
                )
                events_text = loading.locator(".zone-batch-events").inner_text()
                if "触发 Cloudflare 限流" not in events_text or "第 1/5 次" not in events_text:
                    raise AssertionError(f"执行记录缺少限流重试事件: {events_text[:300]}")
                loading.screenshot(
                    path=os.path.join(shots, "zone_batch_running_1440.png")
                )

                loading.get_by_role("button", name="取消任务", exact=True).click()
                loading.wait_for_selector(".zone-batch-body.is-result", timeout=10_000)
                cancelled_text = loading.locator(".zone-add-modal").inner_text()
                if "任务已取消" not in cancelled_text or "继续剩余（1）" not in cancelled_text:
                    raise AssertionError(f"取消结果缺少继续入口: {cancelled_text[:300]}")
                if loading.locator(".zone-batch-table tbody tr.is-cancelled").count() != 1:
                    raise AssertionError("取消结果未标记已取消行")
                if loading.locator(".zone-batch-filter").count() != 1:
                    raise AssertionError("取消结果缺少需关注筛选")
                loading.locator(".zone-batch-filter").get_by_role(
                    "button", name="需关注 1"
                ).click()
                if loading.locator(".zone-batch-table tbody tr").count() != 1:
                    raise AssertionError("需关注筛选未只保留异常项")
                loading.screenshot(
                    path=os.path.join(shots, "zone_batch_cancelled_1440.png")
                )
                loading.locator(".zone-batch-filter").get_by_role(
                    "button", name="全部 2"
                ).click()
                loading.get_by_role("button", name="继续剩余（1）", exact=True).click()
                loading.wait_for_selector(".zone-batch-body.is-running", timeout=10_000)
                loading.wait_for_function(
                    "document.querySelector('.zone-batch-body')?.classList.contains('is-result')",
                    timeout=10_000,
                )
                done_text = loading.locator(".zone-add-modal").inner_text()
                if "建域完成" not in done_text or "创建 2" not in done_text:
                    raise AssertionError(f"继续处理后结果异常: {done_text[:300]}")
                if loading.get_by_role("button", name="继续剩余（1）", exact=True).count() != 0:
                    raise AssertionError("全部完成后仍显示继续按钮")
                loading.screenshot(
                    path=os.path.join(shots, "zone_batch_continue_done_1440.png")
                )
                loading.locator(".zone-add-modal").get_by_role(
                    "button", name="完成", exact=True
                ).click()
                loading.wait_for_selector(
                    ".zone-add-modal", state="detached", timeout=5_000
                )

                # 批量设代理执行中。
                loading.goto(base, wait_until="networkidle")
                pick_account(loading)
                pick_zone(loading)
                loading.wait_for_selector(
                    ".records-table tbody tr:not(.skeleton-row)", timeout=10_000
                )
                loading.locator(
                    ".records-table tbody tr .checkbox-hit input"
                ).first.check()
                loading.wait_for_selector(".bulk-bar", timeout=5_000)
                hold_paths.add("/api/v1/records/bulk-update")
                loading.locator(".bulk-bar").get_by_role(
                    "button", name="设为已代理", exact=True
                ).click()
                loading.wait_for_selector(
                    '.bulk-bar button[aria-busy="true"]', timeout=5_000
                )
                if "设置中…" not in loading.locator(
                    '.bulk-bar button[aria-busy="true"]'
                ).inner_text():
                    raise AssertionError("批量设代理缺少执行中文案")
                loading.screenshot(
                    path=os.path.join(shots, "loading_bulk_proxy_1440.png")
                )
                release_held(
                    "/api/v1/records/bulk-update",
                    {"updated": ["r1"], "failed": [], "total": 1},
                )
                loading.wait_for_selector("text=已设置 1 条记录为已代理", timeout=10_000)
                loading.wait_for_selector(".bulk-bar", state="detached", timeout=5_000)

                # 预览转执行提交中。
                loading.get_by_role("button", name="批量操作", exact=True).click()
                loading.wait_for_selector(".drawer.open", timeout=10_000)
                loading.locator(".action-card").first.click()
                loading.locator(".drawer .inspector-body").get_by_placeholder(
                    "198.51.100.10 或 target.example.net"
                ).fill("198.51.100.77")
                loading.get_by_role("button", name="预览变更", exact=True).click()
                loading.wait_for_selector("text=预览任务返回 3 条变更", timeout=10_000)
                hold_paths.add("/api/v1/jobs/job-9002/execute")
                loading.get_by_role("button", name="执行变更", exact=True).click()
                loading.wait_for_selector(
                    '.drawer button[aria-busy="true"]', timeout=5_000
                )
                if "正在提交执行…" not in loading.locator(
                    '.drawer button[aria-busy="true"]'
                ).inner_text():
                    raise AssertionError("预览执行提交中缺少忙态文案")
                if loading.locator('.drawer button[aria-busy="true"]').is_enabled():
                    raise AssertionError("预览执行提交中按钮应禁用")
                loading.screenshot(
                    path=os.path.join(shots, "loading_preview_execute_1440.png")
                )
                release_held(
                    "/api/v1/jobs/job-9002/execute", {"job_id": "job-9001"}
                )
                loading.wait_for_selector("text=TASK DETAIL", timeout=10_000)
            finally:
                for held_path in list(hold_paths):
                    held_routes.pop(held_path, None)
                hold_paths.clear()
                loading.close()

            # 批量建域失败重试与 390 窄屏结果弹窗。
            batch_retry = browser.new_page(viewport={"width": 1440, "height": 900})
            batch_retry.on(
                "pageerror", lambda exc: errors.append(f"zone-retry pageerror: {exc}")
            )
            batch_retry.on("console", on_console)
            batch_retry.route("**/api/v1/**", api)
            try:
                batch_retry.goto(base, wait_until="networkidle")
                pick_account(batch_retry)
                batch_retry.locator("[data-domain-menu]").click()
                batch_retry.wait_for_selector(
                    "[data-domain-add]", state="visible", timeout=5_000
                )
                batch_retry.locator("[data-domain-add]").click()
                batch_retry.wait_for_selector(".zone-add-modal", timeout=10_000)
                batch_retry.locator(".zone-add-modal textarea").fill(
                    "rate.example.org\nperm.example.org"
                )
                zone_batch_state["scenario"] = "retry"
                batch_retry.locator('.zone-add-modal button[type="submit"]').click()
                batch_retry.wait_for_selector(".zone-batch-body.is-result", timeout=10_000)
                failed_text = batch_retry.locator(".zone-add-modal").inner_text()
                if "建域失败" not in failed_text or "重试失败项（1）" not in failed_text:
                    raise AssertionError(f"失败结果缺少重试入口: {failed_text[:300]}")
                if "需关注 2" not in failed_text:
                    raise AssertionError("失败结果缺少需关注筛选计数")
                if batch_retry.locator(".zone-batch-retryable").count() != 1:
                    raise AssertionError("可重试失败项未标记可重试")
                if batch_retry.locator(".zone-batch-nonretryable").count() != 1:
                    raise AssertionError("不可重试失败项未标记需人工处理")
                batch_retry.locator(".zone-batch-filter").get_by_role(
                    "button", name="需关注 2"
                ).click()
                if batch_retry.locator(".zone-batch-table tbody tr").count() != 2:
                    raise AssertionError("失败结果需关注筛选数量异常")
                batch_retry.screenshot(
                    path=os.path.join(shots, "zone_batch_failed_1440.png")
                )
                batch_retry.get_by_role(
                    "button", name="重试失败项（1）", exact=True
                ).click()
                batch_retry.wait_for_selector("text=部分域名未完成", timeout=10_000)
                retried_text = batch_retry.locator(".zone-add-modal").inner_text()
                if "创建 1，跳过 0，失败 1" not in retried_text:
                    raise AssertionError(f"重试后结果计数异常: {retried_text[:300]}")
                if (
                    batch_retry.get_by_role(
                        "button", name="重试失败项（1）", exact=True
                    ).count()
                    != 0
                ):
                    raise AssertionError("重试完成后仍显示重试按钮")
                if "ns1.rate.example.org" not in retried_text:
                    raise AssertionError("重试成功后未显示新 nameserver")
                if not any(
                    action == "retry"
                    for _batch_id, action in zone_batch_state["actions"]
                ):
                    raise AssertionError("未调用 retry 接口")
                batch_retry.screenshot(
                    path=os.path.join(shots, "zone_batch_retried_1440.png")
                )

                batch_retry.set_viewport_size({"width": 390, "height": 844})
                batch_retry.wait_for_timeout(250)
                modal_box = batch_retry.locator(".zone-add-modal").bounding_box()
                if (
                    not modal_box
                    or modal_box["x"] < -1
                    or modal_box["x"] + modal_box["width"] > 391
                ):
                    raise AssertionError(f"390 建域弹窗超出视口: {modal_box}")
                if (
                    batch_retry.evaluate(
                        "document.documentElement.scrollWidth - window.innerWidth"
                    )
                    > 1
                ):
                    raise AssertionError("390 建域弹窗出现页面横滚")
                body_overflow = batch_retry.locator(
                    ".zone-add-modal .modal-body"
                ).evaluate("el => el.scrollWidth - el.clientWidth")
                if body_overflow > 1:
                    raise AssertionError(
                        f"390 建域弹窗正文横向溢出 {body_overflow}px"
                    )
                table_overflow = batch_retry.locator(
                    ".zone-batch-table-wrap"
                ).evaluate("el => el.scrollWidth - el.clientWidth")
                if table_overflow <= 1:
                    raise AssertionError("390 建域明细表未在自身容器内横向滚动")
                batch_retry.screenshot(
                    path=os.path.join(shots, "zone_batch_result_390.png")
                )
                batch_retry.get_by_role("button", name="完成", exact=True).click()
                batch_retry.wait_for_selector(
                    ".zone-add-modal", state="detached", timeout=5_000
                )
            finally:
                zone_batch_state["scenario"] = "normal"
                batch_retry.close()

            # 批量建域会话恢复：刷新后重新打开弹窗；服务端任务失效后明确提示并允许重填。
            batch_restore = browser.new_page(viewport={"width": 1440, "height": 900})
            batch_restore.on(
                "pageerror", lambda exc: errors.append(f"zone-restore pageerror: {exc}")
            )
            batch_restore.on("console", on_console)
            batch_restore.route("**/api/v1/**", api)
            try:
                batch_restore.goto(base, wait_until="networkidle")
                pick_account(batch_restore)
                batch_restore.locator("[data-domain-menu]").click()
                batch_restore.wait_for_selector(
                    "[data-domain-add]", state="visible", timeout=5_000
                )
                batch_restore.locator("[data-domain-add]").click()
                batch_restore.wait_for_selector(".zone-add-modal", timeout=10_000)
                batch_restore.locator(".zone-add-modal textarea").fill(
                    "resume.example.org\nresume2.example.org"
                )
                zone_batch_state["scenario"] = "hold"
                batch_restore.locator('.zone-add-modal button[type="submit"]').click()
                batch_restore.wait_for_selector(
                    ".zone-batch-chip.is-retrying", timeout=10_000
                )
                stored_batch_id = batch_restore.evaluate(
                    "sessionStorage.getItem('cf-zone-batch')"
                )
                if not stored_batch_id:
                    raise AssertionError("批量建域任务未写入会话恢复标识")
                batch_restore.reload(wait_until="networkidle")
                batch_restore.wait_for_selector(".zone-add-modal", timeout=10_000)
                batch_restore.wait_for_selector(
                    ".zone-batch-body.is-running", timeout=10_000
                )
                if batch_restore.locator(".zone-batch-chip").count() != 1:
                    raise AssertionError("刷新后未恢复正在处理的域名")
                expected_resource_errors["remaining"] += 1
                zone_batch_state["missing"].add(stored_batch_id)
                batch_restore.wait_for_selector("text=任务记录已失效", timeout=10_000)
                if (
                    batch_restore.get_by_role(
                        "button", name="继续剩余（1）", exact=True
                    ).count()
                    != 0
                ):
                    raise AssertionError("任务失效后仍显示继续操作")
                batch_restore.screenshot(
                    path=os.path.join(shots, "zone_batch_expired_1440.png")
                )
                batch_restore.get_by_role(
                    "button", name="重新填写", exact=True
                ).click()
                batch_restore.wait_for_selector(".zone-add-modal textarea", timeout=5_000)
                if (
                    batch_restore.evaluate(
                        "sessionStorage.getItem('cf-zone-batch')"
                    )
                    is not None
                ):
                    raise AssertionError("重新填写后未清除失效任务标识")
                batch_restore.locator(".zone-add-modal .icon-button").click()
                batch_restore.wait_for_selector(
                    ".zone-add-modal", state="detached", timeout=5_000
                )
            finally:
                zone_batch_state["scenario"] = "normal"
                batch_restore.close()

            # 查找详情弹窗：加载态、失败与重试。
            def detail_console(msg, bucket: list[str]) -> None:
                if msg.type == "error" and "Failed to load resource" not in msg.text:
                    bucket.append(f"detail console-{msg.type}: {msg.text}")

            detail_page = browser.new_page(viewport={"width": 1440, "height": 900})
            detail_errors: list[str] = []
            detail_page.on(
                "pageerror",
                lambda exc: detail_errors.append(f"detail pageerror: {exc}"),
            )
            detail_page.on(
                "console", lambda msg: detail_console(msg, detail_errors)
            )
            detail_page.route("**/api/v1/**", api)
            try:
                detail_page.goto(base + "/zones", wait_until="networkidle")
                detail_page.wait_for_selector("[data-zones-page]", timeout=10_000)
                detail_page.locator("[data-find-trigger]").click()
                detail_page.wait_for_selector("[data-find-dialog]", timeout=10_000)
                detail_page.locator("[data-find-input]").fill("example.com")
                find_batch_state["next_scenario"] = "normal"
                detail_page.locator("[data-find-start]").click()
                detail_page.wait_for_selector(".find-result-row", timeout=15_000)
                hold_paths.add("/api/v1/records")
                detail_page.locator(".find-result-row td").nth(1).click()
                detail_page.wait_for_selector("#find-detail-title", timeout=10_000)
                detail_page.wait_for_selector(".domain-record-loading", timeout=10_000)
                if "正在读取记录…" not in detail_page.locator(
                    ".domain-detail-modal"
                ).inner_text():
                    raise AssertionError("详情弹窗缺少 DNS 记录加载文案")
                if (
                    detail_page.locator(
                        ".domain-detail-records .data-table-wrap"
                    ).get_attribute("aria-busy")
                    != "true"
                ):
                    raise AssertionError("详情弹窗 DNS 记录加载区未标记 aria-busy")
                detail_page.screenshot(
                    path=os.path.join(shots, "loading_find_detail_1440.png")
                )
                release_held("/api/v1/records", RECORDS)
                detail_page.wait_for_selector(
                    ".domain-records-table tbody tr", timeout=10_000
                )
                if detail_page.locator(".domain-record-loading").count() != 0:
                    raise AssertionError("详情弹窗记录返回后骨架未移除")
            finally:
                for held_path in list(hold_paths):
                    held_routes.pop(held_path, None)
                hold_paths.clear()
                detail_page.close()
            if detail_errors:
                errors.extend(detail_errors[:3])

            error_page = browser.new_page(viewport={"width": 1440, "height": 900})
            error_errors: list[str] = []
            error_page.on(
                "pageerror",
                lambda exc: error_errors.append(f"detail pageerror: {exc}"),
            )
            error_page.on(
                "console", lambda msg: detail_console(msg, error_errors)
            )
            error_page.route("**/api/v1/**", api)
            try:
                error_page.goto(base + "/zones", wait_until="networkidle")
                error_page.wait_for_selector("[data-zones-page]", timeout=10_000)
                error_page.locator("[data-find-trigger]").click()
                error_page.wait_for_selector("[data-find-dialog]", timeout=10_000)
                error_page.locator("[data-find-input]").fill("example.com")
                find_batch_state["next_scenario"] = "normal"
                error_page.locator("[data-find-start]").click()
                error_page.wait_for_selector(".find-result-row", timeout=15_000)
                records_failures["remaining"] = 2
                error_page.locator(".find-result-row td").nth(1).click()
                error_page.wait_for_selector("text=DNS 记录读取失败", timeout=10_000)
                if "模拟读取失败" not in error_page.locator(
                    ".domain-detail-modal"
                ).inner_text():
                    raise AssertionError("详情弹窗失败态未显示错误原因")
                error_page.screenshot(
                    path=os.path.join(shots, "find_detail_error_1440.png")
                )
                error_page.locator(".domain-record-empty").get_by_role(
                    "button", name="重试"
                ).click()
                error_page.wait_for_selector(
                    ".domain-records-table tbody tr", timeout=10_000
                )
                if error_page.get_by_text("DNS 记录读取失败").count():
                    raise AssertionError("详情弹窗重试成功后仍显示失败态")
            finally:
                records_failures["remaining"] = 0
                error_page.close()
            if error_errors:
                errors.extend(error_errors[:3])

            # 跨账号域名目录：缓存展示、stale_only 同步、部分失败重试、取消、分页选择、
            # CSV 导出、跨账号选择器、批量催激活与移除、响应式与减少动效。
            cross_t1 = [
                {
                    "name": "alpha.example.com",
                    "status": "active",
                    "id": "za1",
                    "name_servers": ["ns1.alpha.example.com", "ns2.alpha.example.com"],
                },
                {
                    "name": "beta.example.com",
                    "status": "pending",
                    "id": "za2",
                    "name_servers": ["ns1.beta.example.com"],
                },
                {
                    "name": "zeta.example.com",
                    "status": "pending",
                    "id": "za4",
                    "name_servers": ["ns1.zeta.example.com"],
                },
                *[
                    {
                        "name": f"t1-fill-{index:02d}.example.com",
                        "status": "active",
                        "id": f"za-f{index:02d}",
                        "name_servers": [f"ns1.t1-fill-{index:02d}.example.com"],
                    }
                    for index in range(1, 29)
                ],
            ]
            cross_t2 = [
                {
                    "name": "alpha.example.com",
                    "status": "active",
                    "id": "zb3",
                    "name_servers": ["ns1.t2-alpha.example.net"],
                },
                {
                    "name": "gamma.example.net",
                    "status": "moved",
                    "id": "zb1",
                    "name_servers": ["ns1.gamma.example.net", "ns2.gamma.example.net"],
                },
                {
                    "name": "delta.example.net",
                    "status": "pending",
                    "id": "zb2",
                    "name_servers": ["ns1.delta.example.net"],
                },
                {
                    "name": "epsilon.example.net",
                    "status": "pending",
                    "id": "zb4",
                    "name_servers": ["ns1.epsilon.example.net"],
                },
                *[
                    {
                        "name": f"t2-fill-{index:02d}.example.net",
                        "status": "active",
                        "id": f"zb-f{index:02d}",
                        "name_servers": [f"ns1.t2-fill-{index:02d}.example.net"],
                    }
                    for index in range(1, 28)
                ],
            ]
            cross_state = {
                "revision": 20,
                "zones": {"t1": cross_t1, "t2": cross_t2},
                "snapshots": {
                    "t1": {
                        "items": [dict(cross_t1[0]), dict(cross_t1[1])],
                        "synced_at": "2026-11-15T16:50:00+08:00",
                        "last_attempt_at": "2026-11-15T16:50:00+08:00",
                        "last_error": "",
                        "stale": True,
                        "needs_sync": True,
                    },
                    "t2": {
                        "items": [],
                        "synced_at": "",
                        "last_attempt_at": "",
                        "last_error": "",
                        "stale": True,
                        "needs_sync": True,
                    },
                },
                "sync": None,
                "phase": "initial",
                "sync_posts": [],
                "cancel_posts": 0,
                "delete_payloads": [],
                "activation_payloads": [],
                "csv_queries": [],
                "hold_delete": False,
                "held_delete": [],
                "hold_activation": False,
                "held_activation": [],
                "delete_fail": set(),
                "delete_conflict": set(),
                "csv_forced_meta": None,
                "settings": {
                    "auto_sync_enabled": True,
                    "auto_sync_interval_minutes": 5,
                    "updated_at": "2026-12-25T09:00:00.000+00:00",
                },
            }
            cross_sync_active = {"pending", "running", "cancelling"}

            def cross_zone_item(zone: dict, account: str) -> dict:
                return {
                    "account": account,
                    "name": str(zone.get("name", "")),
                    "status": str(zone.get("status", "")),
                    "id": str(zone.get("id", "")),
                    "name_servers": list(zone.get("name_servers") or []),
                }

            def cross_directory_body() -> dict:
                accounts_out: list[dict] = []
                items: list[dict] = []
                current_sync = cross_state["sync"]
                in_flight = (
                    set(current_sync.get("in_flight", []))
                    if current_sync
                    and current_sync.get("status") in cross_sync_active
                    else set()
                )
                for account_name in ("t1", "t2"):
                    snap = cross_state["snapshots"][account_name]
                    rows = [
                        cross_zone_item(zone, account_name)
                        for zone in sorted(
                            snap["items"],
                            key=lambda item: (
                                str(item.get("name", "")).lower(),
                                str(item.get("id", "")),
                            ),
                        )
                    ]
                    accounts_out.append(
                        {
                            "account": account_name,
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
                            "synced_at": snap["synced_at"],
                            "last_attempt_at": snap["last_attempt_at"],
                            "last_error": snap["last_error"],
                            "stale": snap["stale"],
                            "needs_sync": snap["needs_sync"],
                            "syncing": account_name in in_flight,
                        }
                    )
                    items.extend(rows)
                return {
                    "revision": cross_state["revision"],
                    "generated_at": "2026-11-15T17:00:05+08:00",
                    "ttl_seconds": 300,
                    "syncing": bool(
                        current_sync
                        and current_sync.get("status") in cross_sync_active
                    ),
                    "accounts": accounts_out,
                    "total": len(items),
                    "items": items,
                }

            def cross_idle_snapshot() -> dict:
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
                    "revision": cross_state["revision"],
                }

            def cross_sync_account(
                name: str,
                status: str,
                zones_total: int = 0,
                *,
                error: str = "",
                retryable: bool = False,
                attempts: int = 0,
                retry_kind: str = "",
                retry_delay: float = 0.0,
            ) -> dict:
                return {
                    "account": name,
                    "status": status,
                    "zones_total": zones_total,
                    "error": error,
                    "error_kind": "server_error" if error else "",
                    "retryable": retryable,
                    "attempts": attempts,
                    "retry_delay": retry_delay,
                    "retry_until": "" if not retry_kind else "2026-11-15T17:00:03+08:00",
                    "retry_kind": retry_kind,
                    "started_at": "2026-11-15T17:00:01+08:00",
                    "finished_at": "" if status in {"pending", "syncing"} else "2026-11-15T17:00:04+08:00",
                    "elapsed_ms": 0 if status == "pending" else 1200,
                }

            def cross_snapshot(
                sync_id: str,
                status: str,
                *,
                stale_only: bool,
                accounts: list[dict],
                events: list[dict],
                error: str = "",
                can_cancel: bool = False,
                can_retry: bool = False,
                finished: bool = False,
                in_flight: list[str] | None = None,
            ) -> dict:
                done = sum(1 for row in accounts if row["status"] == "done")
                failed = sum(1 for row in accounts if row["status"] == "error")
                cancelled = sum(1 for row in accounts if row["status"] == "cancelled")
                return {
                    "sync_id": sync_id,
                    "status": status,
                    "stale_only": stale_only,
                    "params": {
                        "account_workers": 4,
                        "interval": 0.5,
                        "max_retries": 5,
                    },
                    "accounts_total": len(accounts),
                    "accounts_finished": done + failed + cancelled,
                    "accounts_done": done,
                    "accounts_failed": failed,
                    "accounts_cancelled": cancelled,
                    "zones_total": sum(
                        row["zones_total"]
                        for row in accounts
                        if row["status"] == "done"
                    ),
                    "retryable_failed": sum(
                        1
                        for row in accounts
                        if row["status"] == "error" and row["retryable"]
                    ),
                    "in_flight": in_flight
                    if in_flight is not None
                    else [
                        row["account"]
                        for row in accounts
                        if row["status"] == "syncing"
                    ],
                    "can_cancel": can_cancel,
                    "can_retry": can_retry,
                    "accounts": accounts,
                    "events": events,
                    "error": error,
                    "started_at": "2026-11-15T17:00:01+08:00",
                    "finished_at": "2026-11-15T17:00:04+08:00" if finished else "",
                    "elapsed_ms": 1200,
                    "revision": cross_state["revision"],
                }

            def cross_sync_get() -> dict:
                current = cross_state["sync"]
                if current is None:
                    return cross_idle_snapshot()
                phase = cross_state["phase"]
                if phase == "initial_poll":
                    snap_t1 = cross_state["snapshots"]["t1"]
                    snap_t2 = cross_state["snapshots"]["t2"]
                    snap_t1.update(
                        items=[dict(zone) for zone in cross_state["zones"]["t1"]],
                        synced_at="2026-11-15T17:00:04+08:00",
                        last_attempt_at="2026-11-15T17:00:04+08:00",
                        last_error="",
                        stale=False,
                        needs_sync=False,
                    )
                    snap_t2.update(
                        items=[],
                        last_attempt_at="2026-11-15T17:00:04+08:00",
                        last_error="模拟读取失败",
                        stale=True,
                        needs_sync=True,
                    )
                    cross_state["revision"] += 1
                    cross_state["phase"] = "partial"
                    cross_state["sync"] = cross_snapshot(
                        current["sync_id"],
                        "partial",
                        stale_only=current["stale_only"],
                        accounts=[
                            cross_sync_account("t1", "done", len(cross_t1)),
                            cross_sync_account(
                                "t2",
                                "error",
                                error="模拟读取失败",
                                retryable=True,
                                attempts=1,
                                retry_kind="server_error",
                            ),
                        ],
                        events=[
                            {
                                "ts": "2026-11-15T17:00:00+08:00",
                                "level": "info",
                                "account": "",
                                "message": "同步任务已创建，目标 2 个账号",
                            },
                            {
                                "ts": "2026-11-15T17:00:01+08:00",
                                "level": "info",
                                "account": "t1",
                                "message": "开始读取账号 t1 的 zone 列表",
                            },
                            {
                                "ts": "2026-11-15T17:00:01+08:00",
                                "level": "info",
                                "account": "t2",
                                "message": "开始读取账号 t2 的 zone 列表",
                            },
                            {
                                "ts": "2026-11-15T17:00:02+08:00",
                                "level": "success",
                                "account": "t1",
                                "message": f"读取完成：{len(cross_t1)} 个域名",
                            },
                            {
                                "ts": "2026-11-15T17:00:03+08:00",
                                "level": "warning",
                                "account": "t2",
                                "message": "服务端临时错误，1 秒后重试（第 1/5 次）",
                            },
                            {
                                "ts": "2026-11-15T17:00:04+08:00",
                                "level": "error",
                                "account": "t2",
                                "message": "读取账号 t2 失败：模拟读取失败",
                            },
                            {
                                "ts": "2026-11-15T17:00:04+08:00",
                                "level": "warning",
                                "account": "",
                                "message": f"同步部分完成：成功 1，失败 1，已读取 {len(cross_t1)} 个域名",
                            },
                        ],
                        can_retry=True,
                        finished=True,
                    )
                    return cross_state["sync"]
                if phase == "retry_poll":
                    snap_t2 = cross_state["snapshots"]["t2"]
                    snap_t2.update(
                        items=[dict(zone) for zone in cross_state["zones"]["t2"]],
                        synced_at="2026-11-15T17:00:08+08:00",
                        last_attempt_at="2026-11-15T17:00:08+08:00",
                        last_error="",
                        stale=False,
                        needs_sync=False,
                    )
                    cross_state["revision"] += 1
                    cross_state["phase"] = "done"
                    cross_state["sync"] = cross_snapshot(
                        current["sync_id"],
                        "done",
                        stale_only=False,
                        accounts=[
                            cross_sync_account("t2", "done", len(cross_t2))
                        ],
                        events=[
                            {
                                "ts": "2026-11-15T17:00:05+08:00",
                                "level": "info",
                                "account": "",
                                "message": "同步任务已创建，目标 1 个账号",
                            },
                            {
                                "ts": "2026-11-15T17:00:06+08:00",
                                "level": "info",
                                "account": "t2",
                                "message": "开始读取账号 t2 的 zone 列表",
                            },
                            {
                                "ts": "2026-11-15T17:00:08+08:00",
                                "level": "success",
                                "account": "t2",
                                "message": f"读取完成：{len(cross_t2)} 个域名",
                            },
                            {
                                "ts": "2026-11-15T17:00:08+08:00",
                                "level": "success",
                                "account": "",
                                "message": f"同步完成：1/1 个账号，共 {len(cross_t2)} 个域名",
                            },
                        ],
                        finished=True,
                    )
                    return cross_state["sync"]
                if phase == "cancelled_poll":
                    cross_state["phase"] = "cancelled"
                    cross_state["sync"] = cross_snapshot(
                        current["sync_id"],
                        "cancelled",
                        stale_only=False,
                        accounts=[
                            cross_sync_account("t1", "cancelled"),
                            cross_sync_account("t2", "cancelled"),
                        ],
                        events=[
                            {
                                "ts": "2026-11-15T17:00:09+08:00",
                                "level": "info",
                                "account": "",
                                "message": "同步任务已创建，目标 2 个账号",
                            },
                            {
                                "ts": "2026-11-15T17:00:10+08:00",
                                "level": "warning",
                                "account": "",
                                "message": "已请求取消，等待进行中的账号读取返回",
                            },
                            {
                                "ts": "2026-11-15T17:00:11+08:00",
                                "level": "warning",
                                "account": "",
                                "message": "同步已取消：已完成 0/2 个账号，已读取 0 个域名，2 个账号未完成",
                            },
                        ],
                        finished=True,
                    )
                    return cross_state["sync"]
                if phase == "final_poll":
                    cross_state["phase"] = "final_done"
                    cross_state["revision"] += 1
                    cross_state["sync"] = cross_snapshot(
                        current["sync_id"],
                        "done",
                        stale_only=False,
                        accounts=[
                            cross_sync_account("t1", "done", len(cross_state["zones"]["t1"])),
                            cross_sync_account("t2", "done", len(cross_state["zones"]["t2"])),
                        ],
                        events=[
                            {
                                "ts": "2026-11-15T17:00:12+08:00",
                                "level": "info",
                                "account": "",
                                "message": "同步任务已创建，目标 2 个账号",
                            },
                            {
                                "ts": "2026-11-15T17:00:13+08:00",
                                "level": "success",
                                "account": "",
                                "message": "同步完成：2/2 个账号",
                            },
                        ],
                        finished=True,
                    )
                    return cross_state["sync"]
                return current

            def cross_remove_zone(account: str, zone_id: str, zone_name: str) -> None:
                cross_state["zones"][account] = [
                    zone
                    for zone in cross_state["zones"][account]
                    if str(zone.get("id")) != zone_id
                ]
                snap = cross_state["snapshots"][account]
                snap["items"] = [
                    zone
                    for zone in snap["items"]
                    if str(zone.get("id")) != zone_id
                ]
                cross_state["revision"] += 1

            def cross_csv(route, query: dict) -> None:
                cross_state["csv_queries"].append(dict(query))
                body = cross_directory_body()
                keyword = str(query.get("filter", [""])[0]).strip().lower()
                want_status = str(query.get("status", ["all"])[0]).strip().lower()
                buf = io.StringIO()
                writer = csv.DictWriter(
                    buf,
                    fieldnames=[
                        "account",
                        "name",
                        "status",
                        "zone_id",
                        "nameservers",
                    ],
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
                meta = cross_state["csv_forced_meta"] or {
                    "covered": 2,
                    "missing": 0,
                    "stale": 0,
                }
                route.fulfill(
                    status=200,
                    headers={
                        "content-disposition": "attachment; filename=zones_all_20261115-170000.csv",
                        "x-zone-directory-revision": str(body["revision"]),
                        "x-zone-directory-covered-count": str(meta["covered"]),
                        "x-zone-directory-missing-count": str(meta["missing"]),
                        "x-zone-directory-stale-count": str(meta["stale"]),
                    },
                    content_type="text/csv; charset=utf-8",
                    body="\ufeff" + buf.getvalue(),
                )

            def cross_offline_csv(route, query: dict) -> None:
                cross_state["csv_queries"].append(dict(query))
                body = cross_directory_body()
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
                meta = cross_state["csv_forced_meta"] or {
                    "covered": covered,
                    "missing": missing,
                    "stale": stale,
                }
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
                            item, synced_at=synced.get(item["account"], "")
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
                        "x-zone-directory-covered-count": str(meta["covered"]),
                        "x-zone-directory-missing-count": str(meta["missing"]),
                        "x-zone-directory-stale-count": str(meta["stale"]),
                        "x-zone-export-rows": str(len(rows)),
                        "x-zone-export-errors": "0",
                    },
                    content_type="text/csv; charset=utf-8",
                    body=render_detail_csv(rows),
                )

            def cross_offline_selected_csv(route, payload: dict) -> None:
                body = cross_directory_body()
                synced = {
                    row["account"]: str(row["synced_at"] or "")
                    for row in body["accounts"]
                }
                index = {
                    (str(item["account"]), str(item["id"])): item
                    for item in body["items"]
                }
                rows: list[dict] = []
                for target in payload.get("items") or []:
                    account = str(target.get("account") or "")
                    zone_id = str(target.get("zone_id") or "")
                    item = index.get((account, zone_id))
                    if item is None:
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
                    else:
                        rows.append(
                            detail_offline_item_row(
                                item, synced_at=synced.get(account, "")
                            )
                        )
                errors = sum(1 for row in rows if row.get("error"))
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

            def cross_api(route) -> None:
                request = route.request
                parsed = urlparse(request.url)
                path = parsed.path
                method = request.method
                query = parse_qs(parsed.query)
                if path.endswith("/api/v1/accounts") and method == "GET":
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "items": [
                                    {
                                        "name": "t1",
                                        "auth": "token",
                                        "email": "不可用",
                                        "secret": "secr...",
                                        "has_secret": True,
                                    },
                                    {
                                        "name": "t2",
                                        "auth": "token",
                                        "email": "不可用",
                                        "secret": "secr...",
                                        "has_secret": True,
                                    },
                                ]
                            }
                        ),
                    )
                    return
                if path.endswith("/api/v1/settings/zone-directory"):
                    payload = (
                        json.loads(request.post_data or "{}")
                        if method == "PUT"
                        else {}
                    )
                    if method == "PUT":
                        cross_state["settings"].update(
                            {
                                "auto_sync_enabled": bool(
                                    payload.get("auto_sync_enabled")
                                ),
                                "auto_sync_interval_minutes": int(
                                    payload.get("auto_sync_interval_minutes")
                                    or 60
                                ),
                                "updated_at": "2026-12-25T09:30:00.000+00:00",
                            }
                        )
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(cross_state["settings"]),
                    )
                    return
                if path.endswith("/api/v1/zones/directory/export-offline.csv") and method == "GET":
                    cross_offline_csv(route, query)
                    return
                if path.endswith("/api/v1/zones/directory/export-offline-selected.csv") and method == "POST":
                    cross_offline_selected_csv(
                        route, json.loads(request.post_data or "{}")
                    )
                    return
                if path.endswith("/api/v1/zones/directory.csv") and method == "GET":
                    cross_csv(route, query)
                    return
                if path.endswith("/api/v1/zones/directory") and method == "GET":
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(cross_directory_body()),
                    )
                    return
                if path.endswith("/api/v1/zones/directory/sync") and method == "GET":
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(cross_sync_get()),
                    )
                    return
                if path.endswith("/api/v1/zones/directory/sync/cancel") and method == "POST":
                    cross_state["cancel_posts"] += 1
                    current = cross_state["sync"]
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
                        current["can_retry"] = False
                        current["events"].append(
                            {
                                "ts": "2026-11-15T17:00:10+08:00",
                                "level": "warning",
                                "account": "",
                                "message": "已请求取消，等待进行中的账号读取返回",
                            }
                        )
                        cross_state["phase"] = "cancelled_poll"
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(current),
                    )
                    return
                if path.endswith("/api/v1/zones/directory/sync") and method == "POST":
                    payload = json.loads(request.post_data or "{}")
                    cross_state["sync_posts"].append(payload)
                    current = cross_state["sync"]
                    if current and current.get("status") in {"pending", "running", "cancelling"}:
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps(current),
                        )
                        return
                    phase = cross_state["phase"]
                    if phase == "initial":
                        cross_state["phase"] = "initial_poll"
                        snapshot = cross_snapshot(
                            "zs-0001",
                            "running",
                            stale_only=bool(payload.get("stale_only")),
                            accounts=[
                                cross_sync_account(
                                    "t1", "syncing", retry_kind="server_error", attempts=1, retry_delay=1.0
                                ),
                                cross_sync_account("t2", "syncing"),
                            ],
                            events=[
                                {
                                    "ts": "2026-11-15T17:00:00+08:00",
                                    "level": "info",
                                    "account": "",
                                    "message": "同步任务已创建，目标 2 个账号",
                                },
                                {
                                    "ts": "2026-11-15T17:00:01+08:00",
                                    "level": "info",
                                    "account": "t1",
                                    "message": "开始读取账号 t1 的 zone 列表",
                                },
                                {
                                    "ts": "2026-11-15T17:00:01+08:00",
                                    "level": "info",
                                    "account": "t2",
                                    "message": "开始读取账号 t2 的 zone 列表",
                                },
                            ],
                            can_cancel=True,
                        )
                        cross_state["sync"] = snapshot
                        body = snapshot
                    elif phase == "partial":
                        target_accounts = payload.get("accounts") or ["t1", "t2"]
                        if target_accounts == ["t2"]:
                            cross_state["phase"] = "retry_poll"
                            body = cross_snapshot(
                                "zs-0002",
                                "running",
                                stale_only=False,
                                accounts=[cross_sync_account("t2", "syncing")],
                                events=[
                                    {
                                        "ts": "2026-11-15T17:00:05+08:00",
                                        "level": "info",
                                        "account": "",
                                        "message": "同步任务已创建，目标 1 个账号",
                                    },
                                    {
                                        "ts": "2026-11-15T17:00:06+08:00",
                                        "level": "info",
                                        "account": "t2",
                                        "message": "开始读取账号 t2 的 zone 列表",
                                    },
                                ],
                                can_cancel=True,
                            )
                            cross_state["sync"] = body
                        else:
                            cross_state["phase"] = "cancel_poll"
                            body = cross_snapshot(
                                "zs-0003",
                                "running",
                                stale_only=False,
                                accounts=[
                                    cross_sync_account("t1", "syncing"),
                                    cross_sync_account("t2", "syncing"),
                                ],
                                events=[
                                    {
                                        "ts": "2026-11-15T17:00:09+08:00",
                                        "level": "info",
                                        "account": "",
                                        "message": "同步任务已创建，目标 2 个账号",
                                    },
                                    {
                                        "ts": "2026-11-15T17:00:10+08:00",
                                        "level": "info",
                                        "account": "t1",
                                        "message": "开始读取账号 t1 的 zone 列表",
                                    },
                                    {
                                        "ts": "2026-11-15T17:00:10+08:00",
                                        "level": "info",
                                        "account": "t2",
                                        "message": "开始读取账号 t2 的 zone 列表",
                                    },
                                ],
                                can_cancel=True,
                            )
                            cross_state["sync"] = body
                    else:
                        cross_state["phase"] = "final_poll"
                        body = cross_snapshot(
                            "zs-0004",
                            "running",
                            stale_only=False,
                            accounts=[
                                cross_sync_account("t1", "syncing"),
                                cross_sync_account("t2", "syncing"),
                            ],
                            events=[
                                {
                                    "ts": "2026-11-15T17:00:12+08:00",
                                    "level": "info",
                                    "account": "",
                                    "message": "同步任务已创建，目标 2 个账号",
                                },
                                {
                                    "ts": "2026-11-15T17:00:13+08:00",
                                    "level": "info",
                                    "account": "t1",
                                    "message": "开始读取账号 t1 的 zone 列表",
                                },
                                {
                                    "ts": "2026-11-15T17:00:13+08:00",
                                    "level": "info",
                                    "account": "t2",
                                    "message": "开始读取账号 t2 的 zone 列表",
                                },
                            ],
                            can_cancel=True,
                        )
                        cross_state["sync"] = body
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(body),
                    )
                    return
                if path.endswith("/api/v1/zones") and method == "GET":
                    account_name = query.get("account", ["t1"])[0]
                    zones = cross_state["zones"].get(account_name, [])
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "total": len(zones),
                                "page": 1,
                                "per_page": 200,
                                "items": zones,
                                "account": account_name,
                            }
                        ),
                    )
                    return
                if path.endswith("/api/v1/zones/activation-check") and method == "POST":
                    payload = json.loads(request.post_data or "{}")
                    cross_state["activation_payloads"].append(payload)
                    if cross_state["hold_activation"]:
                        cross_state["held_activation"].append(route)
                        return
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "account": payload.get("account"),
                                "zone": payload.get("zone"),
                                "triggered": True,
                            }
                        ),
                    )
                    return
                if path.endswith("/api/v1/zones/delete") and method == "POST":
                    payload = json.loads(request.post_data or "{}")
                    cross_state["delete_payloads"].append(payload)
                    if cross_state["hold_delete"]:
                        cross_state["held_delete"].append(route)
                        return
                    zone_name = str(payload.get("zone") or "")
                    zone_id = str(payload.get("zone_id") or "")
                    account_name = str(payload.get("account") or "")
                    if zone_name in cross_state["delete_conflict"]:
                        route.fulfill(
                            status=409,
                            content_type="application/json",
                            body=json.dumps(
                                {"detail": "域名信息已变化，请刷新列表后重试"}
                            ),
                        )
                        return
                    if zone_name in cross_state["delete_fail"]:
                        route.fulfill(
                            status=502,
                            content_type="application/json",
                            body=json.dumps({"detail": "模拟移除失败"}),
                        )
                        return
                    cross_remove_zone(account_name, zone_id, zone_name)
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "account": account_name,
                                "zone": zone_name,
                                "zone_id": zone_id,
                                "deleted": True,
                            }
                        ),
                    )
                    return
                route.fallback()

            cross_errors: list[str] = []
            cross_page = browser.new_page(viewport={"width": 1440, "height": 1000})
            cross_page.on(
                "pageerror", lambda exc: cross_errors.append(f"cross pageerror: {exc}")
            )
            cross_page.route("**/api/v1/**", api)
            cross_page.route("**/api/v1/**", cross_api)
            cross_page.goto(base + "/zones", wait_until="networkidle")
            cross_page.wait_for_selector("[data-zone-directory-sync-panel]", timeout=10_000)
            cross_page.wait_for_function(
                "document.querySelector('[data-zone-directory-sync-panel]')?.getAttribute('data-sync-status') === 'running'",
                timeout=10_000,
            )
            if cross_state["sync_posts"][0] != {"accounts": [], "stale_only": True}:
                raise AssertionError(f"目录页自动同步请求异常: {cross_state['sync_posts']}")
            initial_rows = cross_page.locator("[data-zone-row]").count()
            if initial_rows != 2:
                raise AssertionError(f"同步中应先展示缓存行，实际 {initial_rows}")
            sync_panel = cross_page.locator("[data-zone-directory-sync-panel]")
            if (
                sync_panel.locator('[data-sync-slot="active"]').count() != 2
                or sync_panel.locator("[data-directory-sync-account]").count() != 2
                or "并发 4" not in sync_panel.inner_text()
                or "已完成 0/2 个账号" not in sync_panel.inner_text()
                or "第 1 次重试，等待 1 秒" not in sync_panel.inner_text()
                or sync_panel.get_by_role("button", name="重试失败账号（1）", exact=True).count() != 0
            ):
                raise AssertionError(f"同步运行中面板内容异常: {sync_panel.inner_text()[:400]}")
            progress_text = sync_panel.locator('[role="progressbar"]').get_attribute(
                "aria-valuetext"
            )
            if progress_text != "已完成 0/2 个账号":
                raise AssertionError(f"同步进度 aria-valuetext 异常: {progress_text}")
            if sync_panel.locator("[data-directory-sync-log] li").count() < 3:
                raise AssertionError("同步运行中缺少事件日志")
            slot_labels = sync_panel.locator(
                '[data-sync-slot="active"]'
            ).evaluate_all("(els) => els.map((el) => el.getAttribute('aria-label'))")
            if sorted(slot_labels) != ["t1", "t2"]:
                raise AssertionError(f"并发槽位账号标签异常: {slot_labels}")

            # 轮询返回部分失败：保留旧数据，展示失败与重试入口。
            cross_page.wait_for_function(
                "document.querySelector('[data-zone-directory-sync-panel]')?.getAttribute('data-sync-status') === 'partial'",
                timeout=10_000,
            )
            if "部分账号失败" not in sync_panel.inner_text():
                raise AssertionError("部分失败摘要缺失")
            if (
                sync_panel.locator('[data-directory-sync-account="t1"][data-directory-sync-state="done"]').count()
                != 1
                or sync_panel.locator('[data-directory-sync-account="t2"][data-directory-sync-state="error"]').count()
                != 1
                or "模拟读取失败" not in sync_panel.inner_text()
            ):
                raise AssertionError(f"部分失败账号明细异常: {sync_panel.inner_text()[:500]}")
            retry_button = sync_panel.get_by_role(
                "button", name="重试失败账号（1）", exact=True
            )
            if not retry_button.is_visible():
                raise AssertionError("部分失败缺少重试失败账号按钮")
            cross_page.wait_for_function(
                f"document.querySelectorAll('[data-zone-row]').length === {len(cross_t1)}",
                timeout=10_000,
            )
            if sync_panel.locator("[data-directory-sync-log] li").count() < 7:
                raise AssertionError("同步日志未保留重试与失败事件")
            progress_text = sync_panel.locator('[role="progressbar"]').get_attribute(
                "aria-valuetext"
            )
            if progress_text != "已完成 2/2 个账号":
                raise AssertionError(f"部分失败进度计数异常: {progress_text}")

            # 重试失败账号：只提交 t2，成功后自动收起详情。
            retry_button.click()
            cross_page.wait_for_function(
                "document.querySelector('[data-zone-directory-sync-panel]')?.getAttribute('data-sync-status') === 'done'",
                timeout=10_000,
            )
            if cross_state["sync_posts"][-1] != {
                "accounts": ["t2"],
                "stale_only": False,
            }:
                raise AssertionError(f"重试失败账号请求范围异常: {cross_state['sync_posts'][-1]}")
            if "同步完成" not in sync_panel.inner_text():
                raise AssertionError("同步完成摘要缺失")
            if sync_panel.locator("[data-directory-sync-toggle]").get_attribute("aria-expanded") != "false":
                raise AssertionError("全部成功后同步详情应自动收起")
            cross_page.wait_for_function(
                f"document.querySelectorAll('[data-zone-row]').length === {min(50, len(cross_t1) + len(cross_t2))}",
                timeout=10_000,
            )
            if sync_panel.locator("[data-directory-sync-toggle]").get_attribute("aria-expanded") != "false":
                raise AssertionError("同步完成后详情应保持收起")
            if cross_page.locator(".zones-table tbody tr").count() != 50:
                raise AssertionError("全部账号范围默认每页应显示 50 条")
            pagination_text = cross_page.locator(".zones-pagination").inner_text()
            if "第 1–50 条，共 62 条" not in pagination_text or "1 / 2" not in pagination_text:
                raise AssertionError(f"目录分页信息异常: {pagination_text}")
            if "账号" not in cross_page.locator(".zones-table thead").inner_text():
                raise AssertionError("全部账号目录缺少账号列")

            # 跨页选择、复制 NS 与导出所选。
            cross_page.context.grant_permissions(["clipboard-read", "clipboard-write"])
            cross_page.locator(
                '[data-zone-row="alpha.example.com"][data-zone-account="t1"] .check-cell input'
            ).check()
            cross_page.locator(".zones-pagination").get_by_role(
                "button", name="下一页", exact=True
            ).click()
            cross_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 12",
                timeout=5_000,
            )
            if "2 / 2" not in cross_page.locator(".zones-pagination").inner_text():
                raise AssertionError("分页下一页未切换页码")
            cross_page.locator(
                '[data-zone-row="t2-fill-20.example.net"] .check-cell input'
            ).check()
            if "已选 2 个域名（跨 2 个账号）" not in cross_page.locator(
                ".zones-bulk-bar"
            ).inner_text():
                raise AssertionError("跨页选择计数异常")
            cross_page.locator(".zones-pagination").get_by_role(
                "button", name="上一页", exact=True
            ).click()
            cross_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 50",
                timeout=5_000,
            )
            if not cross_page.locator(
                '[data-zone-row="alpha.example.com"][data-zone-account="t1"] .check-cell input'
            ).is_checked():
                raise AssertionError("返回上一页后跨页选择未保留")
            cross_page.locator(".zones-bulk-bar").get_by_role(
                "button", name="复制 NS", exact=True
            ).click()
            cross_page.wait_for_function(
                "document.querySelector('.toast')?.textContent.includes('已复制 2 个域名的 NS')",
                timeout=10_000,
            )
            copied_cross = cross_page.evaluate("navigator.clipboard.readText()")
            if (
                "t1/alpha.example.com: ns1.alpha.example.com ns2.alpha.example.com"
                not in copied_cross
                or "t2/t2-fill-20.example.net:" not in copied_cross
            ):
                raise AssertionError(f"跨账号复制 NS 内容异常: {copied_cross!r}")
            cross_selected_split = cross_page.locator(
                '.zones-bulk-bar [data-split-button="zones-export-selected"]'
            )
            cross_selected_split.locator(".split-button-toggle").click()
            cross_selected_split.locator(
                '[data-split-item="offline-selected"]'
            ).wait_for(timeout=5_000)
            with cross_page.expect_download() as cross_download:
                cross_selected_split.locator(
                    '[data-split-item="offline-selected"]'
                ).click()
            selected_download = cross_download.value
            if not selected_download.suggested_filename.startswith(
                "zones_detail_offline_selected_"
            ):
                raise AssertionError(
                    f"跨账号离线导出所选文件名异常: {selected_download.suggested_filename}"
                )
            with open(selected_download.path(), "r", encoding="utf-8-sig") as handle:
                selected_rows = list(csv.DictReader(io.StringIO(handle.read())))
            if (
                len(selected_rows) != 2
                or list(selected_rows[0].keys()) != DETAIL_CSV_FIELDNAMES
                or selected_rows[0]["account"] != "t1"
                or selected_rows[0]["name"] != "alpha.example.com"
                or selected_rows[0]["zone_id"] != "za1"
                or selected_rows[1]["account"] != "t2"
                or selected_rows[1]["name"] != "t2-fill-20.example.net"
                or selected_rows[0]["source"] != "offline_cache"
                or any(not row["synced_at"] for row in selected_rows)
            ):
                raise AssertionError(f"跨账号离线导出所选 CSV 异常: {selected_rows}")
            cross_page.locator(".zones-bulk-bar").get_by_role(
                "button", name="清除", exact=True
            ).click()

            # 全部账号目录离线详细 CSV：响应头缺失账号提示。
            cross_state["csv_forced_meta"] = {"covered": 2, "missing": 1, "stale": 1}
            header_split = cross_page.locator(
                '.page-actions [data-split-button="zones-export-all"]'
            )
            header_split.locator(".split-button-toggle").click()
            header_split.locator(
                '[data-split-item="offline-all"]'
            ).wait_for(timeout=5_000)
            with cross_page.expect_download() as all_download:
                header_split.locator('[data-split-item="offline-all"]').click()
            all_csv_download = all_download.value
            if not all_csv_download.suggested_filename.startswith(
                "zones_detail_offline_all_"
            ):
                raise AssertionError(
                    f"全部账号离线导出文件名异常: {all_csv_download.suggested_filename}"
                )
            cross_page.wait_for_function(
                "document.querySelector('.toast')?.textContent.includes('1 个账号未同步')",
                timeout=10_000,
            )
            with open(all_csv_download.path(), "r", encoding="utf-8-sig") as handle:
                all_rows = list(csv.DictReader(io.StringIO(handle.read())))
            if (
                len(all_rows) == 0
                or list(all_rows[0].keys()) != DETAIL_CSV_FIELDNAMES
                or all_rows[0]["source"] != "offline_cache"
                or all_rows[0]["email_routing_error"] != OFFLINE_EMAIL_NOTE
            ):
                raise AssertionError(f"全部账号离线导出内容异常: {all_rows[:1]}")
            cross_state["csv_forced_meta"] = None

            # 批量催激活：5 个目标跨账号路由，最多 4 并发。
            activation_targets = [
                ("t1", "beta.example.com"),
                ("t1", "zeta.example.com"),
                ("t2", "delta.example.net"),
                ("t2", "epsilon.example.net"),
                ("t2", "gamma.example.net"),
            ]
            for account_name, zone_name in activation_targets:
                cross_page.locator(
                    f'[data-zone-row="{zone_name}"][data-zone-account="{account_name}"] .check-cell input'
                ).check()
            cross_state["activation_payloads"].clear()
            cross_state["hold_activation"] = True
            cross_page.locator(".zones-bulk-bar").get_by_role(
                "button", name="批量催激活（5）", exact=True
            ).click()
            deadline = time.time() + 5
            while len(cross_state["held_activation"]) < 4 and time.time() < deadline:
                cross_page.wait_for_timeout(30)
            if len(cross_state["held_activation"]) != 4:
                raise AssertionError(
                    f"批量催激活未限制 4 并发: {len(cross_state['held_activation'])}"
                )
            held_activation_routes = list(cross_state["held_activation"])
            cross_state["held_activation"] = []
            cross_state["hold_activation"] = False
            for held in held_activation_routes:
                held.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(
                        {"account": "x", "zone": "x", "triggered": True}
                    ),
                )
            cross_page.wait_for_function(
                "document.querySelector('.toast')?.textContent.includes('已催激活 5 个域名')",
                timeout=10_000,
            )
            payload_pairs = {
                (row["account"], row["zone"])
                for row in cross_state["activation_payloads"]
            }
            if payload_pairs != set(activation_targets):
                raise AssertionError(f"跨账号催激活路由异常: {payload_pairs}")
            if cross_page.locator(".zones-bulk-bar").get_by_role(
                "button", name="清除", exact=True
            ).count():
                cross_page.locator(".zones-bulk-bar").get_by_role(
                    "button", name="清除", exact=True
                ).click()

            # 跨账号移除：并发 4、成功淡出、502/409 保留并重试。
            remove_targets = [
                ("t1", "alpha.example.com"),
                ("t1", "beta.example.com"),
                ("t2", "gamma.example.net"),
                ("t2", "delta.example.net"),
                ("t2", "epsilon.example.net"),
            ]
            for account_name, zone_name in remove_targets:
                cross_page.locator(
                    f'[data-zone-row="{zone_name}"][data-zone-account="{account_name}"] .check-cell input'
                ).check()
            if "已选 5 个域名（跨 2 个账号）" not in cross_page.locator(
                ".zones-bulk-bar"
            ).inner_text():
                raise AssertionError("跨账号移除选择计数异常")
            cross_page.locator(".zones-bulk-bar").get_by_role(
                "button", name="移除域名", exact=True
            ).click()
            cross_modal = cross_page.locator(".remove-zones-modal")
            cross_modal.wait_for(timeout=10_000)
            cross_modal_text = cross_modal.inner_text()
            if (
                "跨账号移除域名" not in cross_modal_text
                or "跨 2 个账号、共 5 个域名" not in cross_modal_text
                or "alpha.example.com" not in cross_modal_text
                or "gamma.example.net" not in cross_modal_text
                or "最多同时移除 4 个域名" not in cross_modal_text
            ):
                raise AssertionError(f"跨账号移除确认弹窗异常: {cross_modal_text[:400]}")
            cross_state["hold_delete"] = True
            cross_modal.get_by_role("button", name="移除 5 个域名", exact=True).click()
            deadline = time.time() + 5
            while len(cross_state["held_delete"]) < 4 and time.time() < deadline:
                cross_page.wait_for_timeout(30)
            if len(cross_state["held_delete"]) != 4:
                raise AssertionError(
                    f"跨账号移除未限制 4 并发: {len(cross_state['held_delete'])}"
                )
            live_cross = cross_modal.locator("[data-remove-live]")
            if (
                live_cross.get_attribute("data-remove-concurrency") != "4"
                or live_cross.get_attribute("data-remove-active") != "4"
                or live_cross.locator('[data-remove-slot="active"]').count() != 4
            ):
                raise AssertionError("跨账号移除并发槽位异常")
            held_delete_routes = list(cross_state["held_delete"])
            cross_state["held_delete"] = []
            cross_state["hold_delete"] = False
            for held in held_delete_routes:
                payload = json.loads(held.request.post_data or "{}")
                zone_id = str(payload.get("zone_id") or "")
                account_name = str(payload.get("account") or "")
                zone_name = str(payload.get("zone") or "")
                if zone_id in {"za1", "zb1", "zb4"}:
                    cross_remove_zone(account_name, zone_id, zone_name)
                    held.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "account": account_name,
                                "zone": zone_name,
                                "zone_id": zone_id,
                                "deleted": True,
                            }
                        ),
                    )
                elif zone_id == "za2":
                    held.fulfill(
                        status=502,
                        content_type="application/json",
                        body=json.dumps({"detail": "模拟移除失败"}),
                    )
                else:
                    held.fulfill(
                        status=409,
                        content_type="application/json",
                        body=json.dumps(
                            {"detail": "域名信息已变化，请刷新列表后重试"}
                        ),
                    )
            cross_page.wait_for_selector(
                ".remove-zones-result.is-warning", timeout=10_000
            )
            cross_result_text = cross_modal.inner_text()
            if (
                "已移除 3 个，2 个失败" not in cross_result_text
                or "模拟移除失败" not in cross_result_text
                or "域名信息已变化，请刷新列表后重试" not in cross_result_text
            ):
                raise AssertionError(f"跨账号移除部分失败结果异常: {cross_result_text[:500]}")
            cross_page.wait_for_function(
                "document.querySelector('[data-zone-row=\"gamma.example.net\"]') === null",
                timeout=3_000,
            )
            delete_zone_ids = {row.get("zone_id") for row in cross_state["delete_payloads"]}
            if delete_zone_ids != {"za1", "za2", "zb1", "zb2", "zb4"}:
                raise AssertionError(f"移除请求 zone_id 异常: {delete_zone_ids}")
            cross_state["delete_fail"].clear()
            cross_state["delete_conflict"].clear()
            cross_modal.get_by_role("button", name="重试失败项（2）", exact=True).click()
            cross_page.wait_for_selector(
                ".remove-zones-result.is-done", timeout=10_000
            )
            if "已移除 5 个域名" not in cross_modal.inner_text():
                raise AssertionError("跨账号移除重试后汇总异常")
            cross_modal.get_by_role("button", name="完成", exact=True).click()
            cross_page.wait_for_selector(
                ".remove-zones-modal", state="detached", timeout=5_000
            )
            cross_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 50",
                timeout=10_000,
            )
            if cross_page.locator(".zones-bulk-bar").count() != 0:
                raise AssertionError("跨账号移除完成后应清空选择")

            # 取消同步与重新同步。
            sync_panel.get_by_role("button", name="同步全部", exact=True).click()
            cross_page.wait_for_function(
                "document.querySelector('[data-zone-directory-sync-panel]')?.getAttribute('data-sync-status') === 'running'",
                timeout=10_000,
            )
            if cross_state["sync_posts"][-1] != {
                "accounts": [],
                "stale_only": False,
            }:
                raise AssertionError(f"手动同步全部请求异常: {cross_state['sync_posts'][-1]}")
            # 顶栏选择器在同步中展示简短状态。
            cross_page.locator("[data-zone-picker]").click()
            cross_page.wait_for_selector("[data-zone-menu]", timeout=10_000)
            if cross_page.locator('[data-resource-sync-status="active"]').count() != 1:
                raise AssertionError("顶栏域名选择器缺少同步中简短状态")
            cross_page.keyboard.press("Escape")
            cross_page.wait_for_selector(
                "[data-zone-menu]", state="detached", timeout=5_000
            )
            sync_panel = cross_page.locator("[data-zone-directory-sync-panel]")
            sync_panel.get_by_role("button", name="取消同步", exact=True).click()
            cross_page.wait_for_function(
                "document.querySelector('[data-zone-directory-sync-panel]')?.getAttribute('data-sync-status') === 'cancelled'",
                timeout=10_000,
            )
            if cross_state["cancel_posts"] < 1:
                raise AssertionError("取消同步接口未调用")
            if "已取消" not in sync_panel.inner_text():
                raise AssertionError("取消同步后摘要异常")
            sync_panel.get_by_role(
                "button", name="重新同步全部", exact=True
            ).click()
            cross_page.wait_for_function(
                "document.querySelector('[data-zone-directory-sync-panel]')?.getAttribute('data-sync-status') === 'done'",
                timeout=10_000,
            )
            if cross_state["sync_posts"][-1] != {
                "accounts": [],
                "stale_only": False,
            }:
                raise AssertionError(f"取消后重新同步请求异常: {cross_state['sync_posts'][-1]}")

            # 顶栏跨账号选择器：全部账号标签、搜索账号与域名、选择后切换账号与域名。
            cross_page.locator("[data-zone-picker]").click()
            cross_page.wait_for_selector("[data-zone-menu]", timeout=10_000)
            if cross_page.locator('[data-zone-tab="all"]').get_attribute("aria-selected") != "true":
                raise AssertionError("未选账号时域名选择器应默认展示全部账号")
            search_input = cross_page.locator("[data-zone-menu] input")
            search_input.fill("t1")
            cross_page.wait_for_function(
                "document.querySelectorAll('[data-zone-menu] [data-resource-kind=\"zone\"]').length > 0",
                timeout=5_000,
            )
            if "t1" not in cross_page.locator("[data-zone-menu]").inner_text():
                raise AssertionError("全部账号域名选项缺少账号标签")
            search_input.fill("t2-fill-05")
            target_t2_option = cross_page.locator(
                '[data-zone-menu] [data-resource-kind="zone"]',
                has_text="t2-fill-05.example.net",
            ).first
            target_t2_option.wait_for(timeout=5_000)
            target_t2_option.click()
            cross_page.wait_for_function(
                "document.querySelector('[data-account-picker]')?.textContent?.includes('t2') && document.querySelector('[data-zone-picker]')?.textContent?.includes('t2-fill-05.example.net')",
                timeout=10_000,
            )
            cross_page.wait_for_selector("[data-zone-menu]", state="detached", timeout=5_000)
            cross_page.locator("[data-zone-picker]").click()
            cross_page.wait_for_selector("[data-zone-menu]", timeout=10_000)
            if (
                cross_page.locator('[data-zone-tab="current"]').count() != 1
                or cross_page.locator('[data-zone-tab="current"]').get_attribute("aria-selected") != "true"
            ):
                raise AssertionError("已选账号时域名选择器应默认当前账号标签")
            cross_page.locator('[data-zone-tab="all"]').click()
            cross_page.wait_for_function(
                "document.querySelectorAll('[data-zone-menu] [data-resource-kind=\"zone\"]').length > 0",
                timeout=5_000,
            )
            cross_page.keyboard.press("Escape")
            cross_page.wait_for_selector("[data-zone-menu]", state="detached", timeout=5_000)
            cross_page.locator(".zones-account select").select_option("__all__")
            cross_page.wait_for_function(
                "document.querySelector('.zones-account select')?.value === '__all__'",
                timeout=5_000,
            )

            # 响应式、同步面板可访问性与减少动效。
            sync_panel = cross_page.locator("[data-zone-directory-sync-panel]")
            if sync_panel.locator("[data-directory-sync-toggle]").get_attribute("aria-expanded") != "true":
                sync_panel.locator("[data-directory-sync-toggle]").click()
            cross_page.wait_for_selector("[data-directory-sync-log]", timeout=5_000)
            if sync_panel.locator('[role="progressbar"]').count() != 1:
                raise AssertionError("同步面板缺少进度条角色")
            if sync_panel.locator('[data-sync-slot]').count() != 4:
                raise AssertionError("同步面板槽位数量应固定为 4")
            if sync_panel.locator('[data-directory-sync-log]').get_attribute("aria-label") != "同步日志":
                raise AssertionError("同步日志缺少可访问名称")
            for width in (1024, 768, 390):
                cross_page.set_viewport_size({"width": width, "height": 900})
                cross_page.wait_for_timeout(150)
                overflow = cross_page.evaluate(
                    "document.documentElement.scrollWidth - window.innerWidth"
                )
                if overflow > 1:
                    raise AssertionError(f"跨账号目录 {width} 出现页面横滚 {overflow}px")
                if width == 390:
                    if not cross_page.locator(".zone-card").first.is_visible():
                        raise AssertionError("390 跨账号目录未切换为卡片视图")
                    if cross_page.locator(".zones-table-wrap").is_visible():
                        raise AssertionError("390 跨账号目录不应显示桌面表格")
                    table_wrap = sync_panel.locator(".zone-directory-sync-table-wrap")
                    if table_wrap.count() == 0:
                        raise AssertionError("390 同步面板缺少账号明细容器")
                    wrap_metrics = table_wrap.evaluate(
                        "(el) => ({overflowX: getComputedStyle(el).overflowX, scroll: el.scrollWidth, client: el.clientWidth})"
                    )
                    if wrap_metrics["overflowX"] not in {"auto", "scroll"} or wrap_metrics["scroll"] < wrap_metrics["client"]:
                        raise AssertionError(f"390 同步面板表格未容器内横滚: {wrap_metrics}")
            cross_page.screenshot(
                path=os.path.join(shots, "zones_cross_account_390.png"),
                full_page=True,
            )
            cross_page.emulate_media(reduced_motion="reduce")
            hidden_motion = cross_page.evaluate(
                """() => {
                  const progress = document.querySelector('.zone-directory-sync-progress span');
                  const slot = document.querySelector('.remove-zones-slot');
                  return {
                    transition: progress ? getComputedStyle(progress).transitionDuration : '',
                    animation: slot ? getComputedStyle(slot).animationName : '',
                  };
                }"""
            )
            if hidden_motion["transition"] not in {"0s", "0s, 0s, 0s, 0s"} or hidden_motion["animation"] not in {"none", ""}:
                raise AssertionError(f"减少动效未关闭过渡/脉冲: {hidden_motion}")
            cross_page.set_viewport_size({"width": 1440, "height": 1000})
            cross_page.close()
            if cross_errors:
                errors.extend(cross_errors[:3])

            # 按清单勾选：匹配预览、无效/未命中原因、追加与先清空、清筛选与仅看已选、出错保留输入与 390 布局。
            match_errors: list[str] = []
            saved_match_zone_items = [dict(item) for item in ZONES["items"]]
            saved_match_zone_total = ZONES["total"]
            saved_match_directory_state = {
                "revision": directory_state["revision"],
                "sync": directory_state["sync"],
                "zone_map": {
                    key: [dict(zone) for zone in rows]
                    for key, rows in directory_state["zone_map"].items()
                },
                "account_state": json.loads(
                    json.dumps(directory_state["account_state"])
                ),
                "mode": directory_state["mode"],
            }
            saved_match_requests = list(directory_match_state["requests"])
            saved_match_mode = directory_match_state["mode"]
            saved_match_response = directory_match_state["response"]
            full_match_response = {
                "revision": saved_match_directory_state["revision"] + 1,
                "scope": "all",
                "account": "",
                "normalize": True,
                "accounts_total": 2,
                "accounts_cached_total": 1,
                "unsynced_accounts": ["t2"],
                "entries_total": 5,
                "account_entries_total": 1,
                "duplicate_total": 1,
                "invalid_total": 1,
                "invalid_items": [
                    {
                        "line": 2,
                        "raw": "not a domain",
                        "reason": "域名格式无效",
                    }
                ],
                "matched_entries_total": 2,
                "matched_total": 2,
                "items": [
                    {
                        "account": "t1",
                        "name": "beta.example.com",
                        "status": "pending",
                        "id": "zm2",
                        "name_servers": [],
                    },
                    {
                        "account": "t1",
                        "name": "delta.example.net",
                        "status": "moved",
                        "id": "zm4",
                        "name_servers": ["ns1.delta.example.net"],
                    },
                ],
                "missing": [
                    {
                        "account": "",
                        "zone": "missing.example.org",
                        "reason": "not_found",
                    },
                    {
                        "account": "t2",
                        "zone": "ghost.example.com",
                        "reason": "unknown_account",
                    },
                    {
                        "account": "t2",
                        "zone": "other.example.com",
                        "reason": "out_of_scope",
                    },
                    {
                        "account": "t1",
                        "zone": "unsynced.example.com",
                        "reason": "account_unsynced",
                    },
                ],
            }
            try:
                ZONES["items"] = [
                    {
                        "name": "alpha.example.com",
                        "status": "active",
                        "id": "zm1",
                        "name_servers": ["ns1.alpha.example.com"],
                    },
                    {
                        "name": "beta.example.com",
                        "status": "pending",
                        "id": "zm2",
                        "name_servers": [],
                    },
                    {
                        "name": "gamma.example.com",
                        "status": "active",
                        "id": "zm3",
                        "name_servers": ["ns1.gamma.example.com"],
                    },
                    {
                        "name": "delta.example.net",
                        "status": "moved",
                        "id": "zm4",
                        "name_servers": ["ns1.delta.example.net"],
                    },
                ]
                ZONES["total"] = len(ZONES["items"])
                directory_state["revision"] = (
                    saved_match_directory_state["revision"] + 1
                )
                directory_state["sync"] = None
                directory_state["zone_map"] = {}
                directory_state["account_state"] = {}
                directory_match_state["requests"].clear()
                directory_match_state["mode"] = "ok"
                directory_match_state["response"] = full_match_response

                match_page = browser.new_page(
                    viewport={"width": 1440, "height": 1000}
                )
                match_page.on(
                    "pageerror",
                    lambda exc: match_errors.append(f"match pageerror: {exc}"),
                )
                match_page.route("**/api/v1/**", api)
                match_page.goto(base + "/zones", wait_until="networkidle")
                match_page.wait_for_selector("[data-zones-page]", timeout=10_000)
                match_page.wait_for_function(
                    "document.querySelectorAll('[data-zone-row]').length === 4",
                    timeout=10_000,
                )
                if match_page.locator("[data-zone-list-select-trigger]").count() != 1:
                    raise AssertionError("域名管理页工具栏缺少“按清单勾选”入口")

                # 先在筛选状态下勾选 alpha，验证匹配不受筛选影响且应用后清除筛选。
                match_page.locator('[aria-label="过滤域名"]').fill("alpha")
                match_page.wait_for_function(
                    "document.querySelectorAll('[data-zone-row]').length === 1",
                    timeout=5_000,
                )
                match_page.locator(
                    '[data-zone-row="alpha.example.com"] .check-cell input'
                ).check()
                match_page.wait_for_selector(".zones-bulk-bar", timeout=5_000)
                if (
                    match_page.locator("[data-zones-selected-only]")
                    .get_attribute("aria-pressed")
                    != "false"
                ):
                    raise AssertionError("初始仅看已选应为关闭")

                match_page.locator("[data-zone-list-select-trigger]").click()
                match_dialog = match_page.locator("[data-zone-match-dialog]")
                match_dialog.wait_for(timeout=10_000)
                setup_text = match_dialog.inner_text()
                if (
                    "在全部账号（1 个）的完整目录缓存中匹配" not in setup_text
                    or "忽略当前搜索、状态筛选与分页" not in setup_text
                    or "不访问 Cloudflare" not in setup_text
                ):
                    raise AssertionError(f"按清单勾选设置说明异常: {setup_text[:500]}")
                match_page.wait_for_function(
                    "document.activeElement?.hasAttribute('data-zone-match-input') === true",
                    timeout=5_000,
                )
                if not match_dialog.locator(
                    "[data-zone-match-normalize]"
                ).is_checked():
                    raise AssertionError("按清单勾选默认应启用清理清单写法")

                # 空清单先提示且不发请求。
                match_dialog.locator("[data-zone-match-submit]").click()
                match_dialog.locator("[data-zone-match-error]").wait_for(
                    timeout=5_000
                )
                if (
                    "请提供域名清单"
                    not in match_dialog.locator("[data-zone-match-error]").inner_text()
                ):
                    raise AssertionError("空清单未展示提示")
                if directory_match_state["requests"]:
                    raise AssertionError("空清单不应调用匹配接口")

                # 文件导入填入文本与文件名。
                match_dialog.locator('input[type="file"]').set_input_files(
                    {
                        "name": "domains.txt",
                        "mimeType": "text/plain",
                        "buffer": b"beta.example.com\ndelta.example.net\n",
                    }
                )
                match_dialog.locator("[data-zone-match-file]").wait_for(
                    timeout=5_000
                )
                if (
                    "domains.txt"
                    not in match_dialog.locator("[data-zone-match-file]").inner_text()
                    or match_dialog.locator("[data-zone-match-input]").input_value()
                    != "beta.example.com\ndelta.example.net\n"
                ):
                    raise AssertionError("文件导入未填入清单内容或文件名")

                match_text = (
                    "beta.example.com\n"
                    "https://www.Delta.example.net/path\n"
                    "not a domain\n"
                    "beta.example.com\n"
                )
                match_input = match_dialog.locator("[data-zone-match-input]")
                match_input.fill(match_text)
                if match_dialog.locator("[data-zone-match-file]").count() != 0:
                    raise AssertionError("手工修改清单后应清除文件名提示")

                # 匹配失败保留输入与设置。
                directory_match_state["mode"] = "error"
                match_dialog.locator("[data-zone-match-submit]").click()
                match_dialog.locator("[data-zone-match-error]").wait_for(
                    timeout=5_000
                )
                error_text = match_dialog.locator(
                    "[data-zone-match-error]"
                ).inner_text()
                if (
                    "模拟匹配失败" not in error_text
                    or match_dialog.locator("[data-zone-match-result]").count() != 0
                    or match_input.input_value() != match_text
                ):
                    raise AssertionError("匹配失败未保留输入或未展示错误")

                # 成功结果：统计、未同步、无效行、未命中原因、命中明细与单选。
                directory_match_state["mode"] = "ok"
                match_dialog.locator("[data-zone-match-submit]").click()
                match_dialog.locator("[data-zone-match-result]").wait_for(
                    timeout=10_000
                )
                match_request = directory_match_state["requests"][-1]
                if match_request != {
                    "scope": "all",
                    "account": "",
                    "text": match_text,
                    "normalize": True,
                }:
                    raise AssertionError(f"按清单勾选请求载荷异常: {match_request}")
                result_text = match_dialog.inner_text()
                if (
                    "命中 2 条清单项，对应 2 个 zone" not in result_text
                    or "有效 5 条" not in result_text
                    or "未匹配 4 条" not in result_text
                    or "有 1 个账号尚未同步目录缓存" not in result_text
                    or "先清空当前选择（当前已选 1 个）" not in result_text
                ):
                    raise AssertionError(f"按清单勾选结果摘要异常: {result_text[:700]}")
                if (
                    match_dialog.locator("[data-zone-match-replace] input").is_checked()
                ):
                    raise AssertionError("先清空当前选择默认不应勾选")
                projected_text = match_dialog.locator(
                    "[data-zone-match-projected]"
                ).inner_text()
                if "勾选后共 3 个域名" not in projected_text:
                    raise AssertionError(f"追加后预计选择数异常: {projected_text}")
                apply_button = match_dialog.locator("[data-zone-match-apply]")
                if "勾选 2 个域名" not in apply_button.inner_text():
                    raise AssertionError("确认按钮未展示命中数量")
                match_page.wait_for_function(
                    "document.activeElement?.hasAttribute('data-zone-match-apply') === true",
                    timeout=5_000,
                )
                match_dialog.locator("[data-zone-match-invalid] summary").click()
                invalid_text = match_dialog.locator(
                    "[data-zone-match-invalid]"
                ).inner_text()
                if "第 2 行" not in invalid_text or "域名格式无效" not in invalid_text:
                    raise AssertionError(f"无效行明细异常: {invalid_text[:300]}")
                match_dialog.locator("[data-zone-match-missing] summary").click()
                missing_text = match_dialog.locator(
                    "[data-zone-match-missing]"
                ).inner_text()
                for label in (
                    "未找到该域名",
                    "账号未配置",
                    "账号不在当前范围",
                    "账号尚未同步",
                ):
                    if label not in missing_text:
                        raise AssertionError(f"未命中原因缺少 {label}: {missing_text[:400]}")
                match_dialog.locator("[data-zone-match-items] summary").click()
                items_text = match_dialog.locator("[data-zone-match-items]").inner_text()
                if (
                    "beta.example.com" not in items_text
                    or "delta.example.net" not in items_text
                    or "待激活" not in items_text
                    or "待迁移" not in items_text
                ):
                    raise AssertionError(f"命中明细异常: {items_text[:400]}")
                match_page.screenshot(
                    path=os.path.join(shots, "zones_list_match_result_1440.png")
                )

                match_dialog.locator("[data-zone-match-replace] input").check()
                if (
                    "勾选后共 2 个域名"
                    not in match_dialog.locator("[data-zone-match-projected]").inner_text()
                ):
                    raise AssertionError("先清空当前选择后预计选择数异常")
                match_dialog.locator("[data-zone-match-replace] input").uncheck()

                # 应用：追加勾选、清空搜索与状态筛选、进入仅看已选。
                apply_button.click()
                match_page.wait_for_selector(
                    "[data-zone-match-dialog]", state="detached", timeout=5_000
                )
                if match_page.locator('[aria-label="过滤域名"]').input_value() != "":
                    raise AssertionError("应用按清单勾选后未清空搜索")
                if match_page.locator('[aria-label="状态筛选"]').input_value() != "all":
                    raise AssertionError("应用按清单勾选后未恢复全部状态")
                match_page.wait_for_function(
                    "document.querySelectorAll('[data-zone-row]').length === 3",
                    timeout=5_000,
                )
                selected_names = match_page.locator("[data-zone-row]").evaluate_all(
                    "(els) => els.map((el) => el.getAttribute('data-zone-row'))"
                )
                if sorted(selected_names) != [
                    "alpha.example.com",
                    "beta.example.com",
                    "delta.example.net",
                ]:
                    raise AssertionError(f"按清单勾选后可见行异常: {selected_names}")
                if "已选 3 个域名" not in match_page.locator(
                    ".zones-bulk-bar"
                ).inner_text():
                    raise AssertionError("按清单勾选后批量条计数异常")
                selected_only = match_page.locator("[data-zones-selected-only]")
                if (
                    selected_only.get_attribute("aria-pressed") != "true"
                    or "仅看已选（3）" not in selected_only.inner_text()
                ):
                    raise AssertionError("应用后未进入仅看已选")

                # 退出仅看已选保留选择，重新进入仍只显示所选。
                selected_only.click()
                match_page.wait_for_function(
                    "document.querySelectorAll('[data-zone-row]').length === 4",
                    timeout=5_000,
                )
                if (
                    selected_only.get_attribute("aria-pressed") != "false"
                    or "已选 3 个域名"
                    not in match_page.locator(".zones-bulk-bar").inner_text()
                ):
                    raise AssertionError("退出仅看已选后选择未保留")
                selected_only.click()
                match_page.wait_for_function(
                    "document.querySelectorAll('[data-zone-row]').length === 3",
                    timeout=5_000,
                )
                match_page.screenshot(
                    path=os.path.join(shots, "zones_list_match_1440.png"),
                    full_page=True,
                )

                # 手动修改搜索清空选择并退出仅看已选。
                match_page.locator('[aria-label="过滤域名"]').fill("gamma")
                match_page.wait_for_function(
                    "document.querySelectorAll('[data-zone-row]').length === 1",
                    timeout=5_000,
                )
                if match_page.locator(".zones-bulk-bar").count() != 0:
                    raise AssertionError("修改搜索后未清空选择")
                if (
                    selected_only.get_attribute("aria-pressed") != "false"
                    or not selected_only.is_disabled()
                ):
                    raise AssertionError("清空选择后仅看已选未退出或仍可点击")
                match_page.locator('[aria-label="过滤域名"]').fill("")
                match_page.wait_for_function(
                    "document.querySelectorAll('[data-zone-row]').length === 4",
                    timeout=5_000,
                )

                # 单账号范围、关闭清理、无命中禁用确认、返回修改保留输入与 Esc 关闭。
                match_page.locator('[aria-label="账号范围"]').select_option("t1")
                match_page.wait_for_function(
                    "document.querySelectorAll('[data-zone-row]').length === 4",
                    timeout=5_000,
                )
                if match_page.locator(".zones-bulk-bar").count() != 0:
                    raise AssertionError("切换账号范围后应恢复该范围选择")
                match_page.locator("[data-zone-list-select-trigger]").click()
                match_dialog = match_page.locator("[data-zone-match-dialog]")
                match_dialog.wait_for(timeout=10_000)
                if "当前账号 t1" not in match_dialog.inner_text():
                    raise AssertionError("单账号范围弹窗未展示当前账号")
                match_dialog.locator("[data-zone-match-input]").fill(
                    "beta.example.com"
                )
                match_dialog.locator("[data-zone-match-normalize]").uncheck()
                directory_match_state["response"] = {
                    **full_match_response,
                    "scope": "account",
                    "account": "t1",
                    "accounts_total": 1,
                    "accounts_cached_total": 1,
                    "unsynced_accounts": [],
                    "entries_total": 1,
                    "account_entries_total": 0,
                    "duplicate_total": 0,
                    "invalid_total": 0,
                    "invalid_items": [],
                    "matched_entries_total": 0,
                    "matched_total": 0,
                    "items": [],
                    "missing": [
                        {
                            "account": "",
                            "zone": "beta.example.com",
                            "reason": "not_found",
                        }
                    ],
                }
                match_dialog.locator("[data-zone-match-submit]").click()
                match_dialog.locator("[data-zone-match-result]").wait_for(
                    timeout=10_000
                )
                scoped_request = directory_match_state["requests"][-1]
                if (
                    scoped_request.get("scope") != "account"
                    or scoped_request.get("account") != "t1"
                    or scoped_request.get("normalize") is not False
                ):
                    raise AssertionError(f"单账号/关闭清理请求载荷异常: {scoped_request}")
                if "没有可勾选的域名" not in match_dialog.inner_text():
                    raise AssertionError("无命中结果缺少空态提示")
                if not match_dialog.locator("[data-zone-match-apply]").is_disabled():
                    raise AssertionError("无命中时确认勾选按钮应禁用")
                match_dialog.locator("[data-zone-match-back]").click()
                match_dialog.locator("[data-zone-match-setup]").wait_for(
                    timeout=5_000
                )
                if (
                    match_dialog.locator("[data-zone-match-input]").input_value()
                    != "beta.example.com"
                    or match_dialog.locator("[data-zone-match-normalize]").is_checked()
                ):
                    raise AssertionError("返回修改未保留清单与清理设置")
                match_page.keyboard.press("Escape")
                match_page.wait_for_selector(
                    "[data-zone-match-dialog]", state="detached", timeout=5_000
                )

                # 390 窄屏：弹窗、底栏与内容不超出视口，页面无横向滚动。
                directory_match_state["response"] = full_match_response
                match_page.set_viewport_size({"width": 390, "height": 900})
                match_page.locator("[data-zone-list-select-trigger]").click()
                match_dialog = match_page.locator("[data-zone-match-dialog]")
                match_dialog.wait_for(timeout=10_000)
                match_dialog.locator("[data-zone-match-input]").fill(
                    "beta.example.com\ndelta.example.net"
                )
                match_dialog.locator("[data-zone-match-submit]").click()
                match_dialog.locator("[data-zone-match-result]").wait_for(
                    timeout=10_000
                )
                match_dialog.locator("[data-zone-match-items] summary").click()
                match_metrics = match_page.evaluate(
                    """() => {
                      const modal = document.querySelector('[data-zone-match-dialog]');
                      const body = modal?.querySelector('.modal-body');
                      const footer = modal?.querySelector('.modal-actions');
                      const box = modal ? modal.getBoundingClientRect() : null;
                      const buttons = footer ? Array.from(footer.querySelectorAll('button')) : [];
                      return {
                        pageOverflow: document.documentElement.scrollWidth - window.innerWidth,
                        modalOverflow: modal ? modal.scrollWidth - modal.clientWidth : 0,
                        bodyOverflowX: body ? getComputedStyle(body).overflowX : '',
                        modalWithin: box ? box.left >= -1 && box.right <= window.innerWidth + 1 : false,
                        buttonsVisible: buttons.length > 0 && buttons.every((button) => {
                          const rect = button.getBoundingClientRect();
                          return rect.width > 0 && rect.left >= -1 && rect.right <= window.innerWidth + 1;
                        }),
                      };
                    }"""
                )
                if (
                    match_metrics["pageOverflow"] > 1
                    or match_metrics["modalOverflow"] > 1
                    or not match_metrics["modalWithin"]
                    or match_metrics["bodyOverflowX"] not in {"auto", "scroll"}
                    or not match_metrics["buttonsVisible"]
                ):
                    raise AssertionError(f"390 按清单勾选弹窗布局异常: {match_metrics}")
                match_page.screenshot(
                    path=os.path.join(shots, "zones_list_match_390.png")
                )
                match_page.close()
            finally:
                ZONES["items"] = saved_match_zone_items
                ZONES["total"] = saved_match_zone_total
                directory_state.update(saved_match_directory_state)
                directory_match_state["requests"] = saved_match_requests
                directory_match_state["mode"] = saved_match_mode
                directory_match_state["response"] = saved_match_response
                if match_errors:
                    errors.extend(match_errors[:3])

            # 独立设置页、严格手动模式与所选域名刷新任务。
            refresh_section_errors: list[str] = []
            saved_zone_items = [dict(item) for item in ZONES["items"]]
            saved_zone_total = ZONES["total"]
            saved_directory_state = {
                "revision": directory_state["revision"],
                "sync": directory_state["sync"],
                "zone_map": {
                    key: [dict(zone) for zone in rows]
                    for key, rows in directory_state["zone_map"].items()
                },
                "account_state": json.loads(
                    json.dumps(directory_state["account_state"])
                ),
                "mode": directory_state["mode"],
            }
            saved_directory_settings = {
                key: zone_directory_settings[key]
                for key in (
                    "auto_sync_enabled",
                    "auto_sync_interval_minutes",
                    "updated_at",
                )
            }
            try:
                # 设置页：VS Code 式分类导航、搜索/筛选、即时保存、失败回滚重试与恢复默认。
                zone_directory_settings.update(
                    {
                        "auto_sync_enabled": False,
                        "auto_sync_interval_minutes": 60,
                        "updated_at": "",
                        "get_failures": 2,
                        "put_failures": 0,
                    }
                )
                zone_directory_settings["requests"].clear()
                settings_page = browser.new_page(
                    viewport={"width": 1440, "height": 1000}
                )
                settings_page.on(
                    "pageerror",
                    lambda exc, target=refresh_section_errors: target.append(
                        f"settings pageerror: {exc}"
                    ),
                )
                settings_page.route("**/api/v1/**", api)
                try:
                    settings_page.goto(base + "/settings", wait_until="networkidle")
                    settings_page.wait_for_selector(
                        "[data-settings-page]", timeout=10_000
                    )
                    settings_page.wait_for_selector(
                        "[data-settings-load-error]", timeout=10_000
                    )
                    if "模拟设置读取失败" not in settings_page.locator(
                        "[data-settings-load-error]"
                    ).inner_text():
                        raise AssertionError("设置读取失败文案缺失")
                    settings_page.locator("[data-settings-retry]").click()
                    settings_page.wait_for_selector(
                        "[data-auto-sync-toggle]", timeout=10_000
                    )
                    if settings_page.locator("[data-settings-nav]").count() != 1:
                        raise AssertionError("侧栏缺少设置入口")
                    if settings_page.locator(
                        '[data-settings-nav][aria-current="page"]'
                    ).count() != 1:
                        raise AssertionError("设置页侧栏入口未高亮")
                    if settings_page.locator("h1").inner_text() != "设置":
                        raise AssertionError("设置工作台标题应为“设置”")
                    if (
                        settings_page.locator("[data-save-directory-settings]").count()
                        != 0
                    ):
                        raise AssertionError("即时保存模式不应有整页保存按钮")
                    if (
                        settings_page.locator("[data-settings-category-nav]").count()
                        != 1
                    ):
                        raise AssertionError("缺少设置分类树")
                    if (
                        settings_page.locator(
                            '[data-settings-section-id="auto-sync"]'
                        ).get_attribute("aria-current")
                        != "true"
                    ):
                        raise AssertionError("默认选中分组应为“自动同步”")
                    if (
                        settings_page.locator("[data-settings-section]").get_attribute(
                            "data-settings-section"
                        )
                        != "auto-sync"
                    ):
                        raise AssertionError("右侧未展示默认分组")
                    if (
                        "域名目录"
                        not in settings_page.locator(
                            "[data-settings-category-nav]"
                        ).inner_text()
                        or "(2)" not in settings_page.locator(
                            "[data-settings-category-nav]"
                        ).inner_text()
                    ):
                        raise AssertionError("分类树缺少分类名称或计数")
                    if settings_page.locator(
                        "[data-auto-sync-toggle]"
                    ).is_checked():
                        raise AssertionError("自动拉取默认应关闭")
                    if (
                        settings_page.locator(
                            "[data-auto-sync-interval]"
                        ).input_value()
                        != "60"
                    ):
                        raise AssertionError("自动拉取间隔默认应为 60 分钟")
                    if (
                        settings_page.locator("[data-settings-mode]").get_attribute(
                            "data-settings-mode"
                        )
                        != "manual"
                    ):
                        raise AssertionError("默认模式应为手动模式")
                    settings_text = settings_page.locator(
                        "[data-zone-directory-settings]"
                    ).inner_text()
                    if (
                        "手动模式" not in settings_text
                        or "自动拉取已关闭" not in settings_text
                        or "严格手动" not in settings_text
                    ):
                        raise AssertionError(f"设置页默认说明异常: {settings_text[:300]}")
                    if (
                        not settings_page.locator("[data-settings-search]").is_visible()
                        or not settings_page.locator("[data-settings-filter]").is_visible()
                    ):
                        raise AssertionError("设置页缺少搜索或筛选入口")
                    if (
                        sum(
                            1
                            for method, _payload in zone_directory_settings[
                                "requests"
                            ]
                            if method == "PUT"
                        )
                        != 0
                    ):
                        raise AssertionError("默认状态不应产生保存请求")

                    # 搜索：匹配项扁平展示，分类树仅保留匹配分类并带计数；无结果隐藏导航并可恢复。
                    search_input = settings_page.locator("[data-settings-search]")
                    search_input.fill("分钟")
                    settings_page.wait_for_selector(
                        "[data-settings-search-results]", timeout=5_000
                    )
                    if (
                        settings_page.locator(
                            '[data-settings-search-results] [data-setting-row-id="interval"]'
                        ).count()
                        != 1
                        or settings_page.locator(
                            "[data-settings-search-results] [data-setting-row-id]"
                        ).count()
                        != 1
                    ):
                        raise AssertionError("搜索“分钟”应只展示间隔设置项")
                    if "找到 1 项 / 共 2 项" not in settings_page.locator(
                        "[data-settings-count]"
                    ).inner_text():
                        raise AssertionError("搜索结果计数文案异常")
                    nav_text = settings_page.locator(
                        "[data-settings-category-nav]"
                    ).inner_text()
                    if "域名目录" not in nav_text or "(1)" not in nav_text:
                        raise AssertionError(f"搜索结果分类计数异常: {nav_text}")
                    if (
                        settings_page.locator(
                            '[data-settings-search-results] [data-setting-row-id="interval"]'
                        ).get_attribute("data-setting-row-id")
                        != "interval"
                    ):
                        raise AssertionError("搜索匹配设置项标识异常")
                    search_input.fill("zzzznotfound")
                    settings_page.wait_for_selector(
                        '[data-settings-empty="no-results"]', timeout=5_000
                    )
                    if "未找到匹配的设置" not in settings_page.locator(
                        '[data-settings-empty="no-results"]'
                    ).inner_text():
                        raise AssertionError("搜索无结果提示异常")
                    if settings_page.locator(
                        "[data-settings-category-nav]"
                    ).is_visible():
                        raise AssertionError("搜索无结果时应隐藏分类导航")
                    settings_page.locator("[data-settings-empty-action]").click()
                    settings_page.wait_for_selector(
                        '[data-settings-section="auto-sync"]', timeout=5_000
                    )
                    if search_input.input_value() != "":
                        raise AssertionError("清除无结果状态后搜索输入未清空")

                    # 筛选浮层：仅已修改（默认 0 项）显示空态，可关闭与恢复。
                    settings_page.locator("[data-settings-filter]").click()
                    settings_page.wait_for_selector(
                        "[data-settings-filter-modified]", timeout=5_000
                    )
                    filter_checkbox = settings_page.locator(
                        "[data-settings-filter-modified]"
                    )
                    if filter_checkbox.is_checked():
                        raise AssertionError("仅已修改筛选默认应未选中")
                    filter_checkbox.check()
                    settings_page.wait_for_selector(
                        '[data-settings-empty="no-modified"]', timeout=5_000
                    )
                    if "没有已修改的设置" not in settings_page.locator(
                        '[data-settings-empty="no-modified"]'
                    ).inner_text():
                        raise AssertionError("仅已修改空态文案异常")
                    if (
                        settings_page.locator("[data-settings-filter]").get_attribute(
                            "data-active"
                        )
                        != "true"
                    ):
                        raise AssertionError("筛选按钮未显示激活态")
                    settings_page.keyboard.press("Escape")
                    settings_page.wait_for_selector(
                        ".settings-filter-popover", state="detached", timeout=5_000
                    )
                    settings_page.locator("[data-settings-empty-action]").click()
                    settings_page.wait_for_selector(
                        '[data-settings-section="auto-sync"]', timeout=5_000
                    )
                    if (
                        settings_page.locator("[data-settings-filter]").get_attribute(
                            "data-active"
                        )
                        != "false"
                    ):
                        raise AssertionError("清除筛选后按钮仍为激活态")

                    # 即时保存：开关保存失败回滚并保留重试；重试成功后才记为已修改。
                    toggle_input = settings_page.locator("[data-auto-sync-toggle]")
                    puts_before = sum(
                        1
                        for method, _payload in zone_directory_settings[
                            "requests"
                        ]
                        if method == "PUT"
                    )
                    zone_directory_settings["put_failures"] = 1
                    toggle_input.click()
                    settings_page.wait_for_selector(
                        "[data-settings-save-error]", timeout=10_000
                    )
                    if "模拟设置保存失败" not in settings_page.locator(
                        "[data-settings-save-error]"
                    ).inner_text():
                        raise AssertionError("开关保存失败提示未展示服务端 detail")
                    if settings_page.locator(
                        "[data-auto-sync-toggle]"
                    ).is_checked():
                        raise AssertionError("开关保存失败后应回滚为关闭")
                    if zone_directory_settings["auto_sync_enabled"]:
                        raise AssertionError("保存失败不应写入服务端")
                    failed_puts = [
                        payload
                        for method, payload in zone_directory_settings["requests"]
                        if method == "PUT"
                    ]
                    if (
                        len(failed_puts) != puts_before + 1
                        or failed_puts[-1]
                        != {
                            "auto_sync_enabled": True,
                            "auto_sync_interval_minutes": 60,
                        }
                    ):
                        raise AssertionError(f"开关保存请求异常: {failed_puts}")
                    if settings_page.locator('[data-setting-reset="enabled"]').count() != 0:
                        raise AssertionError("保存失败回滚后不应出现恢复默认按钮")

                    # 失败项尚未重试时保存另一项成功；重试失败项必须按当前确认值合并，不能覆盖已保存的另一项。
                    interval_input = settings_page.locator(
                        "[data-auto-sync-interval]"
                    )
                    interval_input.fill("50")
                    interval_input.press("Enter")
                    settings_page.wait_for_selector(
                        '[data-settings-saved]:has-text("50 分钟")',
                        timeout=10_000,
                    )
                    if (
                        zone_directory_settings["auto_sync_enabled"]
                        or zone_directory_settings["auto_sync_interval_minutes"] != 50
                    ):
                        raise AssertionError("失败项之外的另一项应可独立即时保存")
                    if (
                        settings_page.locator('[data-settings-save-error]').count()
                        != 1
                        or settings_page.locator(
                            '[data-settings-save-retry="enabled"]'
                        ).count()
                        != 1
                    ):
                        raise AssertionError("保存其他项不应清掉失败项的重试入口")
                    settings_page.locator('[data-settings-save-retry="enabled"]').click()
                    settings_page.wait_for_selector(
                        '[data-settings-saved]:has-text("自动拉取已开启")',
                        timeout=10_000,
                    )
                    settings_page.wait_for_selector(
                        '[data-settings-mode="auto"]', timeout=10_000
                    )
                    if not settings_page.locator(
                        "[data-auto-sync-toggle]"
                    ).is_checked():
                        raise AssertionError("重试保存成功后开关应为开启")
                    if (
                        not zone_directory_settings["auto_sync_enabled"]
                        or zone_directory_settings["auto_sync_interval_minutes"] != 50
                    ):
                        raise AssertionError("重试失败项覆盖了另一项已保存的间隔 50")
                    if interval_input.input_value() != "50":
                        raise AssertionError("重试失败项后另一项输入值应保持 50")
                    if (
                        settings_page.locator('[data-setting-reset="enabled"]').count()
                        != 1
                        or settings_page.locator('[data-setting-reset="interval"]').count()
                        != 1
                    ):
                        raise AssertionError("两项均已修改时应各有一个恢复默认按钮")
                    settings_page.locator('[data-setting-reset="interval"]').click()
                    settings_page.wait_for_selector(
                        '[data-settings-saved]:has-text("恢复默认：自动拉取间隔为 60 分钟")',
                        timeout=10_000,
                    )
                    if (
                        interval_input.input_value() != "60"
                        or zone_directory_settings["auto_sync_interval_minutes"] != 60
                        or not zone_directory_settings["auto_sync_enabled"]
                    ):
                        raise AssertionError("间隔恢复默认 60 不应影响已开启的开关")
                    if (
                        settings_page.locator('[data-setting-reset="interval"]').count()
                        != 0
                        or settings_page.locator("[data-setting-modified]").count() != 1
                    ):
                        raise AssertionError("间隔恢复默认后应移除该行已修改标记与按钮")

                    # 数字设置：输入非法时内联报错且不提交；有效值失焦/回车即时保存。
                    puts_before = sum(
                        1
                        for method, _payload in zone_directory_settings[
                            "requests"
                        ]
                        if method == "PUT"
                    )
                    interval_input.fill("4")
                    interval_input.press("Enter")
                    settings_page.wait_for_selector(
                        "[data-settings-field-error]", timeout=5_000
                    )
                    if "5~1440" not in settings_page.locator(
                        "[data-settings-field-error]"
                    ).inner_text():
                        raise AssertionError("间隔范围校验文案异常")
                    if interval_input.input_value() != "4":
                        raise AssertionError("校验失败后不应清空输入")
                    if (
                        sum(
                            1
                            for method, _payload in zone_directory_settings[
                                "requests"
                            ]
                            if method == "PUT"
                        )
                        != puts_before
                    ):
                        raise AssertionError("前端校验失败不应提交保存请求")
                    interval_input.fill("30")
                    interval_input.press("Enter")
                    settings_page.wait_for_selector(
                        '[data-settings-saved]:has-text("30 分钟")',
                        timeout=10_000,
                    )
                    if interval_input.input_value() != "30":
                        raise AssertionError("间隔保存成功后输入值异常")
                    if (
                        zone_directory_settings["auto_sync_interval_minutes"] != 30
                        or not zone_directory_settings["auto_sync_enabled"]
                    ):
                        raise AssertionError("间隔即时保存未写入服务端")
                    if settings_page.locator("[data-settings-field-error]").count() != 0:
                        raise AssertionError("保存成功后字段错误应清除")
                    if (
                        settings_page.locator("[data-setting-modified]").count() != 2
                    ):
                        raise AssertionError("开关与间隔修改后应显示两个已修改标记")
                    if (
                        settings_page.locator('[data-setting-reset="interval"]').count()
                        != 1
                    ):
                        raise AssertionError("已修改的间隔缺少恢复默认按钮")

                    # 仅已修改筛选展示两项；菜单内清除筛选恢复分组视图。
                    settings_page.locator("[data-settings-filter]").click()
                    settings_page.wait_for_selector(
                        "[data-settings-filter-modified]", timeout=5_000
                    )
                    settings_page.locator("[data-settings-filter-modified]").check()
                    settings_page.keyboard.press("Escape")
                    settings_page.wait_for_selector(
                        "[data-settings-search-results]", timeout=5_000
                    )
                    if (
                        settings_page.locator(
                            "[data-settings-search-results] [data-setting-row-id]"
                        ).count()
                        != 2
                    ):
                        raise AssertionError("仅已修改筛选应展示两个已修改设置项")
                    if "已修改 2 项 / 共 2 项" not in settings_page.locator(
                        "[data-settings-count]"
                    ).inner_text():
                        raise AssertionError("仅已修改筛选计数文案异常")
                    settings_page.locator("[data-settings-filter]").click()
                    settings_page.wait_for_selector(
                        "[data-settings-clear-filters]", timeout=5_000
                    )
                    settings_page.locator("[data-settings-clear-filters]").click()
                    settings_page.wait_for_selector(
                        '[data-settings-section="auto-sync"]', timeout=5_000
                    )

                    # 恢复默认：间隔恢复 60，开关保持开启；随后保存 45 并离开重进验证无草稿且即时生效持久化。
                    settings_page.locator('[data-setting-reset="interval"]').click()
                    settings_page.wait_for_selector(
                        '[data-settings-saved]:has-text("恢复默认：自动拉取间隔为 60 分钟")',
                        timeout=10_000,
                    )
                    if (
                        interval_input.input_value() != "60"
                        or zone_directory_settings["auto_sync_interval_minutes"] != 60
                    ):
                        raise AssertionError("间隔恢复默认失败")
                    if (
                        settings_page.locator('[data-setting-reset="interval"]').count()
                        != 0
                        or settings_page.locator("[data-setting-modified]").count() != 1
                    ):
                        raise AssertionError("间隔恢复默认后应移除已修改标记与按钮")
                    interval_input.fill("45")
                    interval_input.press("Enter")
                    settings_page.wait_for_selector(
                        '[data-settings-saved]:has-text("45 分钟")',
                        timeout=10_000,
                    )
                    if (
                        zone_directory_settings["auto_sync_interval_minutes"] != 45
                        or not zone_directory_settings["auto_sync_enabled"]
                    ):
                        raise AssertionError("间隔 45 保存未写入服务端")
                    settings_page.screenshot(
                        path=os.path.join(shots, "settings_zone_directory_1440.png")
                    )
                    settings_page.locator('[data-setting-reset="enabled"]').click()
                    settings_page.wait_for_selector(
                        '[data-settings-saved]:has-text("恢复默认：自动拉取已关闭")',
                        timeout=10_000,
                    )
                    settings_page.wait_for_selector(
                        '[data-settings-mode="manual"]', timeout=10_000
                    )
                    if (
                        settings_page.locator("[data-auto-sync-toggle]").is_checked()
                        or zone_directory_settings["auto_sync_enabled"]
                    ):
                        raise AssertionError("开关恢复默认后应关闭自动拉取")
                    if (
                        zone_directory_settings["auto_sync_interval_minutes"] != 45
                    ):
                        raise AssertionError("开关恢复默认不应改变已保存间隔")
                    settings_page.locator(".sidebar").get_by_role(
                        "link", name="DNS 记录"
                    ).click()
                    settings_page.wait_for_function(
                        "window.location.pathname === '/'", timeout=10_000
                    )
                    settings_page.wait_for_selector(
                        "[data-settings-page]", state="detached", timeout=5_000
                    )
                    settings_page.locator("[data-settings-nav]").click()
                    settings_page.wait_for_selector(
                        "[data-settings-page]", timeout=10_000
                    )
                    settings_page.wait_for_selector(
                        "[data-auto-sync-interval]", timeout=10_000
                    )
                    if (
                        settings_page.locator(
                            "[data-auto-sync-interval]"
                        ).input_value()
                        != "45"
                    ):
                        raise AssertionError("离开后应读取即时保存的间隔值 45")
                    if settings_page.locator("[data-settings-draft]").count() != 0:
                        raise AssertionError("即时保存模式不应出现未保存草稿提示")
                    if (
                        settings_page.locator("[data-settings-mode]").get_attribute(
                            "data-settings-mode"
                        )
                        != "manual"
                    ):
                        raise AssertionError("离开重进后应保持已保存的手动模式")
                    page_overflow = settings_page.evaluate(
                        "() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, sh: document.documentElement.scrollHeight, ch: document.documentElement.clientHeight})"
                    )
                    if (
                        page_overflow["sw"] > page_overflow["cw"] + 1
                        or page_overflow["sh"] > page_overflow["ch"] + 1
                    ):
                        raise AssertionError(f"设置工作台出现页面级滚动: {page_overflow}")
                finally:
                    settings_page.close()

                # 设置页窄屏：分类收为选择器，搜索/内容区无横向溢出，工作台高度不拉长页面。
                zone_directory_settings.update(
                    {
                        "auto_sync_enabled": True,
                        "auto_sync_interval_minutes": 45,
                        "updated_at": "2026-12-25T10:00:00.000+00:00",
                        "get_failures": 0,
                        "put_failures": 0,
                    }
                )
                mobile_settings_page = browser.new_page(
                    viewport={"width": 390, "height": 844}
                )
                mobile_settings_page.on(
                    "pageerror",
                    lambda exc, target=refresh_section_errors: target.append(
                        f"settings mobile pageerror: {exc}"
                    ),
                )
                mobile_settings_page.route("**/api/v1/**", api)
                try:
                    mobile_settings_page.goto(
                        base + "/settings", wait_until="networkidle"
                    )
                    mobile_settings_page.wait_for_selector(
                        "[data-auto-sync-toggle]", timeout=10_000
                    )
                    if mobile_settings_page.locator(
                        "[data-settings-category-nav]"
                    ).is_visible():
                        raise AssertionError("390 窄屏不应保留分类侧栏")
                    mobile_nav = mobile_settings_page.locator(
                        "[data-settings-nav-select]"
                    )
                    if not mobile_nav.is_visible():
                        raise AssertionError("390 窄屏缺少设置分类选择器")
                    if mobile_nav.input_value() != "auto-sync":
                        raise AssertionError("390 分类选择器未选中当前分组")
                    if "域名目录 / 自动同步" not in mobile_nav.locator(
                        "option:checked"
                    ).inner_text():
                        raise AssertionError("390 分类选择器选项文案异常")
                    if (
                        mobile_settings_page.locator("[data-settings-mode]").get_attribute(
                            "data-settings-mode"
                        )
                        != "auto"
                    ):
                        raise AssertionError("390 设置摘要未展示自动模式")
                    mobile_overflow = mobile_settings_page.evaluate(
                        """() => {
                          const doc = document.documentElement;
                          const panel = document.querySelector('.settings-workspace');
                          const content = document.querySelector('[data-settings-content]');
                          return {
                            docW: doc.scrollWidth,
                            docCw: doc.clientWidth,
                            docH: doc.scrollHeight,
                            docCh: doc.clientHeight,
                            panelW: panel ? panel.scrollWidth - panel.clientWidth : 0,
                            contentW: content ? content.scrollWidth - content.clientWidth : 0,
                          };
                        }"""
                    )
                    if (
                        mobile_overflow["docW"] > mobile_overflow["docCw"] + 1
                        or mobile_overflow["panelW"] > 1
                        or mobile_overflow["contentW"] > 1
                        or mobile_overflow["docH"] > mobile_overflow["docCh"] + 1
                    ):
                        raise AssertionError(
                            f"390 设置页溢出或页面被拉长: {mobile_overflow}"
                        )
                    mobile_settings_page.screenshot(
                        path=os.path.join(shots, "settings_zone_directory_390.png")
                    )
                    mobile_settings_page.locator("[data-settings-search]").fill(
                        "分钟"
                    )
                    mobile_settings_page.wait_for_selector(
                        "[data-settings-search-results]", timeout=5_000
                    )
                    if mobile_settings_page.locator(
                        "[data-settings-search-results] [data-setting-row-id]"
                    ).count() != 1:
                        raise AssertionError("390 搜索结果数量异常")
                    if mobile_settings_page.locator(
                        "[data-settings-mobile-nav]"
                    ).is_visible():
                        raise AssertionError("390 搜索结果模式不应保留分类选择器")
                    mobile_overflow_search = mobile_settings_page.evaluate(
                        "() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})"
                    )
                    if (
                        mobile_overflow_search["sw"]
                        > mobile_overflow_search["cw"] + 1
                    ):
                        raise AssertionError(
                            f"390 搜索结果出现横向溢出: {mobile_overflow_search}"
                        )
                finally:
                    mobile_settings_page.close()

                # 严格手动：默认关闭时不自动 POST stale_only，空缓存提示手动同步，手动同步可用。
                zone_directory_settings.update(
                    {
                        "auto_sync_enabled": False,
                        "auto_sync_interval_minutes": 60,
                        "updated_at": "2026-12-25T10:00:00.000+00:00",
                        "get_failures": 0,
                        "put_failures": 0,
                    }
                )
                ZONES["items"] = [
                    {
                        "name": "alpha.example.com",
                        "status": "active",
                        "id": "za1",
                        "name_servers": ["ns1.alpha.example.com"],
                    },
                    {
                        "name": "beta.example.com",
                        "status": "pending",
                        "id": "zb1",
                        "name_servers": ["ns1.beta.example.com"],
                    },
                    {
                        "name": "gamma.example.com",
                        "status": "active",
                        "id": "zg1",
                        "name_servers": ["ns1.gamma.example.com"],
                    },
                ]
                ZONES["total"] = len(ZONES["items"])
                directory_state["revision"] = 60
                directory_state["sync"] = None
                directory_state["zone_map"] = {}
                directory_state["account_state"] = {
                    "t1": {
                        "synced_at": "",
                        "last_attempt_at": "",
                        "last_error": "",
                        "stale": True,
                        "needs_sync": True,
                    }
                }
                directory_requests.clear()
                manual_page = browser.new_page(
                    viewport={"width": 1440, "height": 1000}
                )
                manual_page.on(
                    "pageerror",
                    lambda exc, target=refresh_section_errors: target.append(
                        f"manual pageerror: {exc}"
                    ),
                )
                manual_page.route("**/api/v1/**", api)
                try:
                    manual_page.goto(base + "/zones", wait_until="networkidle")
                    manual_page.wait_for_selector(
                        "[data-zones-page]", timeout=10_000
                    )
                    manual_page.wait_for_selector(
                        '[data-zones-auto-sync="off"]', timeout=10_000
                    )
                    manual_page.wait_for_selector(
                        "[data-directory-manual-mode]", timeout=10_000
                    )
                    manual_page.wait_for_selector(
                        "[data-zones-manual-empty]", timeout=10_000
                    )
                    manual_page.wait_for_timeout(500)
                    sync_posts = [
                        payload
                        for method, path, payload in directory_requests
                        if method == "POST" and path.endswith("/zones/directory/sync")
                    ]
                    if sync_posts:
                        raise AssertionError(f"手动模式不应自动同步: {sync_posts}")
                    empty_text = manual_page.locator(
                        "[data-zones-manual-empty]"
                    ).inner_text()
                    if (
                        "尚未同步域名缓存" not in empty_text
                        or "自动拉取已关闭" not in empty_text
                        or "手动同步" not in empty_text
                    ):
                        raise AssertionError(f"手动空态文案异常: {empty_text}")
                    manual_page.locator(".zones-account select").select_option("t1")
                    manual_page.wait_for_timeout(250)
                    manual_page.locator("[data-zone-picker]").click()
                    manual_page.wait_for_selector(
                        "[data-zone-menu]", timeout=10_000
                    )
                    manual_page.wait_for_selector(
                        "[data-resource-manual-empty]", timeout=10_000
                    )
                    picker_text = manual_page.locator("[data-zone-menu]").inner_text()
                    if (
                        "自动拉取已关闭" not in picker_text
                        or "去域名管理页同步" not in picker_text
                        or "所有账号暂无域名" in picker_text
                    ):
                        raise AssertionError(f"选择器手动模式空态异常: {picker_text[:300]}")
                    if (
                        manual_page.locator("[data-zone-menu]").get_attribute(
                            "data-resource-sync-mode"
                        )
                        is None
                        and manual_page.locator(
                            '[data-resource-sync-mode="manual"]'
                        ).count()
                        != 1
                    ):
                        raise AssertionError("选择器缺少手动同步模式提示")
                    manual_page.wait_for_timeout(300)
                    sync_posts = [
                        payload
                        for method, path, payload in directory_requests
                        if method == "POST" and path.endswith("/zones/directory/sync")
                    ]
                    if sync_posts:
                        raise AssertionError(f"选择器打开不应自动同步: {sync_posts}")
                    manual_page.keyboard.press("Escape")
                    manual_page.wait_for_selector(
                        "[data-zone-menu]", state="detached", timeout=5_000
                    )
                    manual_page.locator("[data-zones-manual-empty]").get_by_role(
                        "button", name="同步当前账号", exact=True
                    ).click()
                    manual_page.wait_for_function(
                        "document.querySelectorAll('[data-zone-row]').length === 3",
                        timeout=10_000,
                    )
                    sync_posts = [
                        payload
                        for method, path, payload in directory_requests
                        if method == "POST" and path.endswith("/zones/directory/sync")
                    ]
                    if sync_posts != [
                        {"accounts": ["t1"], "stale_only": False}
                    ]:
                        raise AssertionError(
                            f"手动同步请求异常: {sync_posts}"
                        )
                finally:
                    manual_page.close()

                # 所选域名刷新任务：创建设置、进度、失败重试、取消、恢复与 404 失效。
                refresh_state = {
                    "seq": 0,
                    "tasks": {},
                    "missing": set(),
                    "posts": [],
                    "actions": [],
                    "scenario": "partial",
                    "hold": True,
                    "fail_create": "",
                }

                def refresh_item(
                    index: int, zone_id: str, status: str = "pending", **patch
                ) -> dict:
                    zone_name = next(
                        (
                            str(item.get("name"))
                            for item in ZONES["items"]
                            if str(item.get("id")) == zone_id
                        ),
                        zone_id,
                    )
                    item = {
                        "index": index,
                        "account": "t1",
                        "zone_id": zone_id,
                        "zone": zone_name,
                        "status": status,
                        "message": "",
                        "retryable": False,
                        "error_kind": "",
                        "attempts": 0,
                        "retry_delay": 0.0,
                        "retry_until": "",
                        "retry_kind": "",
                        "started_at": ""
                        if status == "pending"
                        else "2026-12-25T10:00:00.000+00:00",
                        "finished_at": "",
                        "elapsed_ms": 0,
                    }
                    item.update(patch)
                    return item

                def refresh_event(
                    task: dict, level: str, message: str, zone_id: str = ""
                ) -> None:
                    task["events"].append(
                        {
                            "ts": "2026-12-25T10:00:01.000+00:00",
                            "level": level,
                            "account": "t1" if zone_id else "",
                            "zone_id": zone_id,
                            "message": message,
                        }
                    )

                def refresh_snapshot(task: dict) -> dict:
                    items = [dict(item) for item in task["items"]]
                    in_flight = [
                        f"{item['account']}/{item['zone_id']}"
                        for item in items
                        if item["status"] == "refreshing"
                    ]
                    done = sum(1 for item in items if item["status"] == "done")
                    failed = sum(1 for item in items if item["status"] == "error")
                    cancelled = sum(
                        1 for item in items if item["status"] == "cancelled"
                    )
                    retryable_failed = sum(
                        1
                        for item in items
                        if item["status"] == "error" and item["retryable"]
                    )
                    terminal = task["status"] in {
                        "done",
                        "partial",
                        "failed",
                        "cancelled",
                    }
                    return {
                        "task_id": task["id"],
                        "status": task["status"],
                        "run_seq": task["run_seq"],
                        "params": {
                            "workers": 4,
                            "interval": 0.5,
                            "max_retries": 5,
                        },
                        "total": len(items),
                        "finished": done + failed + cancelled,
                        "done": done,
                        "failed": failed,
                        "retryable_failed": retryable_failed,
                        "cancelled": cancelled,
                        "in_flight": in_flight,
                        "items": items,
                        "events": [dict(event) for event in task["events"]],
                        "revision": directory_state["revision"],
                        "started_at": task["started_at"],
                        "finished_at": task["finished_at"],
                        "elapsed_ms": task["elapsed_ms"],
                        "can_cancel": task["status"] in {"pending", "running"},
                        "can_retry": terminal and retryable_failed > 0,
                        "error": task["error"],
                    }

                def refresh_zone_update(zone_id: str, **patch) -> None:
                    for item in ZONES["items"]:
                        if str(item.get("id")) == zone_id:
                            item.update(patch)
                            break
                    directory_state["revision"] += 1

                def refresh_create_task(payload: dict) -> dict:
                    refresh_state["seq"] += 1
                    task_id = f"zf-{refresh_state['seq']:04d}"
                    scenario = refresh_state["scenario"]
                    items: list[dict] = []
                    for index, entry in enumerate(payload.get("items") or []):
                        zone_id = str(entry.get("zone_id") or "")
                        if scenario == "cancel":
                            if index == 0:
                                items.append(
                                    refresh_item(
                                        index,
                                        zone_id,
                                        "done",
                                        message="已更新域名信息",
                                        finished_at="2026-12-25T10:00:00.500+00:00",
                                        elapsed_ms=500,
                                    )
                                )
                            elif index == 1:
                                items.append(
                                    refresh_item(index, zone_id, "refreshing")
                                )
                            else:
                                items.append(
                                    refresh_item(index, zone_id, "pending")
                                )
                        else:
                            items.append(
                                refresh_item(
                                    index,
                                    zone_id,
                                    "refreshing" if index < 2 else "pending",
                                )
                            )
                    task = {
                        "id": task_id,
                        "status": "running",
                        "run_seq": 1,
                        "scenario": scenario,
                        "stage": "running",
                        "items": items,
                        "events": [],
                        "started_at": "2026-12-25T10:00:00.000+00:00",
                        "finished_at": "",
                        "elapsed_ms": 1200,
                        "error": "",
                    }
                    refresh_event(
                        task, "info", f"刷新任务已创建：{len(items)} 个域名"
                    )
                    refresh_event(
                        task, "info", f"开始刷新 {len(items)} 个域名（并发 4）"
                    )
                    return task

                def refresh_api(route) -> None:
                    request = route.request
                    parsed = urlparse(request.url)
                    path = parsed.path
                    method = request.method
                    prefix = "/api/v1/zones/directory/refresh-tasks"
                    if not path.startswith(prefix):
                        route.fallback()
                        return
                    rest = path[len(prefix) :].strip("/")
                    if method == "POST" and rest == "":
                        payload = json.loads(request.post_data or "{}")
                        refresh_state["posts"].append(payload)
                        if refresh_state["fail_create"]:
                            route.fulfill(
                                status=409,
                                content_type="application/json",
                                body=json.dumps(
                                    {"detail": refresh_state["fail_create"]}
                                ),
                            )
                            return
                        if not payload.get("items"):
                            route.fulfill(
                                status=400,
                                content_type="application/json",
                                body=json.dumps(
                                    {"detail": "至少选择一个要刷新的域名"}
                                ),
                            )
                            return
                        task = refresh_create_task(payload)
                        refresh_state["tasks"][task["id"]] = task
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps(refresh_snapshot(task)),
                        )
                        return
                    parts = rest.split("/") if rest else []
                    if not parts:
                        route.fallback()
                        return
                    task_id = parts[0]
                    task = refresh_state["tasks"].get(task_id)
                    if task_id in refresh_state["missing"] or task is None:
                        route.fulfill(
                            status=404,
                            content_type="application/json",
                            body=json.dumps(
                                {
                                    "detail": f"刷新任务不存在或已失效: {task_id}"
                                }
                            ),
                        )
                        return
                    if len(parts) == 1 and method == "GET":
                        scenario = task["scenario"]
                        stage = task["stage"]
                        if scenario == "partial":
                            if stage == "running" and not refresh_state["hold"]:
                                refresh_zone_update(
                                    "za1",
                                    status="moved",
                                    name_servers=["ns1.updated-alpha.example.com"],
                                )
                                for item in task["items"]:
                                    if item["zone_id"] == "za1":
                                        item.update(
                                            status="done",
                                            message="已更新域名信息",
                                            finished_at="2026-12-25T10:00:02.000+00:00",
                                            elapsed_ms=800,
                                        )
                                    elif item["zone_id"] == "zb1":
                                        item.update(
                                            status="error",
                                            message="HTTP 429: rate limit exceeded",
                                            retryable=True,
                                            error_kind="rate_limit",
                                            attempts=1,
                                            retry_delay=0.5,
                                            retry_until="2026-12-25T10:00:03.000+00:00",
                                            retry_kind="rate_limit",
                                            finished_at="2026-12-25T10:00:02.000+00:00",
                                            elapsed_ms=900,
                                        )
                                    elif item["zone_id"] == "zg1":
                                        item.update(
                                            status="error",
                                            message="HTTP 404, API 请求失败: not found",
                                            retryable=False,
                                            error_kind="manual",
                                            finished_at="2026-12-25T10:00:02.000+00:00",
                                            elapsed_ms=600,
                                        )
                                task.update(
                                    status="partial",
                                    stage="partial",
                                    finished_at="2026-12-25T10:00:02.000+00:00",
                                    elapsed_ms=1600,
                                )
                                refresh_event(
                                    task,
                                    "success",
                                    "刷新完成：alpha.example.com（状态 moved）",
                                    "za1",
                                )
                                refresh_event(
                                    task,
                                    "error",
                                    "刷新失败（触发 Cloudflare 限流）：HTTP 429: rate limit exceeded",
                                    "zb1",
                                )
                                refresh_event(
                                    task,
                                    "error",
                                    "刷新失败（需人工处理）：HTTP 404, API 请求失败: not found",
                                    "zg1",
                                )
                                refresh_event(
                                    task,
                                    "warning",
                                    "刷新部分完成：成功 1，失败 2，已取消 0",
                                )
                            elif stage == "retry_running":
                                refresh_zone_update(
                                    "zb1",
                                    status="active",
                                    name_servers=["ns1.retried-beta.example.com"],
                                )
                                for item in task["items"]:
                                    if item["zone_id"] == "zb1":
                                        item.update(
                                            status="done",
                                            message="已更新域名信息",
                                            retryable=False,
                                            error_kind="",
                                            retry_delay=0.0,
                                            retry_until="",
                                            retry_kind="",
                                            finished_at="2026-12-25T10:00:04.000+00:00",
                                            elapsed_ms=700,
                                        )
                                task.update(
                                    status="partial",
                                    stage="retry_done",
                                    finished_at="2026-12-25T10:00:04.000+00:00",
                                    elapsed_ms=800,
                                )
                                refresh_event(
                                    task,
                                    "success",
                                    "刷新完成：beta.example.com（状态 active）",
                                    "zb1",
                                )
                                refresh_event(
                                    task,
                                    "warning",
                                    "刷新部分完成：成功 2，失败 1，已取消 0",
                                )
                        elif scenario == "cancel" and task["status"] == "cancelling":
                            refresh_zone_update(
                                "za1",
                                status="active",
                                name_servers=["ns1.cancelled-alpha.example.com"],
                            )
                            for item in task["items"]:
                                if item["status"] in {"pending", "refreshing"}:
                                    active = item["status"] == "refreshing"
                                    item.update(
                                        status="cancelled",
                                        message="已取消：请求未完成"
                                        if active
                                        else "任务已取消，未执行",
                                        error_kind="",
                                        retryable=False,
                                        retry_delay=0.0,
                                        retry_until="",
                                        retry_kind="",
                                        finished_at="2026-12-25T10:00:05.000+00:00",
                                        elapsed_ms=300 if active else 0,
                                    )
                            task.update(
                                status="cancelled",
                                stage="cancelled",
                                finished_at="2026-12-25T10:00:05.000+00:00",
                                elapsed_ms=500,
                            )
                            refresh_event(
                                task,
                                "warning",
                                "刷新已取消：已完成 1/3 个域名，失败 0 个，已取消 2 个",
                            )
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps(refresh_snapshot(task)),
                        )
                        return
                    if len(parts) == 2 and method == "POST" and parts[1] == "cancel":
                        refresh_state["actions"].append(("cancel", task_id))
                        if task["status"] not in {
                            "pending",
                            "running",
                            "cancelling",
                        }:
                            route.fulfill(
                                status=409,
                                content_type="application/json",
                                body=json.dumps(
                                    {"detail": "刷新任务已结束，不能取消"}
                                ),
                            )
                            return
                        if task["status"] != "cancelling":
                            task["status"] = "cancelling"
                            refresh_event(
                                task,
                                "warning",
                                "已请求取消刷新任务，等待进行中的请求返回",
                            )
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps(refresh_snapshot(task)),
                        )
                        return
                    if len(parts) == 2 and method == "POST" and parts[1] == "retry":
                        refresh_state["actions"].append(("retry", task_id))
                        if task["status"] not in {
                            "done",
                            "partial",
                            "failed",
                            "cancelled",
                        }:
                            route.fulfill(
                                status=409,
                                content_type="application/json",
                                body=json.dumps(
                                    {"detail": "刷新任务已在进行中，不能重试"}
                                ),
                            )
                            return
                        if refresh_snapshot(task)["retryable_failed"] <= 0:
                            route.fulfill(
                                status=409,
                                content_type="application/json",
                                body=json.dumps(
                                    {"detail": "没有可重试的失败项"}
                                ),
                            )
                            return
                        task["run_seq"] += 1
                        task["status"] = "running"
                        task["stage"] = "retry_running"
                        task["finished_at"] = ""
                        task["elapsed_ms"] = 0
                        for item in task["items"]:
                            if item["status"] == "error" and item["retryable"]:
                                item.update(
                                    status="refreshing",
                                    message="",
                                    retryable=False,
                                    error_kind="",
                                    attempts=0,
                                    retry_delay=0.0,
                                    retry_until="",
                                    retry_kind="",
                                    started_at="2026-12-25T10:00:03.000+00:00",
                                    finished_at="",
                                    elapsed_ms=0,
                                )
                        refresh_event(
                            task, "info", "重试 1 个可重试失败项（第 2 轮）"
                        )
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps(refresh_snapshot(task)),
                        )
                        return
                    route.fulfill(
                        status=404,
                        content_type="application/json",
                        body=json.dumps({"detail": "not mocked"}),
                    )

                ZONES["total"] = 3
                directory_state["revision"] = 70
                directory_state["sync"] = None
                directory_state["zone_map"] = {}
                directory_state["account_state"] = {}
                directory_requests.clear()
                refresh_page = browser.new_page(
                    viewport={"width": 1440, "height": 1000}
                )
                refresh_page.on(
                    "pageerror",
                    lambda exc, target=refresh_section_errors: target.append(
                        f"refresh pageerror: {exc}"
                    ),
                )
                refresh_page.route("**/api/v1/**", api)
                refresh_page.route("**/api/v1/**", refresh_api)
                try:
                    refresh_page.goto(base + "/zones", wait_until="networkidle")
                    refresh_page.wait_for_function(
                        "document.querySelectorAll('[data-zone-row]').length === 3",
                        timeout=10_000,
                    )
                    for zone_name in (
                        "alpha.example.com",
                        "beta.example.com",
                        "gamma.example.com",
                    ):
                        refresh_page.locator(
                            f'[data-zone-row="{zone_name}"] .check-cell input'
                        ).check()
                    refresh_page.wait_for_selector(".zones-bulk-bar", timeout=5_000)
                    # 创建失败只提示错误，不打开弹窗。
                    refresh_state["fail_create"] = "已有域名刷新任务进行中，请等待完成或取消"
                    refresh_page.locator("[data-zone-refresh-selected]").click()
                    refresh_page.wait_for_function(
                        "document.querySelector('.toast')?.textContent.includes('刷新所选失败')",
                        timeout=10_000,
                    )
                    if "已有域名刷新任务进行中" not in refresh_page.locator(
                        ".toast"
                    ).inner_text():
                        raise AssertionError("刷新所选创建失败未展示服务端原因")
                    if refresh_page.locator("[data-zone-refresh-dialog]").count() != 0:
                        raise AssertionError("创建失败不应打开刷新弹窗")
                    refresh_state["fail_create"] = ""
                    refresh_state["scenario"] = "partial"
                    refresh_state["hold"] = True
                    refresh_page.locator("[data-zone-refresh-selected]").click()
                    refresh_page.wait_for_selector(
                        "[data-zone-refresh-dialog]", timeout=10_000
                    )
                    refresh_modal = refresh_page.locator(
                        "[data-zone-refresh-dialog]"
                    )
                    if (
                        refresh_modal.get_attribute("data-zone-refresh-status")
                        != "running"
                    ):
                        raise AssertionError("刷新任务创建后未进入运行态")
                    stored_task = refresh_page.evaluate(
                        "sessionStorage.getItem('cf-zone-refresh-task')"
                    )
                    if not stored_task or not stored_task.startswith("zf-"):
                        raise AssertionError(f"刷新任务标识未写入会话存储: {stored_task}")
                    post_items = refresh_state["posts"][-1]["items"]
                    if post_items != [
                        {"account": "t1", "zone_id": "za1"},
                        {"account": "t1", "zone_id": "zb1"},
                        {"account": "t1", "zone_id": "zg1"},
                    ]:
                        raise AssertionError(f"刷新所选请求条目异常: {post_items}")
                    if (
                        refresh_modal.locator('[data-zone-refresh-slot="active"]').count()
                        != 2
                        or "并发 4" not in refresh_modal.inner_text()
                        or refresh_modal.locator(
                            '[role="progressbar"]'
                        ).get_attribute("aria-valuetext")
                        != "已完成 0/3 个域名"
                    ):
                        raise AssertionError(
                            f"刷新运行中状态异常: {refresh_modal.inner_text()[:400]}"
                        )
                    if not refresh_modal.locator(
                        "button[aria-label*='关闭']"
                    ).first.is_disabled():
                        raise AssertionError("刷新进行中关闭按钮应禁用")
                    if not refresh_modal.locator(
                        "[data-zone-refresh-cancel]"
                    ).is_enabled():
                        raise AssertionError("刷新进行中应允许取消")
                    if not refresh_page.evaluate(
                        "document.activeElement && document.activeElement.closest('.zone-refresh-modal') !== null"
                    ):
                        raise AssertionError("刷新弹窗打开后焦点未进入弹窗")
                    refresh_page.keyboard.press("Escape")
                    refresh_page.wait_for_timeout(100)
                    if refresh_modal.count() != 1 or "暂不能关闭" not in (
                        refresh_modal.inner_text()
                    ):
                        raise AssertionError("刷新进行中 Esc 应被阻止并提示")
                    refresh_page.screenshot(
                        path=os.path.join(shots, "zones_refresh_running_1440.png")
                    )

                    refresh_state["hold"] = False
                    refresh_page.wait_for_selector(
                        '[data-zone-refresh-outcome="partial"]',
                        timeout=10_000,
                    )
                    if (
                        refresh_modal.locator(
                            '[data-zone-refresh-item="t1/za1"][data-zone-refresh-state="done"]'
                        ).count()
                        != 1
                        or refresh_modal.locator(
                            '[data-zone-refresh-item="t1/zb1"][data-zone-refresh-state="error"]'
                        ).count()
                        != 1
                        or refresh_modal.locator(
                            '[data-zone-refresh-item="t1/zg1"][data-zone-refresh-state="error"]'
                        ).count()
                        != 1
                    ):
                        raise AssertionError("刷新逐项状态展示异常")
                    partial_text = refresh_modal.inner_text()
                    if (
                        "已刷新 1 个，失败 2 个" not in partial_text
                        or "可重试" not in partial_text
                        or "HTTP 429" not in partial_text
                        or "HTTP 404" not in partial_text
                    ):
                        raise AssertionError(f"刷新部分失败内容异常: {partial_text[:400]}")
                    refresh_page.wait_for_function(
                        "document.querySelector('[data-zone-row=\"alpha.example.com\"]')?.textContent.includes('ns1.updated-alpha.example.com')",
                        timeout=10_000,
                    )
                    gamma_row_text = refresh_page.locator(
                        '[data-zone-row="gamma.example.com"]'
                    ).inner_text()
                    if "ns1.gamma.example.com" not in gamma_row_text:
                        raise AssertionError("失败项不应修改目录旧行")
                    retry_button = refresh_modal.locator(
                        "[data-zone-refresh-retry]"
                    )
                    if (
                        retry_button.count() != 1
                        or "重试失败项（1）" not in retry_button.inner_text()
                    ):
                        raise AssertionError("刷新部分失败缺少重试失败项按钮")
                    retry_button.click()
                    refresh_page.wait_for_function(
                        "document.querySelector('[data-zone-refresh-dialog]')?.getAttribute('data-zone-refresh-status') === 'partial' && !document.querySelector('[data-zone-refresh-retry]')",
                        timeout=10_000,
                    )
                    if (
                        "已刷新 2 个，失败 1 个"
                        not in refresh_modal.locator(
                            '[data-zone-refresh-outcome="partial"]'
                        ).inner_text()
                    ):
                        raise AssertionError("刷新重试后计数未更新")
                    refresh_page.wait_for_function(
                        "document.querySelector('[data-zone-row=\"beta.example.com\"]')?.textContent.includes('ns1.retried-beta.example.com')",
                        timeout=10_000,
                    )
                    if ("retry", stored_task) not in refresh_state["actions"]:
                        raise AssertionError("重试请求未提交")
                    refresh_page.keyboard.press("Escape")
                    refresh_page.wait_for_selector(
                        "[data-zone-refresh-dialog]",
                        state="detached",
                        timeout=5_000,
                    )
                    if (
                        refresh_page.evaluate(
                            "sessionStorage.getItem('cf-zone-refresh-task')"
                        )
                        is not None
                    ):
                        raise AssertionError("终态关闭后未清理刷新任务标识")

                    # 取消：保留已完成项，在途与未开始项转已取消。
                    refresh_state["scenario"] = "cancel"
                    refresh_state["hold"] = True
                    refresh_page.locator("[data-zone-refresh-selected]").click()
                    refresh_page.wait_for_selector(
                        "[data-zone-refresh-dialog]", timeout=10_000
                    )
                    refresh_modal = refresh_page.locator(
                        "[data-zone-refresh-dialog]"
                    )
                    if (
                        refresh_modal.get_attribute("data-zone-refresh-status")
                        != "running"
                    ):
                        raise AssertionError("取消场景未进入运行态")
                    cancel_task_id = refresh_page.evaluate(
                        "sessionStorage.getItem('cf-zone-refresh-task')"
                    )
                    refresh_modal.locator("[data-zone-refresh-cancel]").click()
                    refresh_page.wait_for_function(
                        "document.querySelector('[data-zone-refresh-dialog]')?.getAttribute('data-zone-refresh-status') === 'cancelled'",
                        timeout=10_000,
                    )
                    cancelled_text = refresh_modal.inner_text()
                    if (
                        "刷新已取消" not in cancelled_text
                        or "成功 1" not in cancelled_text
                        or "取消 2" not in cancelled_text
                        or "已完成 3/3 个域名" not in cancelled_text
                    ):
                        raise AssertionError(f"刷新取消结果异常: {cancelled_text[:400]}")
                    if (
                        refresh_modal.locator(
                            "[data-zone-refresh-retry]"
                        ).count()
                        != 0
                    ):
                        raise AssertionError("取消结果不应提供重试")
                    refresh_page.wait_for_function(
                        "document.querySelector('[data-zone-row=\"alpha.example.com\"]')?.textContent.includes('ns1.cancelled-alpha.example.com')",
                        timeout=10_000,
                    )
                    if ("cancel", cancel_task_id) not in refresh_state["actions"]:
                        raise AssertionError("取消请求未提交")
                    refresh_modal.locator("[data-zone-refresh-close]").click()
                    refresh_page.wait_for_selector(
                        "[data-zone-refresh-dialog]",
                        state="detached",
                        timeout=5_000,
                    )

                    # 刷新恢复与 404 失效：保留最后可见快照并清理标识，不重复提交。
                    refresh_state["scenario"] = "restore"
                    refresh_state["hold"] = True
                    posts_before_restore = len(refresh_state["posts"])
                    refresh_page.locator("[data-zone-refresh-selected]").click()
                    refresh_page.wait_for_selector(
                        "[data-zone-refresh-dialog]", timeout=10_000
                    )
                    restore_task_id = refresh_page.evaluate(
                        "sessionStorage.getItem('cf-zone-refresh-task')"
                    )
                    if len(refresh_state["posts"]) != posts_before_restore + 1:
                        raise AssertionError("刷新任务创建次数异常")
                    refresh_page.reload(wait_until="networkidle")
                    refresh_page.wait_for_function(
                        "document.querySelector('[data-zone-refresh-dialog]')?.getAttribute('data-zone-refresh-status') === 'running'",
                        timeout=10_000,
                    )
                    restored_modal = refresh_page.locator(
                        "[data-zone-refresh-dialog]"
                    )
                    if (
                        restored_modal.get_attribute("data-zone-refresh-id")
                        != restore_task_id
                    ):
                        raise AssertionError("刷新页面后未恢复刷新弹窗与运行状态")
                    refresh_state["missing"].add(restore_task_id)
                    refresh_page.wait_for_selector(
                        "[data-zone-refresh-expired]", timeout=10_000
                    )
                    expired_text = restored_modal.inner_text()
                    if (
                        "刷新任务已失效" not in expired_text
                        or "已更新的域名条目仍保留" not in expired_text
                        or restored_modal.locator(
                            "[data-zone-refresh-item]"
                        ).count()
                        != 3
                    ):
                        raise AssertionError(f"404 失效态未保留最后快照: {expired_text[:400]}")
                    if (
                        refresh_page.evaluate(
                            "sessionStorage.getItem('cf-zone-refresh-task')"
                        )
                        is not None
                    ):
                        raise AssertionError("404 失效后未清理刷新任务标识")
                    if len(refresh_state["posts"]) != posts_before_restore + 1:
                        raise AssertionError("404 失效后不应重复提交刷新任务")
                    restored_modal.locator("[data-zone-refresh-close]").click()
                    refresh_page.wait_for_selector(
                        "[data-zone-refresh-dialog]",
                        state="detached",
                        timeout=5_000,
                    )

                    # 390 弹窗/表格容器内横滚且页面不横滚，减少动效关闭脉冲。
                    refresh_state["scenario"] = "cancel"
                    refresh_state["hold"] = True
                    for zone_name in (
                        "alpha.example.com",
                        "beta.example.com",
                        "gamma.example.com",
                    ):
                        checkbox = refresh_page.locator(
                            f'[data-zone-row="{zone_name}"] .check-cell input'
                        )
                        if not checkbox.is_checked():
                            checkbox.check()
                    refresh_page.wait_for_selector(".zones-bulk-bar", timeout=5_000)
                    refresh_page.set_viewport_size({"width": 390, "height": 900})
                    refresh_page.emulate_media(reduced_motion="reduce")
                    refresh_page.wait_for_timeout(120)
                    refresh_page.locator("[data-zone-refresh-selected]").click()
                    refresh_page.wait_for_selector(
                        "[data-zone-refresh-dialog]", timeout=10_000
                    )
                    mobile_modal = refresh_page.locator(
                        "[data-zone-refresh-dialog]"
                    )
                    mobile_metrics = refresh_page.evaluate(
                        """() => {
                          const modal = document.querySelector('.zone-refresh-modal');
                          const wrap = document.querySelector('.zone-refresh-table-wrap');
                          const slot = document.querySelector('.remove-zones-slot.is-active');
                          const progress = document.querySelector('.zone-refresh-summary .progress-track span');
                          const box = modal.getBoundingClientRect();
                          return {
                            pageOverflow: document.documentElement.scrollWidth - window.innerWidth,
                            modalOverflow: modal.scrollWidth - modal.clientWidth,
                            wrapOverflowX: wrap ? getComputedStyle(wrap).overflowX : '',
                            wrapScroll: wrap ? wrap.scrollWidth : 0,
                            wrapClient: wrap ? wrap.clientWidth : 0,
                            modalWithin: box.left >= -1 && box.right <= window.innerWidth + 1,
                            slotAnimation: slot ? getComputedStyle(slot).animationName : '',
                            progressTransition: progress ? getComputedStyle(progress).transitionDuration : '',
                          };
                        }"""
                    )
                    if (
                        mobile_metrics["pageOverflow"] > 1
                        or mobile_metrics["modalOverflow"] > 1
                        or not mobile_metrics["modalWithin"]
                        or mobile_metrics["wrapOverflowX"] not in {"auto", "scroll"}
                        or mobile_metrics["wrapScroll"] < mobile_metrics["wrapClient"]
                        or mobile_metrics["slotAnimation"] not in {"none", ""}
                        or mobile_metrics["progressTransition"] not in {"0s", "0.001ms"}
                    ):
                        raise AssertionError(f"390 刷新弹窗布局/减少动效异常: {mobile_metrics}")
                    refresh_page.screenshot(
                        path=os.path.join(shots, "zones_refresh_dialog_390.png")
                    )
                    mobile_modal.locator("[data-zone-refresh-cancel]").click()
                    refresh_page.wait_for_function(
                        "document.querySelector('[data-zone-refresh-dialog]')?.getAttribute('data-zone-refresh-status') === 'cancelled'",
                        timeout=10_000,
                    )
                    mobile_modal.locator("[data-zone-refresh-close]").click()
                    refresh_page.wait_for_selector(
                        "[data-zone-refresh-dialog]",
                        state="detached",
                        timeout=5_000,
                    )
                    refresh_page.set_viewport_size({"width": 1440, "height": 1000})
                    refresh_page.emulate_media(reduced_motion="no-preference")
                finally:
                    refresh_page.close()
            finally:
                ZONES["items"] = saved_zone_items
                ZONES["total"] = saved_zone_total
                directory_state.update(saved_directory_state)
                zone_directory_settings.update(saved_directory_settings)
                zone_directory_settings["get_failures"] = 0
                zone_directory_settings["put_failures"] = 0
                if refresh_section_errors:
                    errors.extend(refresh_section_errors[:3])

            # 域名详细导出：split button、离线导出、在线任务进度/重试/下载/取消/恢复与 404。
            export_section_errors: list[str] = []
            zx_saved_zone_items = [dict(item) for item in ZONES["items"]]
            zx_saved_zone_total = ZONES["total"]
            zx_saved_directory_state = {
                "revision": directory_state["revision"],
                "sync": directory_state["sync"],
                "zone_map": {
                    key: [dict(zone) for zone in rows]
                    for key, rows in directory_state["zone_map"].items()
                },
                "account_state": json.loads(
                    json.dumps(directory_state["account_state"])
                ),
                "mode": directory_state["mode"],
            }
            zx_state = {
                "seq": 0,
                "tasks": {},
                "posts": [],
                "actions": [],
                "missing": set(),
                "scenario": "partial",
                "hold": True,
                "fail_create": "",
            }

            def zx_iso(offset: int = 0) -> str:
                return f"2026-12-25T10:00:0{offset}.000+00:00"

            def zx_item(index: int, zone_id: str, status: str = "pending", **patch) -> dict:
                zone_name = next(
                    (
                        str(item.get("name"))
                        for item in ZONES["items"]
                        if str(item.get("id")) == zone_id
                    ),
                    zone_id,
                )
                item = {
                    "index": index,
                    "account": "t1",
                    "zone_id": zone_id,
                    "zone": zone_name,
                    "kind": "zone",
                    "status": status,
                    "message": "",
                    "retryable": False,
                    "error_kind": "",
                    "attempts": 0,
                    "retry_delay": 0.0,
                    "retry_until": "",
                    "retry_kind": "",
                    "started_at": "" if status == "pending" else zx_iso(0),
                    "finished_at": ""
                    if status in {"pending", "running"}
                    else zx_iso(1),
                    "elapsed_ms": 0 if status == "pending" else 800,
                    "synced_at": ""
                    if status in {"pending", "running"}
                    else zx_iso(1),
                }
                item.update(patch)
                return item

            def zx_account(status: str = "pending", **patch) -> dict:
                row = {
                    "account": "t1",
                    "status": status,
                    "zones_total": 0,
                    "error": "",
                    "error_kind": "",
                    "retryable": False,
                    "attempts": 0,
                    "retry_delay": 0.0,
                    "retry_until": "",
                    "retry_kind": "",
                    "started_at": "" if status == "pending" else zx_iso(0),
                    "finished_at": ""
                    if status in {"pending", "discovering"}
                    else zx_iso(1),
                    "elapsed_ms": 0 if status == "pending" else 600,
                }
                row.update(patch)
                return row

            def zx_event(task: dict, level: str, message: str, zone_id: str = "") -> None:
                task["events"].append(
                    {
                        "ts": zx_iso(1),
                        "level": level,
                        "account": "t1" if (zone_id or message.startswith("读取账号")) else "",
                        "zone_id": zone_id,
                        "message": message,
                    }
                )

            def zx_snapshot(task: dict) -> dict:
                accounts = [
                    {key: value for key, value in row.items() if not key.startswith("_")}
                    for row in task["accounts"]
                ]
                items = [
                    {key: value for key, value in item.items() if not key.startswith("_")}
                    for item in task["items"]
                ]
                done = sum(1 for item in items if item["status"] == "done")
                failed = sum(1 for item in items if item["status"] == "error")
                cancelled = sum(1 for item in items if item["status"] == "cancelled")
                retryable_failed = sum(
                    1
                    for item in items
                    if item["status"] == "error" and item["retryable"]
                )
                discovering_accounts = [
                    row["account"]
                    for row in accounts
                    if row["status"] == "discovering"
                ]
                running_items = [
                    f"{item['account']}/{item['zone_id']}"
                    for item in items
                    if item["status"] == "running"
                ]
                terminal = task["status"] in {"done", "partial", "failed", "cancelled"}
                rows_exist = any(
                    item["status"] in {"done", "error"} for item in items
                )
                return {
                    "task_id": task["id"],
                    "scope": task["scope"],
                    "status": task["status"],
                    "run_seq": task["run_seq"],
                    "params": {
                        "workers": 4,
                        "interval": 0.5,
                        "max_retries": 5,
                    },
                    "accounts_total": len(accounts),
                    "accounts_finished": sum(
                        1
                        for row in accounts
                        if row["status"] in {"done", "error", "cancelled"}
                    ),
                    "accounts_failed": sum(
                        1 for row in accounts if row["status"] == "error"
                    ),
                    "total": len(items),
                    "finished": done + failed + cancelled,
                    "done": done,
                    "failed": failed,
                    "retryable_failed": retryable_failed,
                    "cancelled": cancelled,
                    "in_flight": discovering_accounts or running_items,
                    "accounts": accounts,
                    "items": items,
                    "events": [dict(event) for event in task["events"]],
                    "exported_at": task["exported_at"],
                    "filename": task["filename"],
                    "can_cancel": task["status"] in {
                        "pending",
                        "discovering",
                        "running",
                    },
                    "can_retry": terminal and retryable_failed > 0,
                    "can_download": task["status"] in {"done", "partial", "failed"}
                    and rows_exist,
                    "error": task["error"],
                    "started_at": task["started_at"],
                    "finished_at": task["finished_at"],
                    "elapsed_ms": task["elapsed_ms"],
                }

            def zx_advance(task: dict) -> None:
                scenario = task["scenario"]
                if task["stage"] == "initial":
                    if task["scope"] == "all":
                        if not task.get("_discovery_started"):
                            task["_discovery_started"] = True
                            task["accounts"] = [zx_account("discovering")]
                            zx_event(task, "info", "开始读取 1 个账号的域名列表（并发 1）")
                            return
                        task["accounts"] = [zx_account("done", zones_total=3)]
                        if scenario == "partial":
                            task["items"] = [
                                zx_item(
                                    0,
                                    "za1",
                                    "running",
                                    message="",
                                ),
                                zx_item(
                                    1,
                                    "zb1",
                                    "done",
                                    message="已读取域名信息；邮箱转发读取失败：读取 catch-all 规则失败: HTTP 403",
                                    _email_error="读取 catch-all 规则失败: HTTP 403",
                                ),
                                zx_item(2, "zg1", "pending"),
                            ]
                            task["status"] = "running"
                            task["stage"] = "running"
                            zx_event(task, "info", "域名列表读取完成：开始导出 3 个域名")
                            zx_event(
                                task,
                                "warning",
                                "导出完成：beta.example.com（邮箱转发读取失败：读取 catch-all 规则失败: HTTP 403）",
                                "zb1",
                            )
                        else:
                            task["items"] = [
                                zx_item(0, "za1", "running"),
                                zx_item(1, "zb1", "pending"),
                                zx_item(2, "zg1", "pending"),
                            ]
                            task["status"] = "running"
                            task["stage"] = "running"
                            zx_event(task, "info", "域名列表读取完成：开始导出 3 个域名")
                    else:
                        for item in task["items"]:
                            item.update(
                                status="done",
                                message="已读取域名信息",
                                finished_at=zx_iso(1),
                                elapsed_ms=500,
                                synced_at=zx_iso(1),
                            )
                        task["status"] = "done"
                        task["stage"] = "done"
                        task["exported_at"] = zx_iso(1)
                        task["filename"] = "zones_detail_selected_20261225-100001.csv"
                        task["finished_at"] = zx_iso(1)
                        task["elapsed_ms"] = 600
                        zx_event(task, "success", "导出完成：已完成 1 个条目，可下载 1 行")
                    return
                if task["stage"] == "running":
                    if scenario == "partial":
                        if zx_state["hold"]:
                            return
                        task["items"][0].update(
                            status="done",
                            message="已读取域名信息",
                            finished_at=zx_iso(2),
                            elapsed_ms=700,
                            synced_at=zx_iso(2),
                        )
                        task["items"][2].update(
                            status="error",
                            message="HTTP 429: rate limit exceeded",
                            retryable=True,
                            error_kind="rate_limit",
                            attempts=1,
                            retry_delay=0.5,
                            retry_until=zx_iso(3),
                            retry_kind="rate_limit",
                            finished_at=zx_iso(2),
                            elapsed_ms=900,
                            synced_at=zx_iso(2),
                        )
                        task["status"] = "partial"
                        task["stage"] = "partial"
                        task["exported_at"] = zx_iso(2)
                        task["filename"] = "zones_detail_all_20261225-100002.csv"
                        task["finished_at"] = zx_iso(2)
                        task["elapsed_ms"] = 1600
                        zx_event(
                            task,
                            "error",
                            "导出失败（触发 Cloudflare 限流）：HTTP 429: rate limit exceeded",
                            "zg1",
                        )
                        zx_event(task, "warning", "导出部分完成：成功 2，失败 1，已取消 0")
                    elif scenario == "cancel":
                        if task.get("_cancel_requested"):
                            task["items"][0].update(
                                status="done",
                                message="已读取域名信息",
                                finished_at=zx_iso(2),
                                elapsed_ms=600,
                                synced_at=zx_iso(2),
                            )
                            task["items"][1].update(
                                status="cancelled",
                                message="任务已取消，未执行",
                                finished_at=zx_iso(2),
                                synced_at="",
                            )
                            task["items"][2].update(
                                status="cancelled",
                                message="任务已取消，未执行",
                                finished_at=zx_iso(2),
                                synced_at="",
                            )
                            task["status"] = "cancelled"
                            task["stage"] = "cancelled"
                            task["finished_at"] = zx_iso(2)
                            task["elapsed_ms"] = 1200
                            zx_event(task, "warning", "导出已取消：已完成 1/3 个域名，失败 0 个，已取消 2 个")
                    return
                if task["stage"] == "retry_pending":
                    task["items"][2].update(
                        status="done",
                        message="已读取域名信息（重试 1 次后成功）",
                        retryable=False,
                        error_kind="",
                        attempts=1,
                        retry_delay=0.0,
                        retry_until="",
                        retry_kind="",
                        finished_at=zx_iso(4),
                        elapsed_ms=700,
                        synced_at=zx_iso(4),
                    )
                    task["status"] = "done"
                    task["stage"] = "done"
                    task["exported_at"] = zx_iso(4)
                    task["filename"] = "zones_detail_all_20261225-100004.csv"
                    task["finished_at"] = zx_iso(4)
                    task["elapsed_ms"] = 2000
                    zx_event(task, "success", "导出完成：已完成 3 个条目，可下载 3 行")

            def zx_rows(task: dict) -> list[dict]:
                rows: list[dict] = []
                for item in task["items"]:
                    if item["status"] not in {"done", "error"}:
                        continue
                    row = {name: "" for name in DETAIL_CSV_FIELDNAMES}
                    row.update(
                        {
                            "account": "t1",
                            "account_email": "",
                            "name": item["zone"],
                            "status": "active",
                            "zone_id": item["zone_id"],
                            "nameservers": "ns1.example.com;ns2.example.com",
                            "cf_account_id": "cf-t1",
                            "cf_account_name": "CF t1",
                            "plan_name": "Free",
                            "zone_type": "full",
                            "paused": "false",
                            "development_mode": "off",
                            "created_on": "2024-01-01T00:00:00Z",
                            "activated_on": "2024-01-02T00:00:00Z",
                            "modified_on": "2024-01-03T00:00:00Z",
                            "original_name_servers": "orig.example.com",
                            "email_routing_enabled": "true" if item["status"] == "done" else "",
                            "catch_all_enabled": "true" if item["status"] == "done" else "",
                            "catch_all_forward_to": "owner@example.com"
                            if item["status"] == "done"
                            else "",
                            "email_routing_error": str(item.get("_email_error", "")),
                            "source": "online_live",
                            "synced_at": item["synced_at"],
                            "exported_at": task["exported_at"],
                            "error": item["message"] if item["status"] == "error" else "",
                        }
                    )
                    rows.append(row)
                return rows

            def zx_api(route) -> None:
                request = route.request
                parsed = urlparse(request.url)
                path = parsed.path
                method = request.method
                prefix = "/api/v1/zones/directory/export-tasks"
                if not path.startswith(prefix):
                    route.fallback()
                    return
                rest = path[len(prefix):].strip("/")
                parts = rest.split("/") if rest else []
                if method == "POST" and rest == "":
                    payload = json.loads(request.post_data or "{}")
                    zx_state["posts"].append(payload)
                    if zx_state["fail_create"]:
                        route.fulfill(
                            status=409,
                            content_type="application/json",
                            body=json.dumps({"detail": zx_state["fail_create"]}),
                        )
                        return
                    zx_state["seq"] += 1
                    task_id = f"ze-{zx_state['seq']:04d}"
                    scope = str(payload.get("scope") or "all")
                    items = []
                    if scope == "selected":
                        for index, target in enumerate(payload.get("items") or []):
                            items.append(
                                zx_item(
                                    index,
                                    str(target.get("zone_id") or ""),
                                    "pending",
                                )
                            )
                    task = {
                        "id": task_id,
                        "scope": scope,
                        "scenario": zx_state["scenario"],
                        "stage": "initial",
                        "status": "discovering" if scope == "all" else "running",
                        "run_seq": 1,
                        "accounts": [zx_account("pending")]
                        if scope == "all"
                        else [],
                        "items": items,
                        "events": [],
                        "started_at": zx_iso(0),
                        "finished_at": "",
                        "exported_at": "",
                        "filename": "",
                        "error": "",
                        "elapsed_ms": 0,
                    }
                    zx_event(task, "info", f"导出任务已创建：{scope}")
                    zx_state["tasks"][task_id] = task
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(zx_snapshot(task)),
                    )
                    return
                if not parts:
                    route.fallback()
                    return
                task_id = parts[0]
                task = zx_state["tasks"].get(task_id)
                if task_id in zx_state["missing"] or task is None:
                    route.fulfill(
                        status=404,
                        content_type="application/json",
                        body=json.dumps(
                            {"detail": f"导出任务不存在或已失效: {task_id}"}
                        ),
                    )
                    return
                if len(parts) == 1 and method == "GET":
                    zx_advance(task)
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(zx_snapshot(task)),
                    )
                    return
                action = parts[1] if len(parts) > 1 else ""
                if action == "cancel" and method == "POST":
                    zx_state["actions"].append(("cancel", task_id))
                    if task["status"] in {"done", "partial", "failed", "cancelled"}:
                        route.fulfill(
                            status=409,
                            content_type="application/json",
                            body=json.dumps({"detail": "导出任务已结束，不能取消"}),
                        )
                        return
                    task["_cancel_requested"] = True
                    task["status"] = "cancelling"
                    zx_event(task, "warning", "已请求取消导出任务，等待进行中的请求返回")
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(zx_snapshot(task)),
                    )
                    return
                if action == "retry" and method == "POST":
                    zx_state["actions"].append(("retry", task_id))
                    if (
                        task["status"] not in {"done", "partial", "failed", "cancelled"}
                        or not zx_snapshot(task)["can_retry"]
                    ):
                        route.fulfill(
                            status=409,
                            content_type="application/json",
                            body=json.dumps({"detail": "没有可重试的失败项"}),
                        )
                        return
                    task["run_seq"] += 1
                    task["stage"] = "retry_pending"
                    task["status"] = "running"
                    task["exported_at"] = ""
                    task["filename"] = ""
                    failed_item = task["items"][2]
                    failed_item.update(
                        status="pending",
                        message="",
                        retryable=False,
                        error_kind="",
                        attempts=0,
                        retry_delay=0.0,
                        retry_until="",
                        retry_kind="",
                        finished_at="",
                        synced_at="",
                    )
                    zx_event(task, "info", f"重试 1 个可重试失败项（第 {task['run_seq']} 轮）")
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(zx_snapshot(task)),
                    )
                    return
                if action == "download" and method == "GET":
                    if task["status"] == "cancelled":
                        route.fulfill(
                            status=409,
                            content_type="application/json",
                            body=json.dumps({"detail": "导出任务已取消，不能下载"}),
                        )
                        return
                    if task["status"] not in {"done", "partial", "failed"}:
                        route.fulfill(
                            status=409,
                            content_type="application/json",
                            body=json.dumps({"detail": "导出任务尚未完成，暂不能下载"}),
                        )
                        return
                    rows = zx_rows(task)
                    if not rows:
                        route.fulfill(
                            status=409,
                            content_type="application/json",
                            body=json.dumps({"detail": "没有可导出的域名"}),
                        )
                        return
                    errors_count = sum(1 for row in rows if row["error"])
                    route.fulfill(
                        status=200,
                        headers={
                            "content-disposition": f"attachment; filename={task['filename']}",
                            "x-zone-export-rows": str(len(rows)),
                            "x-zone-export-errors": str(errors_count),
                            "x-zone-export-exported-at": task["exported_at"],
                        },
                        content_type="text/csv; charset=utf-8",
                        body=render_detail_csv(rows),
                    )
                    return
                route.fulfill(
                    status=404,
                    content_type="application/json",
                    body=json.dumps({"detail": f"not mocked: {method} {path}"}),
                )

            export_page = browser.new_page(viewport={"width": 1440, "height": 1000})
            export_page.on(
                "pageerror",
                lambda exc, target=export_section_errors: target.append(
                    f"export pageerror: {exc}"
                ),
            )
            export_page.route("**/api/v1/**", api)
            export_page.route("**/api/v1/**", zx_api)
            try:
                ZONES["items"] = [
                    {
                        "name": "alpha.example.com",
                        "status": "active",
                        "id": "za1",
                        "name_servers": [
                            "ns1.alpha.example.com",
                            "ns2.alpha.example.com",
                        ],
                    },
                    {
                        "name": "beta.example.com",
                        "status": "active",
                        "id": "zb1",
                        "name_servers": [
                            "ns1.beta.example.com",
                            "ns2.beta.example.com",
                        ],
                    },
                    {
                        "name": "gamma.example.com",
                        "status": "active",
                        "id": "zg1",
                        "name_servers": [
                            "ns1.gamma.example.com",
                            "ns2.gamma.example.com",
                        ],
                    },
                ]
                ZONES["total"] = 3
                directory_state["revision"] = 80
                directory_state["sync"] = None
                directory_state["zone_map"] = {}
                directory_state["account_state"] = {}
                directory_requests.clear()
                export_page.goto(base + "/zones", wait_until="networkidle")
                export_page.wait_for_function(
                    "document.querySelectorAll('[data-zone-row]').length === 3",
                    timeout=10_000,
                )

                # Split button 菜单：键盘 Esc 回焦、点击外部关闭、离线导出全部与当前筛选。
                header_split = export_page.locator(
                    '[data-split-button="zones-export-all"]'
                )
                header_toggle = header_split.locator(".split-button-toggle")
                header_toggle.click()
                header_split.locator(".split-button-menu").wait_for(timeout=5_000)
                if header_toggle.get_attribute("aria-expanded") != "true":
                    raise AssertionError("页头导出 split button 展开后 aria-expanded 应为 true")
                export_page.keyboard.press("Escape")
                export_page.wait_for_selector(
                    '[data-split-button="zones-export-all"] .split-button-menu',
                    state="detached",
                    timeout=5_000,
                )
                if not export_page.evaluate(
                    "document.activeElement?.classList.contains('split-button-toggle')"
                ):
                    raise AssertionError("Esc 关闭导出菜单后焦点未返回触发按钮")
                header_toggle.click()
                header_split.locator(".split-button-menu").wait_for(timeout=5_000)
                export_page.locator(".page-head h1").click()
                export_page.wait_for_selector(
                    '[data-split-button="zones-export-all"] .split-button-menu',
                    state="detached",
                    timeout=5_000,
                )

                header_toggle.click()
                header_split.locator('[data-split-item="offline-all"]').wait_for(
                    timeout=5_000
                )
                with export_page.expect_download() as offline_all_info:
                    header_split.locator('[data-split-item="offline-all"]').click()
                offline_all_dl = offline_all_info.value
                if not offline_all_dl.suggested_filename.startswith(
                    "zones_detail_offline_all_"
                ):
                    raise AssertionError(
                        f"离线导出全部文件名异常: {offline_all_dl.suggested_filename}"
                    )
                with open(offline_all_dl.path(), "r", encoding="utf-8-sig") as handle:
                    offline_all_rows = list(csv.DictReader(io.StringIO(handle.read())))
                if (
                    len(offline_all_rows) != 3
                    or list(offline_all_rows[0].keys()) != DETAIL_CSV_FIELDNAMES
                    or any(row["source"] != "offline_cache" for row in offline_all_rows)
                    or any(row["email_routing_error"] != OFFLINE_EMAIL_NOTE for row in offline_all_rows)
                    or any(not row["synced_at"] for row in offline_all_rows)
                ):
                    raise AssertionError(f"离线导出全部内容异常: {offline_all_rows[:1]}")
                export_page.wait_for_function(
                    "document.querySelector('.toast')?.textContent.includes('已离线导出全部缓存 3 行')",
                    timeout=10_000,
                )
                if "synced_at" not in export_page.locator(".toast").inner_text():
                    raise AssertionError("离线导出全部提示缺少缓存时间说明")

                export_page.get_by_label("过滤域名").fill("beta")
                export_page.wait_for_function(
                    "document.querySelectorAll('[data-zone-row]').length === 1",
                    timeout=5_000,
                )
                header_toggle.click()
                header_split.locator('[data-split-item="offline-current"]').wait_for(
                    timeout=5_000
                )
                offline_request_marker = len(directory_requests)
                with export_page.expect_download() as offline_cur_info:
                    header_split.locator('[data-split-item="offline-current"]').click()
                offline_cur_dl = offline_cur_info.value
                if not offline_cur_dl.suggested_filename.startswith(
                    "zones_detail_offline_all_"
                ):
                    raise AssertionError(
                        f"离线导出当前筛选文件名异常: {offline_cur_dl.suggested_filename}"
                    )
                with open(offline_cur_dl.path(), "r", encoding="utf-8-sig") as handle:
                    offline_cur_rows = list(csv.DictReader(io.StringIO(handle.read())))
                if [row["name"] for row in offline_cur_rows] != ["beta.example.com"]:
                    raise AssertionError(f"离线导出当前筛选行异常: {offline_cur_rows}")
                export_page.wait_for_function(
                    "document.querySelector('.toast')?.textContent.includes('已离线导出当前筛选 1 行')",
                    timeout=10_000,
                )
                new_offline_requests = directory_requests[offline_request_marker:]
                if not any(
                    method == "GET"
                    and path.endswith("/zones/directory/export-offline.csv")
                    and payload.get("query", {}).get("filter") == ["beta"]
                    for method, path, payload in new_offline_requests
                ):
                    raise AssertionError(
                        f"离线导出当前筛选未携带筛选参数: {new_offline_requests}"
                    )
                export_page.get_by_label("过滤域名").fill("")
                export_page.wait_for_function(
                    "document.querySelectorAll('[data-zone-row]').length === 3",
                    timeout=5_000,
                )

                # 在线导出全部：discovering 账号表 -> running 槽位 -> partial 重试/下载。
                zx_state["scenario"] = "partial"
                zx_state["hold"] = True
                zx_state["posts"].clear()
                header_split.locator(".split-button-main").click()
                export_page.wait_for_selector(
                    "[data-zone-export-dialog]", timeout=10_000
                )
                export_modal = export_page.locator("[data-zone-export-dialog]")
                stored_export = export_page.evaluate(
                    "sessionStorage.getItem('cf-zone-export-task')"
                )
                if not stored_export or not stored_export.startswith("ze-"):
                    raise AssertionError(f"导出任务标识未写入会话存储: {stored_export}")
                if zx_state["posts"] != [{"scope": "all"}]:
                    raise AssertionError(f"在线导出全部请求异常: {zx_state['posts']}")
                export_page.wait_for_selector(
                    '[data-zone-export-account="t1"][data-zone-export-account-state="discovering"]',
                    timeout=8_000,
                )
                discovering_text = export_modal.inner_text()
                if (
                    "正在读取账号域名列表" not in discovering_text
                    or "账号读取明细" not in discovering_text
                    or "已读取 0/1 个账号" not in discovering_text
                ):
                    raise AssertionError(
                        f"导出账号发现阶段展示异常: {discovering_text[:400]}"
                    )
                if not export_modal.locator(
                    "button[aria-label*='关闭']"
                ).first.is_disabled():
                    raise AssertionError("导出进行中关闭按钮应禁用")
                if not export_modal.locator("[data-zone-export-cancel]").is_enabled():
                    raise AssertionError("导出进行中应允许取消")
                if not export_page.evaluate(
                    "document.activeElement && document.activeElement.closest('.zone-export-modal') !== null"
                ):
                    raise AssertionError("导出弹窗打开后焦点未进入弹窗")
                export_page.keyboard.press("Escape")
                export_page.wait_for_timeout(100)
                if (
                    export_modal.count() != 1
                    or "暂不能关闭" not in export_modal.inner_text()
                ):
                    raise AssertionError("导出进行中 Esc 应被阻止并提示")
                export_page.wait_for_function(
                    "document.querySelector('[data-zone-export-dialog]')?.getAttribute('data-zone-export-status') === 'running'",
                    timeout=10_000,
                )
                running_text = export_modal.inner_text()
                if (
                    "正在导出域名详细信息" not in running_text
                    or "并发 4" not in running_text
                    or "邮箱转发读取失败" not in running_text
                    or "synced_at" not in running_text
                    or "exported_at" not in running_text
                    or export_modal.locator(
                        '[data-zone-export-slot="active"]'
                    ).count()
                    != 1
                    or export_modal.locator("[data-zone-export-progress]").get_attribute(
                        "aria-valuetext"
                    )
                    != "已完成 1/3 个域名"
                ):
                    raise AssertionError(f"导出运行中状态异常: {running_text[:500]}")
                export_page.screenshot(
                    path=os.path.join(shots, "zones_export_running_1440.png")
                )

                zx_state["hold"] = False
                export_page.wait_for_selector(
                    '[data-zone-export-outcome="partial"]', timeout=10_000
                )
                partial_export_text = export_modal.inner_text()
                if (
                    "部分完成：成功 2 个，失败 1 个" not in partial_export_text
                    or "可重试" not in partial_export_text
                    or "HTTP 429" not in partial_export_text
                ):
                    raise AssertionError(
                        f"导出部分失败内容异常: {partial_export_text[:500]}"
                    )
                if "重试失败项（1）" not in export_modal.locator(
                    "[data-zone-export-retry]"
                ).inner_text():
                    raise AssertionError("导出部分失败缺少重试失败项按钮")
                with export_page.expect_download() as partial_download_info:
                    export_modal.locator("[data-zone-export-download]").click()
                partial_dl = partial_download_info.value
                if partial_dl.suggested_filename != "zones_detail_all_20261225-100002.csv":
                    raise AssertionError(
                        f"在线导出部分文件下载名异常: {partial_dl.suggested_filename}"
                    )
                with open(partial_dl.path(), "r", encoding="utf-8-sig") as handle:
                    partial_rows = list(csv.DictReader(io.StringIO(handle.read())))
                if (
                    len(partial_rows) != 3
                    or list(partial_rows[0].keys()) != DETAIL_CSV_FIELDNAMES
                    or [row["name"] for row in partial_rows]
                    != ["alpha.example.com", "beta.example.com", "gamma.example.com"]
                    or any(row["source"] != "online_live" for row in partial_rows)
                    or partial_rows[1]["email_routing_error"]
                    != "读取 catch-all 规则失败: HTTP 403"
                    or "HTTP 429" not in partial_rows[2]["error"]
                    or partial_rows[0]["error"] != ""
                    or not partial_rows[0]["exported_at"]
                    or not partial_rows[1]["synced_at"]
                ):
                    raise AssertionError(f"在线导出部分 CSV 内容异常: {partial_rows}")
                export_page.wait_for_function(
                    "document.querySelector('[data-zone-export-download-note]')?.textContent.includes('含 1 行错误行')",
                    timeout=5_000,
                )
                export_modal.locator("[data-zone-export-retry]").click()
                export_page.wait_for_function(
                    "document.querySelector('[data-zone-export-dialog]')?.getAttribute('data-zone-export-status') === 'done'",
                    timeout=10_000,
                )
                if (
                    ("retry", stored_export) not in zx_state["actions"]
                    or "第 2 轮" not in export_modal.inner_text()
                    or export_modal.locator("[data-zone-export-retry]").count() != 0
                ):
                    raise AssertionError("导出重试后状态或轮次异常")
                with export_page.expect_download() as done_download_info:
                    export_modal.locator("[data-zone-export-download]").click()
                done_dl = done_download_info.value
                if done_dl.suggested_filename != "zones_detail_all_20261225-100004.csv":
                    raise AssertionError(f"在线导出完成下载名异常: {done_dl.suggested_filename}")
                with open(done_dl.path(), "r", encoding="utf-8-sig") as handle:
                    done_rows = list(csv.DictReader(io.StringIO(handle.read())))
                if len(done_rows) != 3 or any(row["error"] for row in done_rows):
                    raise AssertionError(f"在线导出重试后 CSV 仍有错误行: {done_rows}")
                export_modal.locator("[data-zone-export-close]").click()
                export_page.wait_for_selector(
                    "[data-zone-export-dialog]", state="detached", timeout=5_000
                )
                if (
                    export_page.evaluate(
                        "sessionStorage.getItem('cf-zone-export-task')"
                    )
                    is not None
                ):
                    raise AssertionError("终态关闭后未清理导出任务标识")

                # 取消导出：不可下载，保留已完成条目在最后快照中。
                zx_state["scenario"] = "cancel"
                zx_state["hold"] = True
                header_split.locator(".split-button-main").click()
                export_page.wait_for_selector(
                    "[data-zone-export-dialog]", timeout=10_000
                )
                export_modal = export_page.locator("[data-zone-export-dialog]")
                export_page.wait_for_function(
                    "document.querySelector('[data-zone-export-dialog]')?.getAttribute('data-zone-export-status') === 'running'",
                    timeout=10_000,
                )
                cancel_export_id = export_page.evaluate(
                    "sessionStorage.getItem('cf-zone-export-task')"
                )
                export_modal.locator("[data-zone-export-cancel]").click()
                export_page.wait_for_function(
                    "document.querySelector('[data-zone-export-dialog]')?.getAttribute('data-zone-export-status') === 'cancelled'",
                    timeout=10_000,
                )
                cancelled_export_text = export_modal.inner_text()
                if (
                    "导出已取消" not in cancelled_export_text
                    or "已取消" not in cancelled_export_text
                    or export_modal.locator("[data-zone-export-download]").count() != 0
                    or ("cancel", cancel_export_id) not in zx_state["actions"]
                ):
                    raise AssertionError(
                        f"导出取消结果异常: {cancelled_export_text[:400]}"
                    )
                export_modal.locator("[data-zone-export-close]").click()
                export_page.wait_for_selector(
                    "[data-zone-export-dialog]", state="detached", timeout=5_000
                )

                # 刷新恢复与 404 失效：保留最后快照并清理标识，不重复提交。
                zx_state["scenario"] = "restore"
                zx_state["hold"] = True
                posts_before_restore = len(zx_state["posts"])
                header_split.locator(".split-button-main").click()
                export_page.wait_for_selector(
                    "[data-zone-export-dialog]", timeout=10_000
                )
                export_page.wait_for_function(
                    "document.querySelector('[data-zone-export-dialog]')?.getAttribute('data-zone-export-status') === 'running'",
                    timeout=10_000,
                )
                restore_export_id = export_page.evaluate(
                    "sessionStorage.getItem('cf-zone-export-task')"
                )
                export_page.reload(wait_until="networkidle")
                export_page.wait_for_function(
                    "document.querySelector('[data-zone-export-dialog]')?.getAttribute('data-zone-export-status') === 'running'",
                    timeout=10_000,
                )
                restored_export_modal = export_page.locator(
                    "[data-zone-export-dialog]"
                )
                if (
                    restored_export_modal.get_attribute("data-zone-export-id")
                    != restore_export_id
                ):
                    raise AssertionError("刷新页面后未恢复导出弹窗与任务标识")
                zx_state["missing"].add(restore_export_id)
                export_page.wait_for_selector(
                    "[data-zone-export-expired]", timeout=10_000
                )
                expired_export_text = restored_export_modal.inner_text()
                if (
                    "导出任务已失效" not in expired_export_text
                    or restored_export_modal.locator("[data-zone-export-item]").count()
                    != 3
                ):
                    raise AssertionError(
                        f"导出 404 失效态未保留最后快照: {expired_export_text[:400]}"
                    )
                if (
                    export_page.evaluate(
                        "sessionStorage.getItem('cf-zone-export-task')"
                    )
                    is not None
                ):
                    raise AssertionError("导出 404 失效后未清理任务标识")
                if len(zx_state["posts"]) != posts_before_restore + 1:
                    raise AssertionError("导出 404 失效后不应重复提交任务")
                restored_export_modal.locator("[data-zone-export-close]").click()
                export_page.wait_for_selector(
                    "[data-zone-export-dialog]", state="detached", timeout=5_000
                )

                # 所选域名在线导出：请求条目来自勾选行。
                zx_state["scenario"] = "selected_ok"
                zx_state["hold"] = False
                export_page.locator(
                    '[data-zone-row="beta.example.com"] .check-cell input'
                ).check()
                export_page.wait_for_selector(".zones-bulk-bar", timeout=5_000)
                selected_export_split = export_page.locator(
                    '.zones-bulk-bar [data-split-button="zones-export-selected"]'
                )
                selected_export_split.locator(".split-button-main").click()
                export_page.wait_for_selector(
                    "[data-zone-export-dialog]", timeout=10_000
                )
                export_page.wait_for_function(
                    "document.querySelector('[data-zone-export-dialog]')?.getAttribute('data-zone-export-status') === 'done'",
                    timeout=10_000,
                )
                if zx_state["posts"][-1] != {
                    "scope": "selected",
                    "items": [{"account": "t1", "zone_id": "zb1"}],
                }:
                    raise AssertionError(
                        f"所选域名在线导出请求异常: {zx_state['posts'][-1]}"
                    )
                selected_export_modal = export_page.locator(
                    "[data-zone-export-dialog]"
                )
                with export_page.expect_download() as selected_dl_info:
                    selected_export_modal.locator("[data-zone-export-download]").click()
                selected_dl = selected_dl_info.value
                if not selected_dl.suggested_filename.startswith(
                    "zones_detail_selected_"
                ):
                    raise AssertionError(
                        f"所选域名在线导出文件名异常: {selected_dl.suggested_filename}"
                    )
                with open(selected_dl.path(), "r", encoding="utf-8-sig") as handle:
                    selected_online_rows = list(csv.DictReader(io.StringIO(handle.read())))
                if (
                    len(selected_online_rows) != 1
                    or selected_online_rows[0]["name"] != "beta.example.com"
                    or selected_online_rows[0]["source"] != "online_live"
                ):
                    raise AssertionError(
                        f"所选域名在线导出 CSV 异常: {selected_online_rows}"
                    )
                selected_export_modal.locator("[data-zone-export-close]").click()
                export_page.wait_for_selector(
                    "[data-zone-export-dialog]", state="detached", timeout=5_000
                )
                export_page.locator(".zones-bulk-bar").get_by_role(
                    "button", name="清除", exact=True
                ).click()

                # 1024 视口下 split button 菜单保持在视口内且不撑宽页面。
                export_page.set_viewport_size({"width": 1024, "height": 900})
                export_page.wait_for_timeout(100)
                header_toggle.click()
                header_split.locator(".split-button-menu").wait_for(timeout=5_000)
                menu_metrics = export_page.evaluate(
                    """() => {
                      const menu = document.querySelector('[data-split-button="zones-export-all"] .split-button-menu');
                      const box = menu.getBoundingClientRect();
                      return {
                        left: box.left,
                        right: box.right,
                        viewport: window.innerWidth,
                        pageOverflow: document.documentElement.scrollWidth - window.innerWidth,
                      };
                    }"""
                )
                if (
                    menu_metrics["left"] < -1
                    or menu_metrics["right"] > menu_metrics["viewport"] + 1
                    or menu_metrics["pageOverflow"] > 1
                ):
                    raise AssertionError(f"1024 导出菜单溢出: {menu_metrics}")
                export_page.keyboard.press("Escape")
            finally:
                export_page.close()
                ZONES["items"] = zx_saved_zone_items
                ZONES["total"] = zx_saved_zone_total
                directory_state.update(zx_saved_directory_state)
                if export_section_errors:
                    errors.extend(export_section_errors[:3])

            # 网站拨测：空态、添加与批量导入、设置、运行/历史/筛选/导出、取消、刷新恢复与 404 失效、窄屏卡片。
            probe_errors: list[str] = []
            probe_page = browser.new_page(viewport={"width": 1440, "height": 1000})
            probe_page.on(
                "pageerror",
                lambda exc: probe_errors.append(f"site probe pageerror: {exc}"),
            )

            def probe_console(msg) -> None:
                if msg.type != "error":
                    return
                if (
                    expected_resource_errors["remaining"] > 0
                    and "Failed to load resource" in msg.text
                ):
                    expected_resource_errors["remaining"] -= 1
                    return
                probe_errors.append(f"site probe console-{msg.type}: {msg.text}")

            probe_page.on("console", probe_console)
            probe_page.route("**/api/v1/**", api)
            site_probe_state["items"].clear()
            site_probe_state["histories"].clear()
            site_probe_state["runs"].clear()
            site_probe_state["active_run_id"] = None
            site_probe_state["latest_run"] = None
            site_probe_state["seq"] = 0
            site_probe_state["settings"] = {
                "schedule_enabled": False,
                "schedule_interval_minutes": 60,
                "egress_mode": "direct",
                "doh_provider": "cloudflare",
                "probe_mode": "head",
                "updated_at": "2026-12-24T00:00:00.000+00:00",
            }
            site_probe_state["proxies"] = []
            site_probe_state["proxy_seq"] = 0
            site_probe_state["requests"].clear()
            probe_page.goto(f"{base}/probes", wait_until="networkidle")
            probe_page.wait_for_selector("[data-site-probes-page]", timeout=10_000)
            if not probe_page.get_by_text("还没有拨测站点", exact=True).is_visible():
                raise AssertionError("网站拨测空态文案缺失")
            if not probe_page.locator(
                '.sidebar .nav-link[aria-current="page"]', has_text="网站拨测"
            ).count():
                raise AssertionError("侧栏网站拨测未高亮")
            probe_page.screenshot(
                path=os.path.join(shots, "site_probes_empty_1440.png")
            )

            # 添加单个站点。
            probe_page.locator("[data-site-probe-add-trigger]").click()
            probe_page.wait_for_selector(".site-probe-add-modal", timeout=10_000)
            add_modal = probe_page.locator(".site-probe-add-modal")
            add_modal.locator("#site-probe-host").fill("Example.COM")
            add_modal.locator("#site-probe-note").fill("主站")
            add_modal.get_by_role("button", name="添加站点", exact=True).click()
            probe_page.wait_for_selector(
                ".site-probe-add-modal", state="detached", timeout=5_000
            )
            probe_page.wait_for_selector('[data-site-row="example.com"]', timeout=5_000)
            example_row = probe_page.locator('[data-site-row="example.com"]')
            if "主站" not in example_row.inner_text() or "未拨测" not in example_row.inner_text():
                raise AssertionError("新增站点行内容异常")

            # 打开新增弹窗测试单站 400 错误提示。
            probe_page.locator("[data-site-probe-add-trigger]").click()
            probe_page.wait_for_selector(".site-probe-add-modal", timeout=10_000)
            add_modal = probe_page.locator(".site-probe-add-modal")
            add_modal.locator("#site-probe-host").fill("bad host")
            expected_resource_errors["remaining"] += 1
            add_modal.get_by_role("button", name="添加站点", exact=True).click()
            add_modal.locator(".inline-warning").wait_for(timeout=5_000)
            if "主机名格式错误" not in add_modal.locator(".inline-warning").inner_text():
                raise AssertionError("新增站点错误提示未展示服务端 detail")
            add_modal.get_by_role("button", name="取消", exact=True).click()
            probe_page.wait_for_selector(
                ".site-probe-add-modal", state="detached", timeout=5_000
            )

            # 批量导入：粘贴 + 结果统计 + 无效条目明细。
            probe_page.locator("[data-site-probe-add-trigger]").click()
            probe_page.wait_for_selector(".site-probe-add-modal", timeout=10_000)
            add_modal = probe_page.locator(".site-probe-add-modal")
            add_modal.get_by_role("tab", name="批量导入").click()
            add_modal.locator("#site-probe-bulk-content").fill(
                "example.com\nshop.example.net\ndown.example.org\ndns.example.org\n"
                "probe.example.org\nbad host\n"
            )
            add_modal.get_by_role("button", name="开始导入", exact=True).click()
            add_modal.locator("[data-site-probe-import-result]").wait_for(
                timeout=5_000
            )
            import_text = add_modal.locator("[data-site-probe-import-result]").inner_text()
            if "新增 4" not in import_text or "已存在 1" not in import_text or "无效 1" not in import_text:
                raise AssertionError(f"批量导入统计异常: {import_text}")
            if "bad host" not in import_text:
                raise AssertionError("批量导入未展示无效条目")
            # 文件导入：隐藏文件输入设置 .csv 文件并导入。
            add_modal.locator('input[type="file"]').set_input_files(
                {
                    "name": "probe_sites.csv",
                    "mimeType": "text/csv",
                    "buffer": b"file.example.com\nbad csv host\n",
                }
            )
            probe_page.wait_for_function(
                "document.querySelector('#site-probe-bulk-content')?.value.includes('file.example.com')",
                timeout=5_000,
            )
            add_modal.get_by_role("button", name="开始导入", exact=True).click()
            probe_page.wait_for_function(
                "document.querySelector('[data-site-probe-import-result]')?.textContent?.includes('新增 1')",
                timeout=5_000,
            )
            add_modal.get_by_role("button", name="完成", exact=True).click()
            probe_page.wait_for_selector(
                ".site-probe-add-modal", state="detached", timeout=5_000
            )
            probe_page.wait_for_function(
                "document.querySelectorAll('[data-site-row]').length === 6",
                timeout=10_000,
            )
            if probe_page.locator(".site-probe-metric.is-ok strong").inner_text() != "0":
                raise AssertionError("初始正常计数应为 0")
            probe_page.screenshot(
                path=os.path.join(shots, "site_probes_table_1440.png")
            )

            # 搜索、清空、结论筛选与列宽持久化。
            probe_page.get_by_label("搜索站点").fill("shop")
            probe_page.wait_for_function(
                "document.querySelectorAll('[data-site-row]').length === 1"
                " && !!document.querySelector('[data-site-row=\"shop.example.net\"]')",
                timeout=5_000,
            )
            probe_page.get_by_role("button", name="清空搜索", exact=True).click()
            probe_page.wait_for_function(
                "document.querySelectorAll('[data-site-row]').length === 6",
                timeout=5_000,
            )
            probe_page.get_by_label("结论筛选").select_option("untested")
            probe_page.wait_for_function(
                "document.querySelectorAll('[data-site-row]').length === 6",
                timeout=5_000,
            )
            probe_page.get_by_label("结论筛选").select_option("all")

            # 拨测条件筛选：按备注/站点条件过滤并移除 chip。
            probe_condition_trigger = probe_page.locator(
                ".site-probe-toolbar .filter-trigger"
            )
            probe_condition_trigger.click()
            probe_condition_panel = probe_page.locator(
                ".popover-panel.filter-conditions-panel"
            )
            probe_condition_panel.wait_for(state="visible", timeout=5_000)
            probe_condition_panel.get_by_label("第 1 条筛选值").fill("shop")
            probe_condition_panel.get_by_role(
                "button", name="应用筛选", exact=True
            ).click()
            probe_condition_panel.wait_for(state="detached", timeout=5_000)
            probe_page.wait_for_function(
                "document.querySelectorAll('[data-site-row]').length === 1"
                " && !!document.querySelector('[data-site-row=\"shop.example.net\"]')",
                timeout=5_000,
            )
            probe_chips = probe_page.locator(".site-probes-panel .table-chips-row")
            if "站点 包含 shop" not in probe_chips.inner_text():
                raise AssertionError(f"拨测条件 chips 异常: {probe_chips.inner_text()}")
            probe_chips.get_by_role(
                "button", name="移除筛选：站点 包含 shop", exact=True
            ).click()
            probe_page.wait_for_function(
                "document.querySelectorAll('[data-site-row]').length === 6",
                timeout=5_000,
            )
            if probe_page.locator(".site-probes-panel .table-chips-row").count() != 0:
                raise AssertionError("移除拨测条件后 chips 行未隐藏")
            probe_page.locator('.col-resizer[data-column="host"]').focus()
            probe_page.keyboard.press("ArrowRight")
            probe_page.wait_for_timeout(80)
            stored_widths = probe_page.evaluate(
                "JSON.parse(localStorage.getItem('cf-site-probes-cols') || '{}')"
            )
            if (stored_widths.get("widths") or {}).get("host", 0) < 178:
                raise AssertionError(f"列宽未写入 localStorage: {stored_widths}")
            probe_page.locator('.col-resizer[data-column="host"]').focus()
            probe_page.keyboard.press("Enter")
            probe_page.wait_for_timeout(60)
            layout_issues = probe_page.evaluate(
                """() => {
                  const bad = [];
                  document.querySelectorAll('.site-probe-table thead th').forEach((th, index) => {
                    const res = th.querySelector('.col-resizer');
                    if (!res) return;
                    const r = res.getBoundingClientRect();
                    const b = th.getBoundingClientRect();
                    if (r.right > b.right + 1 || r.bottom > b.bottom + 1) {
                      bad.push(`resizer:${index}`);
                    }
                  });
                  document.querySelectorAll('.site-probe-table tbody td').forEach((td, index) => {
                    const box = td.getBoundingClientRect();
                    const child = td.querySelector('.site-probe-host-cell, .site-probe-verdict-cell, .site-probe-failure-cell, .site-probe-value');
                    if (!child) return;
                    const r = child.getBoundingClientRect();
                    if (r.right > box.right + 1) bad.push(`cell:${index}`);
                  });
                  return bad;
                }"""
            )
            if layout_issues:
                raise AssertionError(f"拨测表格单元格越界: {layout_issues[:6]}")

            assert_table_baseline(probe_page, ".site-probe-table")
            probe_display_trigger = probe_page.locator(
                ".site-probe-toolbar [data-table-display-trigger]"
            )
            probe_display_trigger.click()
            probe_panel = probe_page.locator(".popover-panel.display-panel")
            probe_panel.wait_for(state="visible", timeout=5_000)
            if [
                text.strip()
                for text in probe_panel.locator('[role="tab"]').all_inner_texts()
            ] != ["显示列", "列顺序", "列宽"]:
                raise AssertionError("拨测表显示选项页签异常")
            home_checkbox = probe_panel.locator(
                ".display-item", has_text="首页"
            ).locator("input[type=checkbox]")
            home_checkbox.uncheck()
            probe_page.wait_for_timeout(80)
            if (
                probe_page.locator(".site-probe-table thead th .th-label")
                .filter(has_text="首页")
                .count()
                != 0
            ):
                raise AssertionError("拨测表隐藏首页列后表头仍存在")
            if json.loads(
                probe_page.evaluate("localStorage.getItem('cf-site-probes-cols')")
            )["columns"].get("home") is not False:
                raise AssertionError("拨测表列隐藏未持久化")
            home_checkbox.check()
            probe_page.wait_for_timeout(80)
            if (
                probe_page.locator(".site-probe-table thead th .th-label")
                .filter(has_text="首页")
                .count()
                != 1
            ):
                raise AssertionError("拨测表重新显示首页列失败")
            probe_panel.get_by_role("tab", name="列顺序", exact=True).click()
            probe_panel.get_by_role("button", name="下移站点", exact=True).click()
            probe_order_keys = probe_page.locator(
                ".site-probe-table thead th[data-column-key]"
            ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
            if probe_order_keys[:2] != ["verdict", "host"]:
                raise AssertionError(f"拨测表列顺序调整异常: {probe_order_keys}")
            probe_panel.get_by_role(
                "button", name="恢复默认列顺序", exact=True
            ).click()
            probe_page.wait_for_timeout(60)
            probe_panel.get_by_role("button", name="完成", exact=True).click()
            probe_panel.wait_for(state="detached", timeout=5_000)
            probe_page.wait_for_timeout(60)

            # 设置弹窗：默认值、探测方式、拨测代理快捷填入/连接测试/保存前校验与保存。
            probe_page.locator("[data-site-probe-settings-trigger]").click()
            probe_page.wait_for_selector(".site-probe-settings-modal", timeout=10_000)
            settings_modal = probe_page.locator(".site-probe-settings-modal")
            if settings_modal.get_by_label("启用定时自动拨测").is_checked():
                raise AssertionError("定时拨测默认应关闭")
            if settings_modal.get_by_label("定时间隔（分钟）").input_value() != "60":
                raise AssertionError("定时间隔默认应为 60")
            if settings_modal.get_by_label("出口模式").input_value() != "direct":
                raise AssertionError("出口模式默认应为直连")
            if settings_modal.get_by_label("探测方式").input_value() != "head":
                raise AssertionError("探测方式默认应为轻量 HEAD")
            if settings_modal.locator(".site-probe-proxy-item").count() != 0:
                raise AssertionError("拨测代理默认应为空")
            settings_modal.get_by_label("出口模式").select_option("proxy")
            settings_modal.locator(".inline-warning").wait_for(timeout=5_000)
            if "已选择“走拨测代理”" not in settings_modal.inner_text():
                raise AssertionError("设置弹窗缺少拨测代理不可用提示")
            settings_modal.get_by_role("button", name="保存设置", exact=True).click()
            probe_page.wait_for_function(
                "document.querySelector('.site-probe-settings-modal')?.textContent?.includes('至少需要一个启用的拨测代理')",
                timeout=5_000,
            )
            # 发现本机代理：只读候选、来源说明、逐个添加与已添加状态。
            settings_modal.locator("[data-site-probe-proxy-discover]").click()
            settings_modal.locator("[data-site-probe-discovered]").wait_for(
                timeout=5_000
            )
            discovered_text = settings_modal.locator(
                "[data-site-probe-discovered]"
            ).inner_text()
            if (
                "发现的本机代理" not in discovered_text
                or "已检查 4 个候选端口" not in discovered_text
                or "跳过 2 个" not in discovered_text
                or "运行时 API" not in discovered_text
                or "xray.exe" not in discovered_text
            ):
                raise AssertionError(f"本机代理发现结果展示异常: {discovered_text}")
            if settings_modal.locator(".site-probe-discovered-item").count() != 2:
                raise AssertionError("本机代理发现候选数量异常")
            if not any(
                method == "GET" and path == "/api/v1/site-probes/proxy/discover"
                for method, path, _payload in site_probe_state["requests"]
            ):
                raise AssertionError("未调用本机代理发现接口")
            settings_modal.locator(
                '[data-discovered-proxy="http://127.0.0.1:7897"] button'
            ).click()
            if settings_modal.locator(".site-probe-proxy-item").count() != 1:
                raise AssertionError("添加发现的本机代理后列表未更新")
            if not settings_modal.locator(
                '[data-discovered-proxy="http://127.0.0.1:7897"] button'
            ).is_disabled():
                raise AssertionError("已添加的发现候选未显示为已添加")
            # 快捷填入与粘贴带凭据地址，界面只显示脱敏地址。
            settings_modal.get_by_role(
                "button", name="v2rayN HTTP 10809", exact=True
            ).click()
            if settings_modal.locator(".site-probe-proxy-item").count() != 2:
                raise AssertionError("快捷填入本地代理后列表未更新")
            settings_modal.locator("#site-probe-proxy-add-url").fill(
                "http://user:secret@127.0.0.1:7890"
            )
            settings_modal.locator(".site-probe-proxy-add-row").get_by_role(
                "button", name="添加", exact=True
            ).click()
            if settings_modal.locator(".site-probe-proxy-item").count() != 3:
                raise AssertionError("添加带凭据拨测代理后列表数量不符")
            settings_text = settings_modal.inner_text()
            if "secret" in settings_text or "http://127.0.0.1:7890" not in settings_text:
                raise AssertionError("拨测代理地址未脱敏展示或缺少地址")
            settings_modal.get_by_role(
                "button", name="测试连通性", exact=True
            ).click()
            settings_modal.locator(".site-probe-proxy-test.is-ok").first.wait_for(
                timeout=5_000
            )
            if "可用" not in settings_modal.locator(
                ".site-probe-proxy-test"
            ).first.inner_text():
                raise AssertionError("拨测代理连通性测试结果未展示")
            # 单项开关切换后保存。
            settings_modal.locator(".site-probe-proxy-item .switch").nth(0).click()
            if settings_modal.locator(
                ".site-probe-proxy-item input[type=checkbox]"
            ).nth(0).is_checked():
                raise AssertionError("拨测代理单项开关未关闭")
            settings_modal.locator(".site-probe-proxy-item .switch").nth(0).click()
            settings_modal.get_by_label("探测方式").select_option("standard")
            settings_modal.get_by_label("DoH 主解析器").select_option("google")
            settings_modal.locator(".switch-row .switch").click()
            if not settings_modal.get_by_label("启用定时自动拨测").is_checked():
                raise AssertionError("点击开关后定时拨测未勾选")
            settings_modal.get_by_label("定时间隔（分钟）").fill("15")
            settings_modal.get_by_role("button", name="保存设置", exact=True).click()
            probe_page.wait_for_selector(
                ".site-probe-settings-modal", state="detached", timeout=5_000
            )
            probe_page.wait_for_function(
                "document.querySelector('.site-probe-status-lines')?.textContent?.includes('每 15 分钟')",
                timeout=5_000,
            )
            status_text = probe_page.locator(".site-probe-status-lines").inner_text()
            if "标准（GET）" not in status_text or "走拨测代理（3/3 启用）" not in status_text:
                raise AssertionError(f"拨测摘要未显示探测方式或代理状态: {status_text}")
            settings_saved = site_probe_state["settings"]
            if (
                not settings_saved["schedule_enabled"]
                or settings_saved["doh_provider"] != "google"
                or settings_saved["probe_mode"] != "standard"
                or settings_saved["egress_mode"] != "proxy"
            ):
                raise AssertionError(f"设置未保存: {settings_saved}")
            if len(site_probe_state["proxies"]) != 3:
                raise AssertionError(
                    f"拨测代理未保存: {site_probe_state['proxies']}"
                )
            if "secret" in status_text:
                raise AssertionError("拨测摘要泄露代理凭据")

            # 正常轮次：运行面板、终态、结论计数、筛选、排序与导出。
            site_probe_state["run_scenario"] = "normal"
            probe_page.locator("[data-site-probe-run-all]").click()
            probe_page.wait_for_selector("[data-site-probe-run]", timeout=10_000)
            probe_page.wait_for_selector(
                '[data-site-probe-run][data-run-status="done"]', timeout=10_000
            )
            probe_page.wait_for_function(
                "document.querySelector('[data-site-row=\"shop.example.net\"]')?.getAttribute('data-site-verdict') === 'suspected_suspended'",
                timeout=10_000,
            )
            expected_verdicts = {
                "example.com": "ok",
                "shop.example.net": "suspected_suspended",
                "down.example.org": "web_unreachable",
                "dns.example.org": "dns_error",
                "probe.example.org": "probe_error",
                "file.example.com": "ok",
            }
            for host, verdict in expected_verdicts.items():
                attr = probe_page.locator(f'[data-site-row="{host}"]').get_attribute(
                    "data-site-verdict"
                )
                if attr != verdict:
                    raise AssertionError(f"{host} 结论异常: {attr} != {verdict}")
            if probe_page.locator(".site-probe-metric.is-ok strong").inner_text() != "2":
                raise AssertionError("正常计数应为 2")
            if probe_page.locator(".site-probe-metric.is-suspected strong").inner_text() != "1":
                raise AssertionError("疑似停止解析计数应为 1")
            if "连续异常 1 次" not in probe_page.locator(
                '[data-site-row="shop.example.net"]'
            ).inner_text():
                raise AssertionError("连续异常计数缺失")
            run_panel_text = probe_page.locator(".site-probe-run-panel").inner_text()
            if run_panel_text.find("拨测完成") < 0:
                raise AssertionError("轮次完成态文案缺失")
            if "方式：标准（GET）" not in run_panel_text:
                raise AssertionError("运行面板未显示探测方式")
            probe_page.screenshot(
                path=os.path.join(shots, "site_probes_run_done_1440.png")
            )

            probe_page.get_by_label("结论筛选").select_option("suspected_suspended")
            probe_page.wait_for_function(
                "document.querySelectorAll('[data-site-row]').length === 1"
                " && !!document.querySelector('[data-site-row=\"shop.example.net\"]')",
                timeout=5_000,
            )
            probe_page.get_by_label("结论筛选").select_option("all")
            probe_page.get_by_label("仅看异常").check()
            probe_page.wait_for_function(
                "document.querySelectorAll('[data-site-row]').length === 4",
                timeout=5_000,
            )
            probe_page.get_by_label("仅看异常").uncheck()
            probe_page.wait_for_function(
                "document.querySelectorAll('[data-site-row]').length === 6",
                timeout=5_000,
            )

            site_header_button = probe_page.locator(
                ".site-probe-table thead th button", has_text="站点"
            ).first
            site_header_button.click()
            probe_page.wait_for_timeout(80)
            first_row = probe_page.locator("[data-site-row]").first.get_attribute(
                "data-site-row"
            )
            if first_row != "dns.example.org":
                raise AssertionError(f"站点升序排序异常: {first_row}")
            site_header_button.click()
            probe_page.wait_for_timeout(80)
            first_row = probe_page.locator("[data-site-row]").first.get_attribute(
                "data-site-row"
            )
            if first_row != "shop.example.net":
                raise AssertionError(f"站点降序排序异常: {first_row}")
            probe_page.get_by_role("button", name="重置排序", exact=True).click()
            probe_page.wait_for_timeout(80)

            with probe_page.expect_download() as probe_download_info:
                probe_page.locator("[data-site-probe-export]").click()
            probe_download = probe_download_info.value
            if not probe_download.suggested_filename.startswith(
                "site_probe_results_"
            ) or not probe_download.suggested_filename.endswith(".csv"):
                raise AssertionError(
                    f"拨测导出文件名异常: {probe_download.suggested_filename}"
                )
            probe_csv_path = probe_download.path()
            with open(probe_csv_path, encoding="utf-8-sig", newline="") as csv_handle:
                exported_rows = list(csv.DictReader(csv_handle))
            if len(exported_rows) != 6:
                raise AssertionError(f"拨测导出条数异常: {len(exported_rows)}")
            exported_shop = next(
                row for row in exported_rows if row["host"] == "shop.example.net"
            )
            if exported_shop["verdict"] != "疑似停止解析":
                raise AssertionError(f"拨测导出结论异常: {exported_shop}")
            if "domain is parked" not in exported_shop["reasons"]:
                raise AssertionError("拨测导出缺少原因摘要")
            if exported_shop.get("probe_mode") != "standard":
                raise AssertionError(f"拨测导出缺少探测方式: {exported_shop}")

            # 历史弹窗。
            probe_page.locator('[data-site-row="shop.example.net"]').get_by_role(
                "button", name="历史", exact=True
            ).click()
            probe_page.wait_for_selector(".site-probe-history-modal", timeout=10_000)
            history_modal = probe_page.locator(".site-probe-history-modal")
            history_modal.locator(".site-probe-history-table tbody tr").first.wait_for(
                timeout=5_000
            )
            history_text = history_modal.inner_text()
            if (
                "疑似停止解析" not in history_text
                or "domain is parked" not in history_text
                or "标准（GET）" not in history_text
            ):
                raise AssertionError(f"历史弹窗内容异常: {history_text[:300]}")
            probe_page.screenshot(
                path=os.path.join(shots, "site_probes_history_1440.png")
            )
            history_modal.locator('header button[aria-label="关闭"]').click()
            probe_page.wait_for_selector(
                ".site-probe-history-modal", state="detached", timeout=5_000
            )

            # 编辑备注与启用状态、批量启用、单条移除确认。
            probe_page.locator('[data-site-row="file.example.com"]').get_by_role(
                "button", name="编辑", exact=True
            ).click()
            probe_page.wait_for_selector(".site-probe-edit-modal", timeout=10_000)
            edit_modal = probe_page.locator(".site-probe-edit-modal")
            edit_modal.locator("#site-probe-edit-note").fill("文件导入")
            edit_modal.locator(".switch").click()
            if edit_modal.get_by_label("启用拨测").is_checked():
                raise AssertionError("点击编辑弹窗开关后应取消启用")
            edit_modal.get_by_role("button", name="保存修改", exact=True).click()
            probe_page.wait_for_selector(
                ".site-probe-edit-modal", state="detached", timeout=5_000
            )
            file_site = next(
                item
                for item in site_probe_state["items"]
                if item["host"] == "file.example.com"
            )
            if file_site["enabled"] or file_site["note"] != "文件导入":
                raise AssertionError(f"编辑站点未保存: {file_site}")
            probe_page.locator('[data-site-row="file.example.com"] input[type="checkbox"]').check()
            probe_page.locator(".site-probe-bulk-bar").wait_for(timeout=5_000)
            probe_page.locator(".site-probe-bulk-bar").get_by_role(
                "button", name="启用所选", exact=True
            ).click()
            probe_page.wait_for_timeout(250)
            if not file_site["enabled"]:
                raise AssertionError("批量启用未生效")
            probe_page.locator(".site-probe-bulk-bar").get_by_role(
                "button", name="清除", exact=True
            ).click()
            probe_page.locator(
                '[data-site-row="file.example.com"] button[aria-label="移出 file.example.com"]'
            ).click()
            remove_modal = probe_page.locator(".site-probe-remove-modal")
            remove_modal.wait_for(timeout=10_000)
            if "同时删除" not in remove_modal.inner_text() and "历史结果" not in remove_modal.inner_text():
                raise AssertionError("移除确认缺少历史删除提示")
            remove_modal.get_by_role("button", name="取消", exact=True).click()
            probe_page.wait_for_selector(
                ".site-probe-remove-modal", state="detached", timeout=5_000
            )
            probe_page.locator(
                '[data-site-row="file.example.com"] button[aria-label="移出 file.example.com"]'
            ).click()
            remove_modal.wait_for(timeout=10_000)
            remove_modal.get_by_role("button", name="移出 1 个站点", exact=True).click()
            probe_page.wait_for_selector(
                ".site-probe-remove-modal", state="detached", timeout=5_000
            )
            probe_page.wait_for_function(
                "document.querySelector('[data-site-row=\"file.example.com\"]') === null",
                timeout=10_000,
            )
            if any(item["host"] == "file.example.com" for item in site_probe_state["items"]):
                raise AssertionError("移除站点后 mock 列表仍存在")

            # 运行中刷新恢复，模拟服务重启 -> 轮次 404 失效提示与关闭快照。
            site_probe_state["run_scenario"] = "hold"
            probe_page.locator("[data-site-probe-run-all]").click()
            probe_page.wait_for_selector(
                '[data-site-probe-run][data-run-status="running"]', timeout=10_000
            )
            probe_page.wait_for_function(
                "document.querySelector('[data-site-probe-run]')?.textContent?.includes('当前处理')",
                timeout=8_000,
            )
            hold_run_id = site_probe_state["active_run_id"]
            if not hold_run_id:
                raise AssertionError("运行中轮次未记录 active_run_id")
            probe_page.reload(wait_until="networkidle")
            probe_page.wait_for_selector("[data-site-probes-page]", timeout=10_000)
            probe_page.wait_for_selector(
                '[data-site-probe-run][data-run-status="running"]', timeout=10_000
            )
            if "当前处理" not in probe_page.locator("[data-site-probe-run]").inner_text():
                raise AssertionError("刷新后未恢复运行中轮次进度")
            site_probe_state["active_run_id"] = None
            site_probe_state["stale_runs"].add(hold_run_id)
            expected_resource_errors["remaining"] += 1
            probe_page.wait_for_function(
                "document.querySelector('[data-site-probe-run]')?.textContent?.includes('轮次已失效')",
                timeout=8_000,
            )
            probe_page.get_by_role("button", name="关闭快照", exact=True).click()
            probe_page.wait_for_selector("[data-site-probe-run]", state="detached", timeout=5_000)

            # 取消进行中的轮次：已完成结果保留，状态终态为 cancelled。
            site_probe_state["run_scenario"] = "hold"
            probe_page.locator("[data-site-probe-run-all]").click()
            probe_page.wait_for_selector(
                '[data-site-probe-run][data-run-status="running"]', timeout=10_000
            )
            probe_page.wait_for_function(
                "document.querySelector('[data-site-probe-run]')?.textContent?.includes('当前处理')",
                timeout=8_000,
            )
            cancel_run_id = site_probe_state["active_run_id"]
            probe_page.get_by_role("button", name="取消拨测", exact=True).click()
            probe_page.wait_for_selector(
                '[data-site-probe-run][data-run-status="cancelled"]', timeout=10_000
            )
            if "拨测已取消" not in probe_page.locator("[data-site-probe-run]").inner_text():
                raise AssertionError("取消后终态文案异常")
            cancelled_run = site_probe_state["runs"][cancel_run_id]["snapshot"]
            if cancelled_run["status"] != "cancelled" or not site_probe_state["latest_run"] or site_probe_state["latest_run"]["status"] != "cancelled":
                raise AssertionError("取消轮次未收敛为 cancelled 并写入最近轮次")
            if site_probe_state["active_run_id"] is not None:
                raise AssertionError("取消后 active_run_id 未清空")
            probe_page.get_by_role("button", name="关闭结果", exact=True).click()
            probe_page.wait_for_selector("[data-site-probe-run]", state="detached", timeout=5_000)

            # 390/1024 窄屏卡片、无页面横滚与设置弹窗不横滚。
            probe_page.set_viewport_size({"width": 390, "height": 900})
            probe_page.wait_for_timeout(150)
            if probe_page.locator(".site-probe-table-wrap").is_visible():
                raise AssertionError("390 网站拨测不应显示桌面表格")
            if not probe_page.locator(".site-probe-cards .zone-card").first.is_visible():
                raise AssertionError("390 网站拨测未切换为卡片")
            overflow = probe_page.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if overflow > 1:
                raise AssertionError(f"390 网站拨测页面横滚 {overflow}px")
            probe_page.screenshot(
                path=os.path.join(shots, "site_probes_390.png"), full_page=True
            )
            probe_page.locator("[data-site-probe-settings-trigger]").click()
            probe_page.wait_for_selector(".site-probe-settings-modal", timeout=10_000)
            settings_overflow = probe_page.evaluate(
                """() => {
                  const modal = document.querySelector('.site-probe-settings-modal');
                  return modal ? modal.scrollWidth - modal.clientWidth : 0;
                }"""
            )
            if settings_overflow > 1:
                raise AssertionError(f"390 拨测设置弹窗横滚 {settings_overflow}px")
            probe_page.locator(
                '.site-probe-settings-modal header button[aria-label="关闭"]'
            ).click()
            probe_page.wait_for_selector(
                ".site-probe-settings-modal", state="detached", timeout=5_000
            )
            probe_page.set_viewport_size({"width": 1440, "height": 1000})
            probe_page.close()
            if probe_errors:
                errors.extend(probe_errors[:3])

            # 域名管理页联动：勾选域名 -> 加入拨测清单 -> 打开网站拨测。
            previous_zones = [dict(item) for item in ZONES["items"]]
            ZONES["items"] = [
                {
                    "name": "linked-a.example.com",
                    "status": "active",
                    "id": "zla",
                    "name_servers": ["ns1.linked-a.example.com", "ns2.linked-a.example.com"],
                },
                {
                    "name": "linked-b.example.com",
                    "status": "active",
                    "id": "zlb",
                    "name_servers": ["ns1.linked-b.example.com", "ns2.linked-b.example.com"],
                },
            ]
            ZONES["total"] = len(ZONES["items"])
            directory_state["revision"] += 1
            directory_state["sync"] = None
            directory_state["zone_map"] = {}
            directory_state["account_state"] = {}
            link_errors: list[str] = []
            link_page = browser.new_page(viewport={"width": 1440, "height": 1000})
            link_page.on(
                "pageerror",
                lambda exc: link_errors.append(f"link pageerror: {exc}"),
            )
            link_page.route("**/api/v1/**", api)
            link_page.goto(f"{base}/zones", wait_until="networkidle")
            link_page.wait_for_selector("[data-zones-page]", timeout=10_000)
            link_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 2",
                timeout=10_000,
            )
            for host in ("linked-a.example.com", "linked-b.example.com"):
                link_page.locator(
                    f'[data-zone-row="{host}"] input[type="checkbox"]'
                ).check()
            link_page.locator(".zones-bulk-bar").get_by_role(
                "button", name="加入拨测", exact=True
            ).click()
            add_to_probes = link_page.locator(".add-to-probes-modal")
            add_to_probes.wait_for(timeout=10_000)
            if "不会立即拨测" not in add_to_probes.inner_text():
                raise AssertionError("加入拨测确认未说明仅加入清单")
            if "linked-a.example.com" not in add_to_probes.inner_text():
                raise AssertionError("加入拨测确认未列出所选域名")
            add_to_probes.get_by_role("button", name="加入清单", exact=True).click()
            add_to_probes.locator(".site-probe-import-result").wait_for(timeout=5_000)
            result_text = add_to_probes.inner_text()
            if "新增 2" not in result_text or "已存在 0" not in result_text:
                raise AssertionError(f"加入拨测结果统计异常: {result_text}")
            link_page.screenshot(
                path=os.path.join(shots, "zones_add_to_probes_1440.png")
            )
            add_to_probes.locator("[data-open-site-probes]").click()
            link_page.wait_for_function(
                "window.location.pathname === '/probes'", timeout=10_000
            )
            link_page.wait_for_selector("[data-site-probes-page]", timeout=10_000)
            link_page.wait_for_selector(
                '[data-site-row="linked-a.example.com"]', timeout=10_000
            )
            link_page.wait_for_selector(
                '[data-site-row="linked-b.example.com"]', timeout=10_000
            )
            link_page.close()
            ZONES["items"] = previous_zones
            ZONES["total"] = len(ZONES["items"])
            directory_state["revision"] += 1
            if link_errors:
                errors.extend(link_errors[:3])

            # 局域网口令：401 -> 口令页；错误口令提示；正确口令进入；刷新免输；页面修改口令。
            auth_password = "lan-test-pass"
            meta_state["requires_auth"] = True

            def api_auth(route) -> None:
                nonlocal auth_password
                request = route.request
                parsed = urlparse(request.url)
                if (
                    parsed.path.startswith("/api/v1/")
                    and request.headers.get("x-auth-token") != auth_password
                ):
                    route.fulfill(
                        status=401,
                        content_type="application/json",
                        body=json.dumps({"detail": "未授权"}),
                    )
                    return
                if parsed.path.endswith("/api/v1/auth/password"):
                    payload = request.post_data_json or {}
                    if payload.get("current_password") != auth_password:
                        route.fulfill(
                            status=400,
                            content_type="application/json",
                            body=json.dumps({"detail": "当前口令不正确"}),
                        )
                        return
                    new_password = str(payload.get("new_password") or "").strip()
                    if len(new_password) < 8:
                        route.fulfill(
                            status=400,
                            content_type="application/json",
                            body=json.dumps({"detail": "口令至少 8 个字符"}),
                        )
                        return
                    auth_password = new_password
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps({"ok": True, "requires_auth": True}),
                    )
                    return
                api(route)

            auth_errors: list[str] = []
            auth_page = browser.new_page(viewport={"width": 1440, "height": 900})
            auth_page.on(
                "pageerror", lambda exc: auth_errors.append(f"auth pageerror: {exc}")
            )

            def auth_console(msg) -> None:
                if msg.type == "error" and "Failed to load resource" not in msg.text:
                    auth_errors.append(f"auth console-{msg.type}: {msg.text}")

            auth_page.on("console", auth_console)
            auth_page.route("**/api/v1/**", api_auth)
            auth_page.goto(base, wait_until="networkidle")
            auth_page.wait_for_selector('input[type="password"]', timeout=10_000)
            if auth_page.locator(".app").count() != 0:
                raise AssertionError("口令页不应同时渲染主界面")
            auth_page.locator('input[type="password"]').fill("wrong-pass")
            auth_page.get_by_role("button", name="进入控制台", exact=True).click()
            auth_page.wait_for_selector("text=口令不正确，请重试", timeout=10_000)
            if auth_page.evaluate("localStorage.getItem('cf_token')") is not None:
                raise AssertionError("错误口令不应写入 localStorage")
            auth_page.screenshot(path=os.path.join(shots, "auth_gate_1440.png"))
            auth_page.locator('input[type="password"]').fill(auth_password)
            auth_page.get_by_role("button", name="进入控制台", exact=True).click()
            auth_page.wait_for_selector(".resource-pickers", timeout=10_000)
            if (
                auth_page.evaluate("localStorage.getItem('cf_token')")
                != auth_password
            ):
                raise AssertionError("正确口令未写入 localStorage")

            # 页面修改口令：本地确认、服务端校验当前口令、成功后写入新令牌。
            auth_page.get_by_role(
                "button", name="修改访问口令", exact=True
            ).click()
            auth_page.wait_for_selector(".password-modal", timeout=10_000)
            auth_page.screenshot(
                path=os.path.join(shots, "password_dialog_1440.png")
            )
            auth_page.get_by_role("button", name="显示", exact=True).click()
            if auth_page.locator("#password-current").get_attribute("type") != "text":
                raise AssertionError("显示口令未切换输入类型")
            auth_page.get_by_role("button", name="隐藏", exact=True).click()
            if (
                auth_page.locator("#password-current").get_attribute("type")
                != "password"
            ):
                raise AssertionError("隐藏口令未恢复输入类型")
            auth_page.locator("#password-current").fill("wrong-pass")
            auth_page.locator("#password-new").fill("lan-new-pass")
            auth_page.locator("#password-confirm").fill("lan-new-pass")
            auth_page.get_by_role(
                "button", name="保存新口令", exact=True
            ).click()
            auth_page.wait_for_selector("text=当前口令不正确", timeout=10_000)
            auth_page.locator("#password-current").fill(auth_password)
            auth_page.locator("#password-confirm").fill("mismatch-pass")
            auth_page.get_by_role(
                "button", name="保存新口令", exact=True
            ).click()
            auth_page.wait_for_selector(
                "text=两次输入的新口令不一致", timeout=10_000
            )
            auth_page.locator("#password-confirm").fill("lan-new-pass")
            auth_page.get_by_role(
                "button", name="保存新口令", exact=True
            ).click()
            auth_page.wait_for_selector(
                ".password-modal", state="detached", timeout=10_000
            )
            if (
                auth_page.evaluate("localStorage.getItem('cf_token')")
                != "lan-new-pass"
            ):
                raise AssertionError("修改口令后未写入新令牌")
            old_status = auth_page.evaluate(
                """async () => {
                  const response = await fetch('/api/v1/meta', {
                    headers: { 'X-Auth-Token': 'lan-test-pass' },
                  });
                  return response.status;
                }"""
            )
            if old_status != 401:
                raise AssertionError("旧口令修改后仍可用")
            auth_page.reload(wait_until="networkidle")
            auth_page.wait_for_selector(".resource-pickers", timeout=10_000)
            if auth_page.locator('input[type="password"]').count() != 0:
                raise AssertionError("刷新后不应再次要求口令")
            if auth_page.evaluate("localStorage.getItem('cf_token')") != "lan-new-pass":
                raise AssertionError("刷新后新令牌丢失")
            auth_page.screenshot(path=os.path.join(shots, "auth_after_1440.png"))
            auth_page.set_viewport_size({"width": 390, "height": 844})
            auth_page.wait_for_timeout(200)
            if auth_page.evaluate(
                "document.documentElement.scrollWidth > window.innerWidth + 1"
            ):
                raise AssertionError("口令模式 390 出现页面横滚")
            if auth_page.get_by_role(
                "button", name="修改访问口令", exact=True
            ).count() != 1:
                raise AssertionError("口令模式 390 缺少修改口令入口")
            auth_page.screenshot(path=os.path.join(shots, "auth_390.png"))
            auth_page.close()
            if auth_errors:
                errors.extend(auth_errors[:3])

            browser.close()
        if errors:
            raise AssertionError("; ".join(errors[:6]))
        if not any(path.endswith("/api/v1/records") for _m, path in data_requests):
            raise AssertionError("没有请求记录接口")
        print(f"BROWSER PASS shots={shots}")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    main()
