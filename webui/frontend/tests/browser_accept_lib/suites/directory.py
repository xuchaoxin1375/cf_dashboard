# -*- coding: utf-8 -*-
"""加载态、批量建域、查找详情、跨账号域名目录与按清单勾选。"""

from __future__ import annotations

import csv
import io
import json
import os
import tempfile
import time

from urllib.parse import parse_qs, urlparse


def run(ctx) -> None:
    DETAIL_CSV_FIELDNAMES = ctx.DETAIL_CSV_FIELDNAMES
    DETAIL_EXPORTED_AT = ctx.DETAIL_EXPORTED_AT
    OFFLINE_EMAIL_NOTE = ctx.OFFLINE_EMAIL_NOTE
    RECORDS = ctx.RECORDS
    ZONES = ctx.ZONES
    api = ctx.api
    base = ctx.base
    browser = ctx.browser
    detail_offline_item_row = ctx.detail_offline_item_row
    directory_match_state = ctx.directory_match_state
    directory_snapshot_body = ctx.directory_snapshot_body
    directory_state = ctx.directory_state
    directory_sync_snapshot = ctx.directory_sync_snapshot
    errors = ctx.errors
    open_zones_tool = ctx.open_zones_tool
    expected_resource_errors = ctx.expected_resource_errors
    find_batch_state = ctx.find_batch_state
    held_routes = ctx.held_routes
    hold_paths = ctx.hold_paths
    on_console = ctx.on_console
    pick_account = ctx.pick_account
    pick_zone = ctx.pick_zone
    records_failures = ctx.records_failures
    release_held = ctx.release_held
    render_detail_csv = ctx.render_detail_csv
    shots = ctx.shots
    timer = ctx.timer
    wait_for_animations = ctx.wait_for_animations
    wait_for_layout = ctx.wait_for_layout
    job_posts = ctx.job_posts
    zone_batch_state = ctx.zone_batch_state

    account_scope_options = ctx.account_scope_options
    select_account_scope = ctx.select_account_scope

    timer.mark('加载态：域名列表（选择器/管理页）、批量建域、批量设代理、预览转执行。')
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
        # 默认页即域名管理，挂起目录请求时不能用 networkidle 等待。
        loading.goto(base, wait_until="domcontentloaded")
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
        select_account_scope(loading, "t1")
        loading.wait_for_selector(".zones-loading", timeout=10_000)
        if loading.locator(".zone-skeleton-row").count() != 5:
            raise AssertionError("域名管理页加载态缺少表格骨架")
        if loading.locator(".zones-head .zones-context").count() != 0:
            raise AssertionError("页眉不应再使用旧状态行布局")
        if loading.locator(".zones-overview").count() != 1:
            raise AssertionError("域名管理页缺少 KPI 概览区")
        if loading.locator("[data-zones-notice-trigger]").count() != 1:
            raise AssertionError("域名管理页概览区缺少通知铃铛")
        context_text = loading.locator(".zones-overview").inner_text()
        if "正在读取账号域名" not in context_text or "0 个域名" in context_text:
            raise AssertionError(f"域名管理页加载态计数文案异常: {context_text}")
        if loading.locator(".zones-overview .zones-count").inner_text().strip() != "读取中…":
            raise AssertionError("域名管理页加载态数量不应显示 0")
        if loading.locator(".zones-kpi-card.is-skeleton").count() != 4:
            raise AssertionError("域名管理页加载态应显示 4 张 KPI 骨架卡")
        if not loading.locator(".zones-search input").is_disabled():
            raise AssertionError("域名加载中搜索框应禁用")
        loading.screenshot(
            path=os.path.join(shots, "loading_zones_page_1440.png")
        )
        loading_scope_options = account_scope_options(loading)
        if loading_scope_options != [
            {"value": "__all__", "label": "全部账号", "count": ""},
            {"value": "t1", "label": "t1", "count": ""},
        ]:
            raise AssertionError(f"目录加载中不应显示账号域名计数: {loading_scope_options}")
        release_held("/api/v1/zones/directory", directory_snapshot_body())
        loading.wait_for_function(
            f"document.querySelectorAll('[data-zone-row]').length === {zone_count}",
            timeout=10_000,
        )
        loading_scope_options = account_scope_options(loading)
        if loading_scope_options != [
            {"value": "__all__", "label": "全部账号", "count": "2"},
            {"value": "t1", "label": "t1", "count": "2"},
        ]:
            raise AssertionError(f"目录加载后账号范围计数异常: {loading_scope_options}")
        if loading.locator(".zones-loading").count() != 0:
            raise AssertionError("域名返回后表格骨架未移除")
        domains_kpi = loading.locator(
            '[data-zones-kpi-card="all"] [data-zones-kpi-value="all"]'
        ).inner_text().strip()
        if domains_kpi != str(zone_count):
            raise AssertionError(
                f"域名管理页加载完成后 KPI 域名计数未恢复: {domains_kpi}"
            )
        cache_kpi = loading.locator(
            '[data-zones-kpi-card="cache"] [data-zones-kpi-value="cache"]'
        ).inner_text().strip()
        if cache_kpi != "1/1":
            raise AssertionError(f"域名管理页加载完成后缓存 KPI 异常: {cache_kpi}")
        if loading.locator(".zones-overview .zones-count").count() != 0:
            raise AssertionError("未筛选时页眉概览不应常驻显示筛选计数")

        # 同步面板发起同步时保留旧数据并显示提交忙态；页头不再放重复的刷新按钮。
        if loading.get_by_role("button", name="刷新", exact=True).count() != 0:
            raise AssertionError("页头不应保留与同步面板重复的刷新按钮")
        hold_paths.add("/api/v1/zones/directory/sync")
        sync_start = loading.locator("[data-directory-sync-start]")
        sync_start.click()
        loading.wait_for_selector("text=提交中…", timeout=10_000)
        if loading.locator("[data-zone-row]").count() != zone_count:
            raise AssertionError("域名列表同步中不应清空旧数据")
        release_held("/api/v1/zones/directory/sync", directory_sync_snapshot())
        loading.wait_for_function(
            "!document.querySelector('[data-directory-sync-start]')?.textContent.includes('提交中')",
            timeout=10_000,
        )
        if loading.locator("[data-zone-row]").count() != zone_count:
            raise AssertionError("同步返回后不应清空旧数据")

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
        loading.goto(base, wait_until="domcontentloaded")
        pick_account(loading)
        pick_zone(loading)
        ctx.click_zone_row_action(loading, "example.com", "detail")
        loading.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
        loading.wait_for_selector(
            ".zone-detail-page .records-table tbody tr:not(.skeleton-row)", timeout=10_000
        )
        loading.locator(
            ".zone-detail-page .records-table tbody tr .checkbox-hit input"
        ).first.check()
        loading.wait_for_selector("[data-bulk-zone]", timeout=5_000)
        hold_paths.add("/api/v1/records/bulk-update")
        loading.locator("[data-bulk-zone]").get_by_role(
            "button", name="设为已代理", exact=True
        ).click()
        loading.wait_for_selector(
            '[data-bulk-zone] button[aria-busy="true"]', timeout=5_000
        )
        if "设置中…" not in loading.locator(
            '[data-bulk-zone] button[aria-busy="true"]'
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
        loading.wait_for_selector("[data-bulk-zone]", state="detached", timeout=5_000)

        # 预览转执行提交中。
        loading.locator(
            ".zone-detail-page .records-table tbody tr .checkbox-hit input"
        ).first.check()
        loading.wait_for_selector("[data-bulk-zone]", timeout=5_000)
        loading.locator("[data-bulk-tools-trigger]").click()
        loading.wait_for_selector(".bulk-tools-menu", timeout=5_000)
        loading.locator('[data-bulk-action="update"]').click()
        loading.wait_for_selector("#zone-detail-action-drawer .zd-drawer-shell", timeout=10_000)
        loading.locator("#action-update-content").fill("198.51.100.77")
        loading.get_by_role("button", name="预览变更", exact=True).click()
        loading.wait_for_selector("text=预览任务返回 3 条变更", timeout=10_000)
        hold_paths.add("/api/v1/jobs/job-9002/execute")
        loading.get_by_role("button", name="执行变更", exact=True).click()
        loading.wait_for_selector(
            '#zone-detail-action-drawer button[aria-busy="true"]', timeout=5_000
        )
        if "正在提交执行…" not in loading.locator(
            '#zone-detail-action-drawer button[aria-busy="true"]'
        ).inner_text():
            raise AssertionError("预览执行提交中缺少忙态文案")
        if loading.locator('#zone-detail-action-drawer button[aria-busy="true"]').is_enabled():
            raise AssertionError("预览执行提交中按钮应禁用")
        loading.screenshot(
            path=os.path.join(shots, "loading_preview_execute_1440.png")
        )
        release_held(
            "/api/v1/jobs/job-9002/execute", {"job_id": "job-9001"}
        )
        loading.wait_for_selector("text=已提交执行任务：job-9001", timeout=10_000)
        loading.locator("#zone-detail-action-drawer").wait_for(
            state="hidden", timeout=5_000
        )
        if loading.locator("#zone-detail-action-drawer").is_visible():
            raise AssertionError("预览执行提交成功后动作抽屉未关闭")
    finally:
        for held_path in list(hold_paths):
            held_routes.pop(held_path, None)
        hold_paths.clear()
        loading.close()

    timer.mark('批量建域失败重试与 390 窄屏结果弹窗。')
    # 批量建域失败重试与 390 窄屏结果弹窗。
    batch_retry = browser.new_page(viewport={"width": 1440, "height": 900})
    batch_retry.on(
        "pageerror", lambda exc: errors.append(f"zone-retry pageerror: {exc}")
    )
    batch_retry.on("console", on_console)
    batch_retry.route("**/api/v1/**", api)
    try:
        batch_retry.goto(base, wait_until="domcontentloaded")
        pick_account(batch_retry)
        batch_retry.locator("[data-add-zone]").click()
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
        wait_for_layout(batch_retry)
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

    timer.mark('批量建域会话恢复：刷新后重新打开弹窗；服务端任务失效后明确提示并允许重填。')
    # 批量建域会话恢复：刷新后重新打开弹窗；服务端任务失效后明确提示并允许重填。
    batch_restore = browser.new_page(viewport={"width": 1440, "height": 900})
    batch_restore.on(
        "pageerror", lambda exc: errors.append(f"zone-restore pageerror: {exc}")
    )
    batch_restore.on("console", on_console)
    batch_restore.route("**/api/v1/**", api)
    try:
        batch_restore.goto(base, wait_until="domcontentloaded")
        pick_account(batch_restore)
        batch_restore.locator("[data-add-zone]").click()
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
        batch_restore.reload(wait_until="domcontentloaded")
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

    timer.mark('查找详情弹窗：加载态、失败与重试。')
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
        detail_page.goto(base + "/zones", wait_until="domcontentloaded")
        detail_page.wait_for_selector("[data-zones-page]", timeout=10_000)
        open_zones_tool(detail_page, "[data-find-trigger]")
        detail_page.wait_for_selector("[data-find-dialog]", timeout=10_000)
        detail_page.locator("[data-find-input]").fill("example.com")
        find_batch_state["next_scenario"] = "normal"
        detail_page.locator("[data-find-start]").click()
        detail_page.wait_for_selector(".find-result-row", timeout=15_000)
        hold_paths.add("/api/v1/records")
        detail_page.locator(".find-result-row td").nth(1).click()
        detail_page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
        detail_page.wait_for_selector(".zone-detail-page .data-banner", timeout=10_000)
        if "正在读取记录…" not in detail_page.locator(
            "[data-zone-detail-page]"
        ).inner_text():
            raise AssertionError("详情弹窗缺少 DNS 记录加载文案")
        if (
            detail_page.locator(".zone-detail-page .records-panel").get_attribute(
                "aria-busy"
            )
            != "true"
        ):
            raise AssertionError("详情弹窗 DNS 记录加载区未标记 aria-busy")
        detail_display_trigger = detail_page.locator(
            ".zone-detail-page .records-toolbar [data-table-display-trigger]"
        )
        detail_display_trigger.click()
        detail_display_panel = detail_page.locator(
            ".popover-panel.display-panel"
        )
        detail_display_panel.wait_for(state="visible", timeout=5_000)
        detail_display_panel.get_by_role("tab", name="列宽", exact=True).click()
        if (
            not detail_display_panel.locator("[data-display-fit-all]").is_disabled()
            or detail_display_panel.locator(
                "[data-display-fit-column]:not(:disabled)"
            ).count()
            != 0
            or "正在读取记录，加载完成后可用"
            not in detail_display_panel.locator(".display-fit-note").inner_text()
        ):
            raise AssertionError("DNS 记录加载中列宽自适应入口应禁用并说明原因")
        detail_page.keyboard.press("Escape")
        detail_display_panel.wait_for(state="detached", timeout=5_000)
        detail_page.screenshot(
            path=os.path.join(shots, "loading_find_detail_1440.png")
        )
        release_held("/api/v1/records", RECORDS)
        detail_page.wait_for_selector(
            ".zone-detail-page .records-table tbody tr:not(.skeleton-row)",
            timeout=10_000,
        )
        if detail_page.locator(".zone-detail-page .data-banner").count() != 0:
            raise AssertionError("详情弹窗记录返回后加载提示未移除")
    finally:
        for held_path in list(hold_paths):
            held_routes.pop(held_path, None)
        hold_paths.clear()
        detail_page.close()
    if detail_errors:
        errors.extend(detail_errors[:3])

    timer.mark('查找详情弹窗：失败态与重试。')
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
        error_page.goto(base + "/zones", wait_until="domcontentloaded")
        error_page.wait_for_selector("[data-zones-page]", timeout=10_000)
        open_zones_tool(error_page, "[data-find-trigger]")
        error_page.wait_for_selector("[data-find-dialog]", timeout=10_000)
        error_page.locator("[data-find-input]").fill("example.com")
        find_batch_state["next_scenario"] = "normal"
        error_page.locator("[data-find-start]").click()
        error_page.wait_for_selector(".find-result-row", timeout=15_000)
        # 查询默认失败后自动重试一次，两次都失败后才展示失败态。
        records_failures["remaining"] = 2
        error_page.locator(".find-result-row td").nth(1).click()
        error_page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
        error_page.wait_for_selector("text=记录加载失败", timeout=10_000)
        if "模拟读取失败" not in error_page.locator(
            "[data-zone-detail-page]"
        ).inner_text():
            raise AssertionError("详情弹窗失败态未显示错误原因")
        error_page.screenshot(
            path=os.path.join(shots, "find_detail_error_1440.png")
        )
        error_page.locator(".zone-detail-page .empty-state").get_by_role(
            "button", name="重试"
        ).click()
        error_page.wait_for_selector(
            ".zone-detail-page .records-table tbody tr", timeout=10_000
        )
        if error_page.get_by_text("记录加载失败").count():
            raise AssertionError("详情弹窗重试成功后仍显示失败态")
    finally:
        records_failures["remaining"] = 0
        error_page.close()
    if error_errors:
        errors.extend(error_errors[:3])

    timer.mark('快捷代理仅对 A / AAAA / CNAME 生效：仅选 TXT 时禁用并说明，混合选择只提交可代理类型。')
    # 快捷代理仅对 A / AAAA / CNAME 生效：仅选 TXT 时禁用并说明，混合选择只提交可代理类型。
    mixed_page = browser.new_page(viewport={"width": 1440, "height": 900})
    mixed_errors: list[str] = []
    mixed_page.on(
        "pageerror", lambda exc: mixed_errors.append(f"mixed pageerror: {exc}")
    )
    mixed_page.route("**/api/v1/**", api)
    mixed_update_posts: list[dict] = []

    def mixed_records(route) -> None:
        request = route.request
        parsed = urlparse(request.url)
        if request.method == "GET" and parsed.path.endswith("/api/v1/records"):
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "total": 2,
                        "page": 1,
                        "per_page": 50,
                        "account": "t1",
                        "zone": "example.com",
                        "items": [
                            {
                                "id": "r1",
                                "type": "A",
                                "name": "example.com",
                                "content": "203.0.113.10",
                                "ttl": 1,
                                "proxied": False,
                                "comment": "",
                                "priority": None,
                            },
                            {
                                "id": "r9",
                                "type": "TXT",
                                "name": "txt.example.com",
                                "content": "v=spf1 -all",
                                "ttl": 300,
                                "proxied": False,
                                "comment": "",
                                "priority": None,
                            },
                        ],
                    }
                ),
            )
            return
        if request.method == "POST" and parsed.path.endswith(
            "/api/v1/records/bulk-update"
        ):
            payload = json.loads(request.post_data or "{}")
            mixed_update_posts.append(payload)
            ids = payload.get("ids", [])
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {"updated": ids, "failed": [], "total": len(ids)}
                ),
            )
            return
        route.fallback()

    mixed_page.route("**/api/v1/**", mixed_records)
    try:
        mixed_page.goto(base, wait_until="domcontentloaded")
        pick_account(mixed_page)
        pick_zone(mixed_page)
        ctx.click_zone_row_action(mixed_page, "example.com", "detail")
        mixed_page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
        mixed_page.wait_for_selector(
            ".zone-detail-page .records-table tbody tr:not(.skeleton-row)",
            timeout=10_000,
        )
        mixed_rows = mixed_page.locator(
            ".zone-detail-page .records-table tbody tr"
        )
        if mixed_rows.count() != 2:
            raise AssertionError("混合类型记录 mock 未加载")
        # 仅选 TXT：两个代理快捷按钮都应禁用并说明原因。
        txt_row = mixed_rows.filter(has_text="txt.example.com")
        a_row = mixed_rows.filter(has_text="203.0.113.10")
        if txt_row.count() != 1 or a_row.count() != 1:
            raise AssertionError("混合类型记录行定位异常")
        txt_row.locator("input[type=checkbox]").check()
        mixed_page.wait_for_selector("[data-bulk-zone]", timeout=5_000)
        for quick_key in ("proxied", "dnsonly"):
            quick_button = mixed_page.locator(
                f'[data-quick-bulk="{quick_key}"]'
            )
            if quick_button.is_enabled():
                raise AssertionError(f"仅选 TXT 时 {quick_key} 按钮应禁用")
            if quick_button.get_attribute("aria-disabled") != "true":
                raise AssertionError(
                    f"仅选 TXT 时 {quick_key} 按钮缺少 aria-disabled"
                )
            if quick_button.get_attribute("title"):
                raise AssertionError(
                    f"仅选 TXT 时 {quick_key} 按钮不应保留同内容 title"
                )
            quick_button.hover()
            quick_tooltip = mixed_page.locator(
                ".popover-panel.action-reason-tooltip"
            )
            quick_tooltip.wait_for(state="visible", timeout=3_000)
            if "没有可代理类型" not in quick_tooltip.inner_text():
                raise AssertionError(
                    f"仅选 TXT 时 {quick_key} 按钮缺少禁用原因气泡"
                )
            if mixed_page.locator(".popover-panel.action-reason-tooltip").count() != 1:
                raise AssertionError("禁用原因气泡应保持唯一")
            mixed_page.mouse.move(0, 0)
            quick_tooltip.wait_for(state="detached", timeout=3_000)
        # 再加选 A：按钮可用，只提交 A 并提示跳过 TXT。
        a_row.locator("input[type=checkbox]").check()
        mixed_page.locator('[data-quick-bulk="proxied"]').click()
        mixed_page.wait_for_selector(
            "text=已设置 1 条记录为已代理（TTL 自动），跳过 1 条不支持代理的类型",
            timeout=10_000,
        )
        if not mixed_update_posts:
            raise AssertionError("混合选择快捷代理未提交")
        mixed_payload = mixed_update_posts[-1]
        if (
            mixed_payload.get("ids") != ["r1"]
            or mixed_payload.get("proxied") is not True
            or mixed_payload.get("ttl") != 1
        ):
            raise AssertionError(
                f"混合选择快捷代理参数异常: {mixed_payload}"
            )
        if mixed_page.locator("[data-bulk-zone]").count() != 0:
            raise AssertionError("混合选择快捷代理成功后应清空已选")
        mixed_page.screenshot(
            path=os.path.join(shots, "quick_proxy_skip_1440.png")
        )
    finally:
        mixed_page.close()
    if mixed_errors:
        errors.extend(mixed_errors[:3])

    timer.mark('跨账号域名目录：缓存展示、stale_only 同步、部分失败重试、取消、分页选择、')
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
            "sync_account_workers": 8,
            "sync_request_interval": 0.5,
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
                            payload.get("auto_sync_interval_minutes") or 60
                        ),
                        "sync_account_workers": int(
                            payload.get("sync_account_workers") or 8
                        ),
                        "sync_request_interval": float(
                            payload.get("sync_request_interval") or 0.5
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
    cross_page.goto(base + "/zones", wait_until="domcontentloaded")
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
    initial_scope_options = account_scope_options(cross_page)
    if initial_scope_options != [
        {"value": "__all__", "label": "全部账号", "count": "2"},
        {"value": "t1", "label": "t1", "count": "2"},
        {"value": "t2", "label": "t2", "count": "未同步"},
    ]:
        raise AssertionError(f"同步前账号范围缓存计数异常: {initial_scope_options}")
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
    card_sync = cross_page.locator(
        '[data-zones-kpi-card="cache"] [data-zones-cache-sync]'
    )
    if (
        card_sync.count() != 1
        or not card_sync.is_disabled()
        or card_sync.get_attribute("aria-busy") != "true"
        or card_sync.get_attribute("aria-label") != "同步全部"
        or card_sync.locator("svg.spin").count() != 1
    ):
        raise AssertionError("同步运行中缓存卡按钮应禁用、旋转并标记 aria-busy")

    timer.mark('轮询返回部分失败：保留旧数据，展示失败与重试入口。')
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
    if (
        card_sync.is_disabled()
        or card_sync.get_attribute("aria-busy") is not None
        or card_sync.locator("svg.spin").count() != 0
    ):
        raise AssertionError("同步部分失败后缓存卡按钮应恢复可用并停止旋转")
    notice_trigger = cross_page.locator("[data-zones-notice-trigger]")
    if cross_page.locator("[data-zones-notice-trigger]").get_attribute("aria-expanded") != "false":
        raise AssertionError("通知铃铛应默认收起")
    if cross_page.locator(".zones-notice-badge").count() != 1:
        raise AssertionError("部分账号失败时铃铛应显示需关注数量角标")
    notice_trigger.click()
    notice_popover = cross_page.locator(".zones-notice-popover")
    notice_popover.wait_for(state="visible", timeout=5_000)
    partial_notice = notice_popover.locator('[data-zone-notice="sync-partial"]')
    if partial_notice.count() != 1 or "模拟读取失败" not in partial_notice.inner_text():
        raise AssertionError(
            f"通知浮层缺少部分失败说明: {notice_popover.inner_text()[:400]}"
        )
    if not cross_page.evaluate(
        "document.activeElement?.getAttribute('aria-label') === '关闭通知'"
    ):
        raise AssertionError("打开通知后焦点未进入浮层关闭按钮")
    cross_page.keyboard.press("Escape")
    notice_popover.wait_for(state="detached", timeout=5_000)
    if not cross_page.evaluate(
        "document.activeElement?.hasAttribute('data-zones-notice-trigger')"
    ):
        raise AssertionError("Esc 关闭通知后未回焦铃铛")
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

    timer.mark('重试失败账号：只提交 t2，成功后自动收起详情。')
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
    if sync_panel.get_attribute("data-sync-expanded") != "false":
        raise AssertionError("全部成功后同步面板应保持收起态")
    if (
        sync_panel.locator('[role="progressbar"]').count() != 0
        or sync_panel.locator("[data-sync-slot]").count() != 0
        or sync_panel.locator("[data-directory-sync-log]").count() != 0
        or sync_panel.locator("[data-directory-sync-account]").count() != 0
    ):
        raise AssertionError("收起的同步面板不应渲染进度、槽位、明细或日志")
    if cross_page.locator(".zones-notice-badge").count() != 0:
        raise AssertionError("同步成功且无关注项时铃铛不应显示角标")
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
    synced_scope_options = account_scope_options(cross_page)
    if synced_scope_options != [
        {"value": "__all__", "label": "全部账号", "count": "62"},
        {"value": "t1", "label": "t1", "count": "31"},
        {"value": "t2", "label": "t2", "count": "31"},
    ]:
        raise AssertionError(f"同步后账号范围计数未更新: {synced_scope_options}")

    timer.mark('跨页选择、复制 NS 与导出所选。')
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
        "button", name="清除选择", exact=True
    ).click()

    timer.mark('全部账号目录离线详细 CSV：响应头缺失账号提示。')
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

    timer.mark('批量催激活：5 个目标跨账号路由，最多 4 并发。')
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
        "button", name="清除选择", exact=True
    ).count():
        cross_page.locator(".zones-bulk-bar").get_by_role(
            "button", name="清除选择", exact=True
        ).click()

    timer.mark('跨账号移除：并发 4、成功淡出、502/409 保留并重试。')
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
    cross_page.wait_for_function(
        "document.querySelector('[data-account-scope-trigger] .zones-account-trigger-count')?.textContent?.trim() === '57'",
        timeout=10_000,
    )
    removed_scope_options = account_scope_options(cross_page)
    if removed_scope_options != [
        {"value": "__all__", "label": "全部账号", "count": "57"},
        {"value": "t1", "label": "t1", "count": "29"},
        {"value": "t2", "label": "t2", "count": "28"},
    ]:
        raise AssertionError(f"移除域名后账号范围计数未更新: {removed_scope_options}")

    timer.mark('取消同步与重新同步。')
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
    timer.mark('顶栏选择器在同步中展示简短状态。')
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

    timer.mark('顶栏跨账号选择器：全部账号标签、搜索账号与域名、选择后切换账号与域名。')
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
    select_account_scope(cross_page, "__all__")
    if (
        cross_page.locator("[data-account-scope]").get_attribute(
            "data-account-scope-value"
        )
        != "__all__"
    ):
        raise AssertionError("跨账号目录未切回全部账号范围")

    timer.mark('响应式、同步面板可访问性与减少动效。')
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
        wait_for_layout(cross_page)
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

    timer.mark('批量工具：域名管理页三档作用域、精确 zone_targets 载荷、预览/执行与附件。')
    # 批量工具：域名管理页常驻菜单、三档作用域、精确 zone_targets 载荷、预览/执行与附件。
    bulk_errors: list[str] = []
    bulk_page = browser.new_page(viewport={"width": 1440, "height": 1000})
    bulk_page.on(
        "pageerror", lambda exc: bulk_errors.append(f"bulk pageerror: {exc}")
    )
    bulk_page.route("**/api/v1/**", api)
    bulk_page.route("**/api/v1/**", cross_api)
    bulk_page.goto(base + "/zones", wait_until="domcontentloaded")
    bulk_page.wait_for_selector("[data-zones-page]", timeout=10_000)
    bulk_page.wait_for_selector("[data-account-scope-trigger]", timeout=10_000)
    bulk_page.wait_for_function(
        "document.querySelector('[data-account-scope]')?.getAttribute('data-account-scope-value') === '__all__'",
        timeout=5_000,
    )
    bulk_page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 50",
        timeout=15_000,
    )
    trigger = bulk_page.locator("[data-bulk-tools-trigger]")
    if not trigger.is_visible():
        raise AssertionError("域名管理页批量工具入口未常驻可见")
    trigger.focus()
    trigger.press("ArrowDown")
    bulk_page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    menu_titles = bulk_page.locator(".bulk-tools-item strong").all_inner_texts()
    if menu_titles != [
        "更新记录内容",
        "设置代理 / TTL",
        "删除通配符记录",
        "删除指向指定 IP",
    ]:
        raise AssertionError(f"域名管理页批量工具动作异常: {menu_titles}")
    if "未勾选域名，默认处理全部账号所有域名" not in bulk_page.locator(
        ".bulk-tools-context"
    ).inner_text():
        raise AssertionError("未勾选且全部账号范围时菜单默认作用域提示异常")
    bulk_page.wait_for_timeout(240)
    bulk_page.screenshot(
        path=os.path.join(shots, "zones_bulk_tools_menu_1440.png"),
        full_page=False,
    )
    bulk_page.keyboard.press("Escape")
    bulk_page.wait_for_selector(
        ".bulk-tools-menu", state="detached", timeout=5_000
    )
    if not bulk_page.evaluate(
        "document.activeElement?.hasAttribute('data-bulk-tools-trigger')"
    ):
        raise AssertionError("Esc 关闭域名批量工具菜单后焦点未回到触发按钮")

    # 未勾选且全部账号范围：仅全部账号所有域名可用并默认。
    trigger.click()
    bulk_page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    bulk_page.locator('[data-bulk-action="update"]').click()
    bulk_page.wait_for_selector("[data-zone-bulk-dialog]", timeout=5_000)
    dialog = bulk_page.locator("[data-zone-bulk-dialog]")
    if dialog.get_attribute("data-zone-bulk-scope") != "all":
        raise AssertionError("全部账号范围未勾选时默认作用域应为全部账号所有域名")
    if not bulk_page.locator(
        '[data-zone-bulk-scope-option="selected"]'
    ).is_disabled() or not bulk_page.locator(
        '[data-zone-bulk-scope-option="account"]'
    ).is_disabled():
        raise AssertionError("全部账号范围未勾选时已选域名和当前账号应禁用")
    reasons_text = bulk_page.locator(
        "[data-zone-bulk-scope-reasons]"
    ).inner_text()
    if (
        "未勾选域名" not in reasons_text
        or "账号范围为全部账号" not in reasons_text
    ):
        raise AssertionError(f"禁用作用域原因不可见: {reasons_text}")
    bulk_page.wait_for_function(
        "document.activeElement?.id === 'action-update-content'", timeout=2_000
    )
    bulk_page.locator("[data-zone-bulk-close]").click()
    bulk_page.wait_for_selector(
        "[data-zone-bulk-dialog]", state="detached", timeout=5_000
    )
    bulk_page.wait_for_function(
        "document.activeElement?.hasAttribute('data-bulk-tools-trigger')",
        timeout=2_000,
    )

    # 单账号范围未勾选：默认当前账号全部域名，提交当前账号级目标，预览锁定作用域。
    select_account_scope(bulk_page, "t1")
    bulk_page.wait_for_function(
        "document.querySelector('[data-account-scope]')?.getAttribute('data-account-scope-value') === 't1'",
        timeout=5_000,
    )
    bulk_page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 29",
        timeout=10_000,
    )
    trigger.click()
    bulk_page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    if "未勾选域名，默认处理当前账号 t1 全部域名" not in bulk_page.locator(
        ".bulk-tools-context"
    ).inner_text():
        raise AssertionError("单账号范围未勾选时菜单默认作用域提示异常")
    bulk_page.locator('[data-bulk-action="update"]').click()
    bulk_page.wait_for_selector("[data-zone-bulk-dialog]", timeout=5_000)
    dialog = bulk_page.locator("[data-zone-bulk-dialog]")
    if (
        dialog.get_attribute("data-zone-bulk-scope") != "account"
        or not bulk_page.locator('[data-zone-bulk-scope-option="account"]')
        .get_attribute("aria-pressed")
        == "true"
    ):
        raise AssertionError("单账号范围未勾选时默认作用域应为当前账号全部域名")
    wait_for_animations(bulk_page, ".zone-bulk-modal")
    bulk_page.screenshot(
        path=os.path.join(shots, "zones_bulk_tools_form_1440.png"),
        full_page=False,
    )
    bulk_page.locator("#action-update-content").fill("198.51.100.77")
    job_posts_before = len(job_posts)
    bulk_page.get_by_role("button", name="预览变更", exact=True).click()
    bulk_page.wait_for_selector(
        '[data-zone-bulk-dialog][data-zone-bulk-step="preview"]',
        timeout=10_000,
    )
    if len(job_posts) <= job_posts_before:
        raise AssertionError("当前账号全部域名预览未提交任务")
    account_payload = job_posts[-1]
    if (
        account_payload.get("accounts") != ["t1"]
        or account_payload.get("zone_targets") != [{"account": "t1", "zone": ""}]
        or "domains" in account_payload
        or "record_ids" in account_payload
        or account_payload.get("dry_run") is not True
        or account_payload.get("new_content") != "198.51.100.77"
    ):
        raise AssertionError(f"当前账号作用域载荷异常: {account_payload}")
    if bulk_page.locator(".preview-panel .diff-scope").first.inner_text() != "t1 / example.com":
        raise AssertionError("跨域名预览行缺少账号/域名上下文")
    bulk_page.screenshot(
        path=os.path.join(shots, "zones_bulk_tools_preview_1440.png"),
        full_page=False,
    )
    for option in ("selected", "account", "all"):
        if not bulk_page.locator(
            f'[data-zone-bulk-scope-option="{option}"]'
        ).is_disabled():
            raise AssertionError(f"预览中作用域 {option} 应禁用")
    bulk_page.locator(".preview-panel .form-actions").get_by_role(
        "button", name="返回修改", exact=True
    ).click()
    bulk_page.wait_for_selector(
        '[data-zone-bulk-dialog][data-zone-bulk-step="form"]',
        timeout=5_000,
    )
    if bulk_page.locator("#action-update-content").input_value() != "198.51.100.77":
        raise AssertionError("切换作用域/返回修改后表单草稿未保留")
    if bulk_page.locator('[data-zone-bulk-scope-option="all"]').is_disabled():
        raise AssertionError("返回修改后作用域切换应恢复可用")
    bulk_page.locator('[data-zone-bulk-scope-option="all"]').click()
    if dialog.get_attribute("data-zone-bulk-scope") != "all":
        raise AssertionError("切换全部账号所有域名作用域失败")
    job_posts_before = len(job_posts)
    bulk_page.get_by_role("button", name="预览变更", exact=True).click()
    bulk_page.wait_for_selector(
        '[data-zone-bulk-dialog][data-zone-bulk-step="preview"]',
        timeout=10_000,
    )
    if len(job_posts) <= job_posts_before:
        raise AssertionError("切换后全部账号预览未提交任务")
    all_payload = job_posts[-1]
    if (
        all_payload.get("accounts") != ["t1", "t2"]
        or all_payload.get("zone_targets")
        != [
            {"account": "t1", "zone": ""},
            {"account": "t2", "zone": ""},
        ]
        or "domains" in all_payload
        or "record_ids" in all_payload
    ):
        raise AssertionError(f"全部账号作用域载荷异常: {all_payload}")
    bulk_page.get_by_role("button", name="执行变更", exact=True).click()
    bulk_page.wait_for_function(
        "document.querySelector('.toast')?.textContent?.includes('已提交执行任务：job-9003')",
        timeout=10_000,
    )
    bulk_page.wait_for_selector(
        "[data-zone-bulk-dialog]", state="detached", timeout=5_000
    )
    bulk_page.wait_for_function(
        "document.activeElement?.hasAttribute('data-bulk-tools-trigger')",
        timeout=2_000,
    )

    # 已选域名：跨账号同名域名按 (account, zone) 精确提交；预览锁定；关闭保留选择。
    select_account_scope(bulk_page, "__all__")
    bulk_page.wait_for_function(
        "document.querySelector('[data-account-scope]')?.getAttribute('data-account-scope-value') === '__all__'",
        timeout=5_000,
    )
    bulk_page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 50",
        timeout=10_000,
    )
    bulk_page.locator(
        '[data-zone-row="zeta.example.com"][data-zone-account="t1"] .check-cell input'
    ).check()
    bulk_page.locator(
        '[data-zone-row="alpha.example.com"][data-zone-account="t2"] .check-cell input'
    ).check()
    bulk_page.wait_for_selector(".zones-bulk-bar", timeout=5_000)
    if "已选 2 个域名（跨 2 个账号）" not in bulk_page.locator(
        ".zones-bulk-bar"
    ).inner_text():
        raise AssertionError("跨账号域名选择计数异常")
    trigger.click()
    bulk_page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    if "已选 2 个域名（跨 2 个账号），动作默认只处理已选域名" not in bulk_page.locator(
        ".bulk-tools-context"
    ).inner_text():
        raise AssertionError("已选域名默认作用域提示异常")
    bulk_page.locator('[data-bulk-action="delete_wildcard"]').click()
    bulk_page.wait_for_selector("[data-zone-bulk-dialog]", timeout=5_000)
    dialog = bulk_page.locator("[data-zone-bulk-dialog]")
    if (
        dialog.get_attribute("data-zone-bulk-scope") != "selected"
        or "已选域名（2 个，跨 2 个账号）"
        not in bulk_page.locator(
            '[data-zone-bulk-scope-option="selected"]'
        ).inner_text()
    ):
        raise AssertionError("已选域名默认作用域异常")
    if not bulk_page.locator(
        '[data-zone-bulk-scope-option="account"]'
    ).is_disabled() or "账号范围为全部账号" not in bulk_page.locator(
        '[data-zone-bulk-scope-disabled="account"]'
    ).inner_text():
        raise AssertionError("全部账号范围时当前账号作用域应禁用并说明原因")
    danger_text = bulk_page.locator(
        "[data-zone-bulk-dialog] .danger-box"
    ).inner_text()
    if (
        "已选域名（2 个，跨 2 个账号）" not in danger_text
        or "不限于当前勾选或筛选" not in danger_text
    ):
        raise AssertionError(f"已选域名删除通配符范围提示异常: {danger_text}")
    wait_for_animations(bulk_page, ".zone-bulk-modal")
    bulk_page.screenshot(
        path=os.path.join(shots, "zones_bulk_tools_selected_1440.png"),
        full_page=False,
    )
    job_posts_before = len(job_posts)
    bulk_page.get_by_role("button", name="预览变更", exact=True).click()
    bulk_page.wait_for_selector(
        '[data-zone-bulk-dialog][data-zone-bulk-step="preview"]',
        timeout=10_000,
    )
    if len(job_posts) <= job_posts_before:
        raise AssertionError("已选域名预览未提交任务")
    selected_payload = job_posts[-1]
    selected_targets = sorted(
        selected_payload.get("zone_targets") or [],
        key=lambda item: (item.get("account", ""), item.get("zone", "")),
    )
    if (
        selected_payload.get("accounts") != ["t1", "t2"]
        or selected_targets
        != [
            {"account": "t1", "zone": "zeta.example.com"},
            {"account": "t2", "zone": "alpha.example.com"},
        ]
        or "domains" in selected_payload
        or "record_ids" in selected_payload
    ):
        raise AssertionError(f"已选域名作用域载荷异常: {selected_payload}")
    bulk_page.locator(".preview-panel .form-actions").get_by_role(
        "button", name="返回修改", exact=True
    ).click()
    bulk_page.wait_for_selector(
        '[data-zone-bulk-dialog][data-zone-bulk-step="form"]',
        timeout=5_000,
    )
    bulk_page.keyboard.press("Escape")
    bulk_page.wait_for_selector(
        "[data-zone-bulk-dialog]", state="detached", timeout=5_000
    )
    bulk_page.wait_for_function(
        "document.activeElement?.hasAttribute('data-bulk-tools-trigger')",
        timeout=2_000,
    )
    if bulk_page.locator(".zones-bulk-bar").inner_text().find("已选 2 个域名") < 0:
        raise AssertionError("关闭弹窗后应保留页面已选域名")
    # 重新打开会重置为默认作用域。
    trigger.click()
    bulk_page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    bulk_page.locator('[data-bulk-action="update"]').click()
    bulk_page.wait_for_selector("[data-zone-bulk-dialog]", timeout=5_000)
    dialog = bulk_page.locator("[data-zone-bulk-dialog]")
    if dialog.get_attribute("data-zone-bulk-scope") != "selected":
        raise AssertionError("重新打开后应重置为已选域名默认作用域")
    if bulk_page.locator("#action-update-content").input_value() != "":
        raise AssertionError("重新打开后应重置表单草稿")
    bulk_page.keyboard.press("Escape")
    bulk_page.wait_for_selector(
        "[data-zone-bulk-dialog]", state="detached", timeout=5_000
    )

    # 范围附件：在作用域区展示并可移除；导航保留全局附件。
    bulk_page.get_by_role("link", name="范围附件", exact=True).click()
    bulk_page.wait_for_selector("text=白名单 / 重跑清单", timeout=10_000)
    file_input = bulk_page.locator(".drop-zone input[type=file]").first
    with tempfile.NamedTemporaryFile(
        "w", suffix=".txt", delete=False, encoding="utf-8"
    ) as handle:
        handle.write("alpha.example.com\ngamma.example.net\n")
        whitelist_file = handle.name
    try:
        file_input.set_input_files(whitelist_file)
        bulk_page.wait_for_selector("text=已附加 2 个域名", timeout=10_000)
    finally:
        os.unlink(whitelist_file)
    bulk_page.locator(".sidebar [data-domain-nav]").click()
    bulk_page.wait_for_selector("[data-zones-page]", timeout=10_000)
    bulk_page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 50",
        timeout=15_000,
    )
    trigger = bulk_page.locator("[data-bulk-tools-trigger]")
    trigger.click()
    bulk_page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    if "范围附件：白名单 2 域" not in bulk_page.locator(
        ".bulk-tools-context"
    ).inner_text():
        raise AssertionError("域名批量工具菜单未显示范围附件摘要")
    bulk_page.locator('[data-bulk-action="update"]').click()
    bulk_page.wait_for_selector("[data-zone-bulk-dialog]", timeout=5_000)
    if "白名单 2 域" not in bulk_page.locator(
        "[data-zone-bulk-dialog] .zd-scope-attachments"
    ).inner_text():
        raise AssertionError("域名批量工具弹窗作用域区未显示白名单附件")
    bulk_page.locator("#action-update-content").fill("198.51.100.77")
    job_posts_before = len(job_posts)
    bulk_page.get_by_role("button", name="预览变更", exact=True).click()
    bulk_page.wait_for_selector(
        '[data-zone-bulk-dialog][data-zone-bulk-step="preview"]',
        timeout=10_000,
    )
    if len(job_posts) <= job_posts_before:
        raise AssertionError("带附件预览未提交任务")
    attachment_payload = job_posts[-1]
    if (
        attachment_payload.get("whitelist_file") != "/tmp/w.txt"
        or "resume_csv" in attachment_payload
        or attachment_payload.get("zone_targets")
        != [
            {"account": "t1", "zone": "zeta.example.com"},
            {"account": "t2", "zone": "alpha.example.com"},
        ]
    ):
        raise AssertionError(f"带范围附件预览载荷异常: {attachment_payload}")
    bulk_page.locator(".preview-panel .form-actions").get_by_role(
        "button", name="返回修改", exact=True
    ).click()
    bulk_page.wait_for_selector(
        '[data-zone-bulk-dialog][data-zone-bulk-step="form"]',
        timeout=5_000,
    )
    bulk_page.locator(
        '[data-zone-bulk-dialog] .zd-scope-attachments'
    ).get_by_role("button", name="移除白名单附件", exact=True).click()
    bulk_page.wait_for_function(
        "!document.querySelector('[data-zone-bulk-dialog] .zd-scope-attachments')?.textContent?.includes('白名单 2 域')",
        timeout=5_000,
    )
    bulk_page.wait_for_function(
        "document.activeElement?.hasAttribute('data-zone-bulk-scope-option') || document.activeElement?.hasAttribute('data-zone-bulk-close')",
        timeout=2_000,
    )
    bulk_page.keyboard.press("Escape")
    bulk_page.wait_for_selector(
        "[data-zone-bulk-dialog]", state="detached", timeout=5_000
    )
    bulk_page.screenshot(
        path=os.path.join(shots, "zones_bulk_tools_1440.png"),
        full_page=False,
    )
    bulk_page.close()
    if bulk_errors:
        errors.extend(bulk_errors[:3])

    timer.mark('按清单勾选：匹配预览、无效/未命中原因、追加与先清空、清筛选与仅看已选、出错保留输入与 390 布局。')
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
        match_page.goto(base + "/zones", wait_until="domcontentloaded")
        match_page.wait_for_selector("[data-zones-page]", timeout=10_000)
        match_page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 4",
            timeout=10_000,
        )
        def open_zones_more(target):
            width = (target.viewport_size or {}).get("width", 1440)
            selector = (
                "dialog.table-sheet.toolbar-sheet"
                if width <= 800
                else ".popover-panel.toolbar-more-popover"
            )
            panel = target.locator(selector)
            target.locator(".zones-toolbar [data-toolbar-more-trigger]").click()
            panel.wait_for(state="visible", timeout=5_000)
            return panel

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
        match_more = open_zones_more(match_page)
        if match_more.locator("[data-zone-list-select-trigger]").count() != 1:
            raise AssertionError("域名管理页更多操作缺少“按清单勾选”入口")
        if (
            match_more.locator("[data-zones-selected-only]")
            .get_attribute("aria-pressed")
            != "false"
        ):
            raise AssertionError("初始仅看已选应为关闭")
        match_more.locator("[data-zone-list-select-trigger]").click()
        match_more.wait_for(state="detached", timeout=5_000)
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
        match_bar = match_page.locator(".zones-panel [data-active-filter-bar]")
        if (
            match_bar.count() != 1
            or "仅看已选（3）" not in match_bar.inner_text()
            or "筛选后 3 / 全部 4 个域名" not in match_bar.inner_text()
            or "第 1–3 条，共 3 条（筛选前 4 条）"
            not in match_page.locator(".zones-pagination").inner_text()
        ):
            raise AssertionError(
                f"进入仅看已选后表格内筛选条或表尾未同步: {match_bar.all_inner_texts()}"
            )
        if (
            "状态 等于" in match_bar.inner_text()
            or match_page.locator('[data-zones-kpi-card="all"]').get_attribute(
                "aria-pressed"
            )
            != "true"
        ):
            raise AssertionError("应用按清单勾选后未恢复全部状态")
        match_more = open_zones_more(match_page)
        if match_more.locator('select[aria-label="状态筛选"]').count() != 0:
            raise AssertionError("更多弹窗不应重复提供状态下拉")
        selected_only = match_more.locator("[data-zones-selected-only]")
        if (
            selected_only.get_attribute("aria-pressed") != "true"
            or "仅看已选（3）" not in selected_only.inner_text()
        ):
            raise AssertionError("应用后未进入仅看已选")
        match_page.keyboard.press("Escape")
        match_more.wait_for(state="detached", timeout=5_000)

        # 退出仅看已选保留选择，重新进入仍只显示所选。
        match_more = open_zones_more(match_page)
        match_more.locator("[data-zones-selected-only]").click()
        match_more.wait_for(state="detached", timeout=5_000)
        match_page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 4",
            timeout=5_000,
        )
        if match_bar.count() != 0:
            raise AssertionError("退出仅看已选后生效筛选条未隐藏")
        match_more = open_zones_more(match_page)
        selected_only = match_more.locator("[data-zones-selected-only]")
        if (
            selected_only.get_attribute("aria-pressed") != "false"
            or "已选 3 个域名"
            not in match_page.locator(".zones-bulk-bar").inner_text()
        ):
            raise AssertionError("退出仅看已选后选择未保留")
        selected_only.click()
        match_more.wait_for(state="detached", timeout=5_000)
        match_page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 3",
            timeout=5_000,
        )
        match_bar.get_by_role(
            "button", name="移除筛选：仅看已选（3）", exact=True
        ).click()
        match_page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 4",
            timeout=5_000,
        )
        if (
            match_bar.count() != 0
            or "已选 3 个域名"
            not in match_page.locator(".zones-bulk-bar").inner_text()
        ):
            raise AssertionError("移除仅看已选 chip 后未保留已勾选集合")
        match_more = open_zones_more(match_page)
        match_more.locator("[data-zones-selected-only]").click()
        match_more.wait_for(state="detached", timeout=5_000)
        match_page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 3",
            timeout=5_000,
        )
        if "仅看已选（3）" not in match_bar.inner_text():
            raise AssertionError("重新进入仅看已选后筛选条未恢复")
        match_page.screenshot(
            path=os.path.join(shots, "zones_list_match_1440.png"),
            full_page=True,
        )

        # 手动修改搜索保留选择与仅看已选；筛选外已选可一步仅选当前筛选结果。
        match_page.locator('[aria-label="过滤域名"]').fill("gamma")
        match_page.wait_for_function(
            "document.querySelector('.zones-panel .empty-state')?.textContent?.includes('已选域名不在当前筛选结果中') === true",
            timeout=5_000,
        )
        if match_page.locator(".zones-bulk-bar").count() != 1:
            raise AssertionError("修改搜索后不应清空选择")
        if "（当前筛选内 0 · 筛选外 3）" not in match_page.locator(
            ".zones-bulk-bar"
        ).inner_text():
            raise AssertionError("修改搜索后批量条缺少筛选内外计数")
        scope_trigger = match_page.locator("[data-selection-scope-trigger]")
        scope_trigger.click()
        scope_menu = match_page.locator(".selection-scope-popover")
        scope_menu.wait_for(state="visible", timeout=5_000)
        if (
            scope_trigger.get_attribute("aria-haspopup") != "menu"
            or scope_trigger.get_attribute("aria-expanded") != "true"
            or scope_trigger.get_attribute("aria-controls")
            != scope_menu.get_attribute("id")
            or scope_menu.get_attribute("role") != "menu"
        ):
            raise AssertionError("选择范围菜单可访问属性异常")
        scope_menu_text = scope_menu.inner_text()
        scope_action_keys = [
            scope_menu.locator("[data-selection-scope-action]")
            .nth(index)
            .get_attribute("data-selection-scope-action")
            for index in range(
                scope_menu.locator("[data-selection-scope-action]").count()
            )
        ]
        if scope_action_keys != [
            "toggle-filtered",
            "invert-page",
            "invert-filtered",
            "invert-all-filtered",
            "only-filtered",
        ]:
            raise AssertionError(f"选择范围菜单顺序异常: {scope_action_keys}")
        if (
            "已选 3 · 当前筛选内 0 · 筛选外 3" not in scope_menu_text
            or "全选当前筛选结果（1）" not in scope_menu_text
            or "当前筛选内已选 0 条，新增选中 1 条；保留筛选外已选 3 条"
            not in scope_menu_text
            or "全部反选（1）" not in scope_menu_text
            or "扣除已选 0 条，选中其余 1 条" not in scope_menu_text
            or "仅选当前筛选结果（1）" not in scope_menu_text
            or "将移除筛选外已选 3 条" not in scope_menu_text
        ):
            raise AssertionError(
                f"选择范围菜单摘要、全部反选或筛选外动作异常: {scope_menu_text}"
            )
        disabled_page_action = scope_menu.locator(
            '[data-selection-scope-action="invert-page"]'
        )
        if (
            disabled_page_action.get_attribute("aria-disabled") != "true"
            or disabled_page_action.locator(
                ".selection-scope-item-reason"
            ).inner_text().strip()
            != "当前页没有可选择域名"
            or disabled_page_action.locator(".selection-scope-item-desc").count()
            != 0
        ):
            raise AssertionError(
                "禁用反本页动作应在副文案位置显示原因且不叠加普通副文案"
            )
        match_page.wait_for_function(
            "document.activeElement?.getAttribute('data-selection-scope-action') === 'toggle-filtered'",
            timeout=2_000,
        )
        match_page.keyboard.press("End")
        match_page.wait_for_function(
            "document.activeElement?.getAttribute('data-selection-scope-action') === 'only-filtered'",
            timeout=2_000,
        )
        match_page.keyboard.press("Home")
        match_page.wait_for_function(
            "document.activeElement?.getAttribute('data-selection-scope-action') === 'toggle-filtered'",
            timeout=2_000,
        )
        match_page.keyboard.press("Escape")
        scope_menu.wait_for(state="detached", timeout=5_000)
        if not match_page.evaluate(
            "document.activeElement?.hasAttribute('data-selection-scope-trigger')"
        ):
            raise AssertionError("选择范围菜单 Esc 关闭后未回焦触发按钮")
        scope_trigger.click()
        scope_menu = match_page.locator(".selection-scope-popover")
        scope_menu.wait_for(state="visible", timeout=5_000)
        wait_for_animations(match_page, ".selection-scope-popover")
        match_page.screenshot(
            path=os.path.join(shots, "zones_selection_scope_filtered_1440.png")
        )
        scope_menu.locator(
            '[data-selection-scope-action="only-filtered"]'
        ).click()
        scope_menu.wait_for(state="detached", timeout=5_000)
        match_page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 1",
            timeout=5_000,
        )
        match_bar_text = match_page.locator(".zones-bulk-bar").inner_text()
        if (
            "已选 1 个域名" not in match_bar_text
            or "（当前筛选内 1 · 筛选外 0）" not in match_bar_text
        ):
            raise AssertionError(
                f"仅选当前筛选结果后选择集合或摘要异常: {match_bar_text}"
            )
        match_page.locator('[aria-label="过滤域名"]').fill("")
        match_page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 1",
            timeout=5_000,
        )
        match_page.locator(".zones-bulk-bar").get_by_role(
            "button", name="清除选择", exact=True
        ).click()
        match_page.wait_for_selector(
            ".zones-bulk-bar", state="detached", timeout=5_000
        )
        match_page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 4",
            timeout=5_000,
        )

        # 单账号范围、关闭清理、无命中禁用确认、返回修改保留输入与 Esc 关闭。
        select_account_scope(match_page, "t1")
        match_page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 4",
            timeout=5_000,
        )
        if match_page.locator(".zones-bulk-bar").count() != 0:
            raise AssertionError("切换账号范围后应恢复该范围选择")
        match_more = open_zones_more(match_page)
        match_more.locator("[data-zone-list-select-trigger]").click()
        match_more.wait_for(state="detached", timeout=5_000)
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
        match_more = open_zones_more(match_page)
        match_more.locator("[data-zone-list-select-trigger]").click()
        match_more.wait_for(state="detached", timeout=5_000)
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
