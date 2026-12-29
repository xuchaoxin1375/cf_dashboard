# -*- coding: utf-8 -*-
"""域名详细导出：离线/在线任务、下载、取消与恢复。"""

from __future__ import annotations

import csv
import io
import json
import os

from urllib.parse import urlparse


def run(ctx) -> None:
    DETAIL_CSV_FIELDNAMES = ctx.DETAIL_CSV_FIELDNAMES
    OFFLINE_EMAIL_NOTE = ctx.OFFLINE_EMAIL_NOTE
    ZONES = ctx.ZONES
    api = ctx.api
    base = ctx.base
    browser = ctx.browser
    directory_requests = ctx.directory_requests
    directory_state = ctx.directory_state
    errors = ctx.errors
    render_detail_csv = ctx.render_detail_csv
    shots = ctx.shots
    timer = ctx.timer
    wait_for_layout = ctx.wait_for_layout

    timer.mark('导出夹具初始化、split button 与离线导出。')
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
        export_page.goto(base + "/zones", wait_until="domcontentloaded")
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
        timer.mark('在线导出全部：账号发现、进度槽位、部分失败重试与下载。')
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
        export_page.wait_for_function(
            "() => document.querySelector('.zone-export-modal')?.textContent?.includes('暂不能关闭')",
            timeout=5_000,
        )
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
        timer.mark('取消导出：不可下载并保留已完成快照。')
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
        timer.mark('导出任务刷新恢复与 404 失效。')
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
        export_page.reload(wait_until="domcontentloaded")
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
        timer.mark('所选域名在线导出。')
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
            "button", name="清除选择", exact=True
        ).click()

        # 1024 视口下 split button 菜单保持在视口内且不撑宽页面。
        timer.mark('1024 视口下的导出菜单。')
        export_page.set_viewport_size({"width": 1024, "height": 900})
        wait_for_layout(export_page)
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
