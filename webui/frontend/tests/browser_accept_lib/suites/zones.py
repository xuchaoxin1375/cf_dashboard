# -*- coding: utf-8 -*-
"""域名管理列表：卡片视图、单行自适应工具栏与行/卡片摘要抽屉。"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone

from .zones_quick import run_quick_actions_checks


def run(ctx) -> None:
    api = ctx.api
    base = ctx.base
    browser = ctx.browser
    data_requests = ctx.data_requests
    directory_requests = ctx.directory_requests
    directory_state = ctx.directory_state
    errors = ctx.errors
    shots = ctx.shots
    timer = ctx.timer
    wait_for_animations = ctx.wait_for_animations
    wait_for_layout = ctx.wait_for_layout
    ZONES = ctx.ZONES
    activation_requests = ctx.activation_requests
    activation_failures = ctx.activation_failures
    records_failures = ctx.records_failures
    account_scope_display = ctx.account_scope_display
    account_scope_options = ctx.account_scope_options
    select_account_scope = ctx.select_account_scope
    hold_paths = ctx.hold_paths
    release_held = ctx.release_held

    timer.mark("域名表同步时间列、排序与重置。")
    saved_items = [dict(item) for item in ZONES["items"]]
    saved_total = ZONES["total"]
    ZONES["items"] = saved_items + [
        {
            "name": "pending.example.org",
            "status": "pending",
            "id": "z3",
            "name_servers": [
                "ns1.pending.example.org",
                "ns2.pending.example.org",
            ],
        }
    ]
    ZONES["total"] = len(ZONES["items"])
    example_sync_at = "2026-11-15T16:00:00+08:00"
    account_sync_at = "2026-11-15T17:00:00+08:00"
    shop_sync_at = (
        datetime.now(timezone.utc) - timedelta(hours=3, minutes=30)
    ).isoformat(timespec="milliseconds")
    for item in ZONES["items"]:
        if item["name"] == "example.com":
            item["synced_at"] = example_sync_at
        elif item["name"] == "shop.example.net":
            item["synced_at"] = shop_sync_at

    zone_errors: list[str] = []

    def new_page(width: int, height: int = 1000):
        page = browser.new_page(viewport={"width": width, "height": height})
        page.on("pageerror", lambda exc: zone_errors.append(f"{width}px pageerror: {exc}"))
        page.route("**/api/v1/**", api)
        return page

    def more_panel_selector(page) -> str:
        viewport = page.viewport_size or {}
        width = viewport.get("width", 1440)
        if width <= 800:
            return "dialog.table-sheet.toolbar-sheet"
        return ".popover-panel.toolbar-more-popover"

    def open_more(page):
        panel = page.locator(more_panel_selector(page))
        page.locator(".zones-toolbar [data-toolbar-more-trigger]").click()
        panel.wait_for(state="visible", timeout=5_000)
        return panel

    def close_sheet(page, sheet) -> None:
        page.keyboard.press("Escape")
        sheet.wait_for(state="detached", timeout=5_000)

    def card_labels(page, name: str) -> list[str]:
        return [
            text.strip()
            for text in page.locator(
                f'[data-zone-card="{name}"] .zones-card-fields dt'
            ).all_inner_texts()
        ]

    def data_request_count() -> int:
        """统计域名数据请求；忽略顶栏任务列表的 20s 后台轮询。"""
        return sum(
            1
            for method, path in data_requests
            if not (method == "GET" and path == "/api/v1/jobs")
        )

    def wait_display_focus_restore(page) -> None:
        page.wait_for_function(
            "document.activeElement?.hasAttribute('data-table-display-trigger') === true",
            timeout=5_000,
        )

    def assert_toolbar_single_row(page, width: int) -> str:
        metrics = page.evaluate(
            """() => {
              const toolbar = document.querySelector('.zones-toolbar');
              if (!toolbar) return { error: 'missing-toolbar' };
              const box = toolbar.getBoundingClientRect();
              const children = [...toolbar.children]
                .filter((el) => {
                  const style = getComputedStyle(el);
                  const rect = el.getBoundingClientRect();
                  return style.display !== 'none' && rect.width > 0 && rect.height > 0;
                })
                .map((el) => {
                  const rect = el.getBoundingClientRect();
                  return {
                    tag: el.tagName,
                    cls: el.className,
                    left: rect.left,
                    right: rect.right,
                    top: rect.top,
                    bottom: rect.bottom,
                    height: rect.height,
                  };
                });
              const more = toolbar.querySelector('[data-toolbar-more-trigger]');
              const moreRect = more ? more.getBoundingClientRect() : null;
              const account = toolbar.querySelector('[data-account-scope-trigger]');
              const accountRect = account ? account.getBoundingClientRect() : null;
              return {
                tier: toolbar.getAttribute('data-toolbar-tier'),
                box: { left: box.left, right: box.right, top: box.top, bottom: box.bottom, height: box.height },
                scrollWidth: toolbar.scrollWidth,
                clientWidth: toolbar.clientWidth,
                children,
                moreRight: moreRect ? moreRect.right : null,
                moreVisible: Boolean(moreRect && moreRect.width > 0),
                accountWidth: accountRect ? accountRect.width : null,
                pageOverflow: document.documentElement.scrollWidth - window.innerWidth,
              };
            }"""
        )
        if metrics.get("error"):
            raise AssertionError(f"{width} 工具栏缺失: {metrics}")
        if metrics["pageOverflow"] > 1:
            raise AssertionError(f"{width} 页面出现横向溢出: {metrics['pageOverflow']}px")
        if metrics["scrollWidth"] > metrics["clientWidth"] + 1:
            raise AssertionError(
                f"{width} 工具栏内容横向溢出: {metrics['scrollWidth']} > {metrics['clientWidth']}"
            )
        if metrics["box"]["height"] > 60:
            raise AssertionError(f"{width} 工具栏不是单行: 高度 {metrics['box']['height']}")
        for child in metrics["children"]:
            if (
                child["left"] < metrics["box"]["left"] - 1
                or child["right"] > metrics["box"]["right"] + 1
                or child["top"] < metrics["box"]["top"] - 1
                or child["bottom"] > metrics["box"]["bottom"] + 1
            ):
                raise AssertionError(f"{width} 工具栏子项越界: {child}")
        if not metrics["moreVisible"]:
            raise AssertionError(f"{width} 工具栏缺少更多操作入口")
        if metrics["moreRight"] is None or metrics["moreRight"] > metrics["box"]["right"] + 1:
            raise AssertionError(f"{width} 更多操作未对齐工具栏右侧: {metrics}")
        if metrics["accountWidth"] is None or metrics["accountWidth"] < 60:
            raise AssertionError(f"{width} 账号范围过窄: {metrics['accountWidth']}")
        return str(metrics["tier"])

    try:
        # ---------------- 1. 1440 桌面：单行工具栏、视图切换、卡片密度、摘要抽屉 ----------------
        page = new_page(1440)
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
        page.goto(base + "/zones", wait_until="domcontentloaded")
        page.wait_for_selector("[data-zones-page]", timeout=10_000)
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 3",
            timeout=10_000,
        )
        wait_for_layout(page)
        if page.locator(".zones-table").count() != 1 or page.locator(".zone-card").count() != 0:
            raise AssertionError("1440 默认应仅挂载表格视图")
        if page.evaluate("localStorage.getItem('cf-zones-view-mode')") is not None:
            raise AssertionError("默认视图不应写入显式偏好")

        # 逐条同步时间列：列位置、相对时间、精确时间、旧快照回退与按时间排序。
        zone_column_keys = page.locator(
            ".zones-table thead th[data-column-key]"
        ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
        if zone_column_keys != [
            "name",
            "account",
            "status",
            "syncedAt",
            "id",
            "nameservers",
        ]:
            raise AssertionError(f"域名表同步时间列位置异常: {zone_column_keys}")
        sync_headers = page.locator(
            ".zones-table thead th[data-column-key='syncedAt'] .th-label"
        ).all_inner_texts()
        if [text.strip() for text in sync_headers] != ["同步时间"]:
            raise AssertionError(f"同步时间表头异常: {sync_headers}")
        sync_cells = page.evaluate(
            """() => Object.fromEntries(
              [...document.querySelectorAll('[data-zone-row]')].map((row) => {
                const el = row.querySelector('time.zone-sync-time');
                return [
                  row.dataset.zoneRow,
                  el
                    ? {
                        text: (el.textContent || '').trim(),
                        dateTime: el.getAttribute('datetime'),
                        title: el.getAttribute('title') || '',
                        aria: el.getAttribute('aria-label') || '',
                      }
                    : null,
                ];
              })
            )"""
        )
        if set(sync_cells) != {
            "example.com",
            "shop.example.net",
            "pending.example.org",
        } or any(value is None for value in sync_cells.values()):
            raise AssertionError(f"域名行缺少同步时间: {sync_cells}")
        if sync_cells["example.com"]["dateTime"] != example_sync_at:
            raise AssertionError(
                f"example.com 应展示条目同步时间: {sync_cells['example.com']}"
            )
        if sync_cells["pending.example.org"]["dateTime"] != account_sync_at:
            raise AssertionError(
                f"旧条目缺失同步时间应回退账号时间: {sync_cells['pending.example.org']}"
            )
        if sync_cells["shop.example.net"]["dateTime"] != shop_sync_at:
            raise AssertionError(
                f"shop.example.net 应展示条目同步时间: {sync_cells['shop.example.net']}"
            )
        if sync_cells["shop.example.net"]["text"] != "3 小时前":
            raise AssertionError(
                f"同步时间相对时间异常: {sync_cells['shop.example.net']}"
            )
        if (
            not re.fullmatch(r"\d+ 天前", sync_cells["example.com"]["text"])
            or "同步时间：" not in sync_cells["example.com"]["title"]
            or sync_cells["example.com"]["aria"].find("天前") < 0
        ):
            raise AssertionError(
                f"同步时间精确提示或相对时间异常: {sync_cells['example.com']}"
            )
        sync_sort_button = page.locator(
            ".zones-table thead th[data-column-key='syncedAt'] .th-sort"
        )
        sync_sort_button.click()
        page.wait_for_function(
            "document.querySelector('.zones-table thead th[data-column-key=\"syncedAt\"]')?.getAttribute('aria-sort') === 'ascending'",
            timeout=5_000,
        )
        asc_order = page.locator("[data-zone-row]").evaluate_all(
            "(els) => els.map((el) => el.getAttribute('data-zone-row'))"
        )
        if asc_order != [
            "example.com",
            "pending.example.org",
            "shop.example.net",
        ]:
            raise AssertionError(f"按同步时间升序异常: {asc_order}")
        sync_sort_button.click()
        page.wait_for_function(
            "document.querySelector('.zones-table thead th[data-column-key=\"syncedAt\"]')?.getAttribute('aria-sort') === 'descending'",
            timeout=5_000,
        )
        desc_order = page.locator("[data-zone-row]").evaluate_all(
            "(els) => els.map((el) => el.getAttribute('data-zone-row'))"
        )
        if desc_order != [
            "shop.example.net",
            "pending.example.org",
            "example.com",
        ]:
            raise AssertionError(f"按同步时间降序异常: {desc_order}")
        sheet = open_more(page)
        sheet.get_by_role("button", name="重置排序", exact=True).click()
        sheet.wait_for(state="detached", timeout=5_000)
        page.wait_for_function(
            "document.querySelector('.zones-table thead th[data-column-key=\"syncedAt\"]')?.getAttribute('aria-sort') === 'none'",
            timeout=5_000,
        )
        page.screenshot(path=os.path.join(shots, "zones_sync_time_1440.png"))

        # 桌面端“更多操作”：锚定气泡、悬停预览/固定、回焦与跨断点关闭。
        timer.mark("桌面端更多操作：锚定气泡、悬停预览/固定、回焦与跨断点关闭。")
        more_page = new_page(1440)
        try:
            more_page.goto(base + "/zones", wait_until="domcontentloaded")
            more_page.wait_for_selector("[data-zones-page]", timeout=10_000)
            more_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 3",
                timeout=10_000,
            )
            more_trigger = more_page.locator(
                ".zones-toolbar [data-toolbar-more-trigger]"
            )
            more_panel = more_page.locator(
                ".popover-panel.toolbar-more-popover"
            )
            more_trigger.click()
            more_panel.wait_for(state="visible", timeout=5_000)
            wait_for_animations(
                more_page, ".popover-panel.toolbar-more-popover"
            )
            if more_page.locator("dialog.table-sheet.toolbar-sheet").count() != 0:
                raise AssertionError("桌面端更多操作不应使用底部 dialog")
            popover_metrics = more_page.evaluate(
                """() => {
                  const trigger = document.querySelector('[data-toolbar-more-trigger]');
                  const panel = document.querySelector('.popover-panel.toolbar-more-popover');
                  const arrow = panel?.querySelector('.popover-arrow');
                  const body = panel?.querySelector('.toolbar-more-body');
                  const header = panel?.querySelector('.toolbar-more-head');
                  const box = panel?.getBoundingClientRect();
                  const tbox = trigger?.getBoundingClientRect();
                  const abox = arrow?.getBoundingClientRect();
                  const style = panel ? getComputedStyle(panel) : null;
                  const bodyStyle = body ? getComputedStyle(body) : null;
                  return {
                    role: panel?.getAttribute('role'),
                    ariaModal: panel?.getAttribute('aria-modal'),
                    expanded: trigger?.getAttribute('aria-expanded'),
                    controlsMatch: trigger?.getAttribute('aria-controls') === panel?.id,
                    activeIsPanel: document.activeElement === panel,
                    position: style?.position,
                    anchored: panel?.getAttribute('data-anchored'),
                    placement: panel?.getAttribute('data-placement'),
                    width: box?.width,
                    top: box?.top,
                    bottom: box?.bottom,
                    left: box?.left,
                    right: box?.right,
                    triggerBottom: tbox?.bottom,
                    triggerCenter: tbox ? tbox.left + tbox.width / 2 : null,
                    arrowVisible: Boolean(arrow && style && getComputedStyle(arrow).display !== 'none'),
                    arrowCenter: abox ? abox.left + abox.width / 2 : null,
                    bodyOverflowY: bodyStyle?.overflowY,
                    headerOutsideBody: Boolean(header && body && !body.contains(header)),
                    pageOverflow: document.documentElement.scrollWidth - window.innerWidth,
                  };
                }"""
            )
            if (
                popover_metrics["role"] != "dialog"
                or popover_metrics["ariaModal"] is not None
                or popover_metrics["expanded"] != "true"
                or not popover_metrics["controlsMatch"]
                or not popover_metrics["activeIsPanel"]
                or popover_metrics["position"] != "fixed"
                or popover_metrics["anchored"] != "true"
                or popover_metrics["placement"] != "below"
            ):
                raise AssertionError(
                    f"桌面更多气泡语义或焦点异常: {popover_metrics}"
                )
            if (
                abs(popover_metrics["width"] - 360) > 1
                or popover_metrics["top"] < popover_metrics["triggerBottom"] + 10
                or popover_metrics["left"] < 11
                or popover_metrics["right"] > 1440 - 11
                or popover_metrics["bottom"] > 1001
                or not popover_metrics["arrowVisible"]
                or abs(
                    popover_metrics["arrowCenter"]
                    - popover_metrics["triggerCenter"]
                )
                > 24
                or popover_metrics["bodyOverflowY"] not in {"auto", "scroll"}
                or not popover_metrics["headerOutsideBody"]
                or popover_metrics["pageOverflow"] > 1
            ):
                raise AssertionError(
                    f"桌面更多气泡几何或滚动结构异常: {popover_metrics}"
                )
            more_page.screenshot(
                path=os.path.join(shots, "zones_more_popover_1440.png")
            )
            # 固定展开时点击外部关闭且不抢焦点。
            search_input = more_page.get_by_label("过滤域名", exact=True)
            search_input.click()
            more_panel.wait_for(state="detached", timeout=5_000)
            if not more_page.evaluate(
                "document.activeElement === document.querySelector('[aria-label=\"过滤域名\"]')"
            ):
                raise AssertionError("桌面更多气泡点外关闭抢走了点击目标焦点")
            # 键盘打开固定态：焦点进入面板、Tab 到关闭、Esc 回焦“更多”。
            more_trigger.focus()
            more_page.keyboard.press("Enter")
            more_panel.wait_for(state="visible", timeout=5_000)
            if not more_page.evaluate(
                "document.activeElement?.classList.contains('toolbar-more-popover') === true"
            ):
                raise AssertionError("键盘打开桌面更多气泡后焦点未进入面板")
            more_page.keyboard.press("Tab")
            if not more_page.evaluate(
                "Boolean(document.activeElement?.closest('.toolbar-more-popover')?.querySelector('.table-sheet-close'))"
            ):
                raise AssertionError("桌面更多气泡 Tab 未到达关闭按钮")
            more_page.keyboard.press("Escape")
            more_panel.wait_for(state="detached", timeout=5_000)
            if not more_page.evaluate(
                "document.activeElement?.hasAttribute('data-toolbar-more-trigger')"
            ):
                raise AssertionError("桌面更多气泡 Esc 关闭后未回焦更多按钮")
            # 关闭按钮关闭并回焦触发按钮。
            more_trigger.click()
            more_panel.wait_for(state="visible", timeout=5_000)
            more_panel.locator(".table-sheet-close").click()
            more_panel.wait_for(state="detached", timeout=5_000)
            if not more_page.evaluate(
                "document.activeElement?.hasAttribute('data-toolbar-more-trigger')"
            ):
                raise AssertionError("桌面更多气泡关闭按钮关闭后未回焦更多按钮")
            # 悬停预览：约 120ms 展开且不抢焦点；移入保持；移出约 200ms 收起。
            more_trigger.hover()
            more_page.wait_for_timeout(40)
            if more_panel.count() != 0:
                raise AssertionError("悬停更多按钮不应在 120ms 延迟内立即展开")
            more_panel.wait_for(state="visible", timeout=1_500)
            if more_page.evaluate(
                "Boolean(document.activeElement?.closest('.popover-panel.toolbar-more-popover'))"
            ):
                raise AssertionError("悬停预览更多气泡不应抢焦点")
            hover_box = more_panel.bounding_box()
            if not hover_box:
                raise AssertionError("悬停预览更多气泡缺少几何信息")
            more_page.mouse.move(
                hover_box["x"] + hover_box["width"] / 2,
                hover_box["y"] + min(40, hover_box["height"] / 2),
            )
            more_page.wait_for_timeout(260)
            if more_panel.count() != 1:
                raise AssertionError("指针移入更多气泡后未保持展开")
            more_page.mouse.move(12, 300)
            if more_panel.count() != 1:
                raise AssertionError("指针移出更多按钮与气泡后未保留收起宽限")
            more_panel.wait_for(state="detached", timeout=1_500)
            # 悬停预览已展开时点击“更多”转为固定展开，移出不收起，再点击关闭。
            more_trigger.hover()
            more_panel.wait_for(state="visible", timeout=1_500)
            more_trigger.click()
            more_page.wait_for_function(
                "document.activeElement?.classList.contains('toolbar-more-popover') === true",
                timeout=2_000,
            )
            more_page.mouse.move(12, 300)
            more_page.wait_for_timeout(280)
            if more_panel.count() != 1:
                raise AssertionError("悬停后点击固定的更多气泡不应因移出关闭")
            more_trigger.click()
            more_panel.wait_for(state="detached", timeout=5_000)
            # 触屏/笔指针不触发悬停预览。
            more_page.evaluate(
                """() => {
                  const trigger = document.querySelector('[data-toolbar-more-trigger]');
                  if (!trigger) return;
                  trigger.dispatchEvent(new PointerEvent('pointerout', { bubbles: true, pointerType: 'mouse' }));
                  trigger.dispatchEvent(new PointerEvent('pointerover', { bubbles: true, pointerType: 'touch', pointerId: 11, isPrimary: true }));
                }"""
            )
            more_page.wait_for_timeout(260)
            if more_panel.count() != 0:
                raise AssertionError("触屏指针不应触发更多按钮悬停预览")
            # 跨断点直接关闭当前浮层，不瞬切底部弹窗或双挂载。
            more_trigger.click()
            more_panel.wait_for(state="visible", timeout=5_000)
            more_page.set_viewport_size({"width": 800, "height": 900})
            more_panel.wait_for(state="detached", timeout=5_000)
            if (
                more_page.locator("dialog.table-sheet.toolbar-sheet").count() != 0
                or more_trigger.get_attribute("aria-expanded") != "false"
            ):
                raise AssertionError(
                    "跨到窄屏后更多浮层应直接关闭且不挂载底部弹窗: "
                    f"dialogs={more_page.locator('dialog.table-sheet.toolbar-sheet').count()}, "
                    f"expanded={more_trigger.get_attribute('aria-expanded')}, "
                    f"popovers={more_panel.count()}"
                )
            more_page.set_viewport_size({"width": 1440, "height": 1000})
            wait_for_layout(more_page)
            more_trigger.hover()
            more_panel.wait_for(state="visible", timeout=1_500)
            more_page.set_viewport_size({"width": 800, "height": 900})
            more_panel.wait_for(state="detached", timeout=5_000)
            if more_page.locator("dialog.table-sheet.toolbar-sheet").count() != 0:
                raise AssertionError("悬停预览跨到窄屏后不应切换为底部弹窗")
        finally:
            more_page.close()

        timer.mark("账号范围计数、KPI 概览与筛选联动。")
        scope_options = account_scope_options(page)
        if scope_options != [
            {"value": "__all__", "label": "全部账号", "count": "3"},
            {"value": "t1", "label": "t1", "count": "3"},
        ]:
            raise AssertionError(f"账号范围缓存计数异常: {scope_options}")
        scope_display = account_scope_display(page)
        if (
            scope_display["value"] != "__all__"
            or scope_display["label"] != "全部账号"
            or scope_display["count"] != "3"
            or "1 个账号" not in scope_display["title"]
            or "3 个域名" not in scope_display["title"]
        ):
            raise AssertionError(f"账号范围触发按钮展示异常: {scope_display}")

        # 账号下拉：说明计数口径、计数列右对齐、键盘打开/切换/回焦。
        scope_trigger = page.locator("[data-account-scope-trigger]")
        scope_trigger.click()
        scope_menu = page.locator('[role="listbox"][aria-label="账号范围"]')
        scope_menu.wait_for(state="visible", timeout=5_000)
        if "目录缓存" not in scope_menu.locator(".zones-account-menu-note").inner_text():
            raise AssertionError("账号范围下拉缺少缓存计数说明")
        count_layout = scope_menu.locator(
            "[data-account-scope-option]"
        ).evaluate_all(
            """(els) => els.map((el) => {
              const count = el.querySelector('.zones-account-option-count');
              const rect = count.getBoundingClientRect();
              const style = getComputedStyle(count);
              return {
                value: el.getAttribute('data-account-scope-option'),
                right: rect.right,
                textAlign: style.textAlign,
                numeric: style.fontVariantNumeric,
              };
            })"""
        )
        rights = [item["right"] for item in count_layout]
        if (
            any(item["textAlign"] != "right" for item in count_layout)
            or max(rights) - min(rights) > 1
            or any("tabular-nums" not in item["numeric"] for item in count_layout)
        ):
            raise AssertionError(f"账号范围计数列未右对齐: {count_layout}")
        page.keyboard.press("Escape")
        scope_menu.wait_for(state="detached", timeout=5_000)
        if not page.evaluate(
            "document.activeElement?.hasAttribute('data-account-scope-trigger')"
        ):
            raise AssertionError("Esc 关闭账号范围下拉后未回焦触发按钮")
        scope_trigger.focus()
        page.keyboard.press("ArrowDown")
        scope_menu.wait_for(state="visible", timeout=5_000)
        page.wait_for_function(
            "document.activeElement?.getAttribute('data-account-scope-option') === '__all__'",
            timeout=2_000,
        )
        page.keyboard.press("ArrowDown")
        if not page.evaluate(
            "document.activeElement?.getAttribute('data-account-scope-option') === 't1'"
        ):
            raise AssertionError("账号范围下拉方向键未移动到下一账号")
        page.keyboard.press("Enter")
        scope_menu.wait_for(state="detached", timeout=5_000)
        if (
            page.locator("[data-account-scope]").get_attribute(
                "data-account-scope-value"
            )
            != "t1"
            or not page.evaluate(
                "document.activeElement?.hasAttribute('data-account-scope-trigger')"
            )
        ):
            raise AssertionError("账号范围键盘选择未生效或未回焦触发按钮")
        select_account_scope(page, "__all__")
        if (
            page.locator("[data-account-scope]").get_attribute(
                "data-account-scope-value"
            )
            != "__all__"
        ):
            raise AssertionError("账号范围未切回全部账号")
        tier = assert_toolbar_single_row(page, 1440)
        if tier != "wide":
            raise AssertionError(f"1440 工具栏应为宽档，实际 {tier}")
        if not page.locator(".zones-toolbar .filter-trigger").is_visible():
            raise AssertionError("1440 宽档未内联条件筛选")
        if not page.locator(".zones-toolbar [data-table-display-trigger]").is_visible():
            raise AssertionError("1440 宽档未内联显示选项")
        if not page.locator(
            ".zones-toolbar [data-selection-scope-trigger]"
        ).is_visible():
            raise AssertionError("1440 宽档未内联选择范围")
        if not page.locator(".toolbar-inline-view-switch").is_visible():
            raise AssertionError("1440 宽档未内联视图切换")
        if page.locator(".zones-toolbar select[aria-label='状态筛选']").count() != 0:
            raise AssertionError("状态筛选不应常驻工具栏")
        if not page.get_by_label("过滤域名", exact=True).is_visible():
            raise AssertionError("1440 缺少内联域名搜索框")

        # 概览 KPI 卡片与通知铃铛：卡片展示实时指标并可筛选状态，默认配置说明收进通知。
        overview = page.locator(".zones-overview")
        if overview.count() != 1:
            raise AssertionError("1440 页眉下方缺少 KPI 概览区")
        overview_text = overview.inner_text()
        if (
            "全部账号" not in overview_text
            or "1 个账号" not in overview_text
            or "自动拉取已关闭" in overview_text
            or "手动模式" in overview_text
        ):
            raise AssertionError(f"1440 概览区内容异常: {overview_text}")
        if (
            overview.get_attribute("data-zones-auto-sync") != "off"
            or overview.get_attribute("data-directory-manual-mode") is None
        ):
            raise AssertionError("概览区缺少自动拉取状态属性")
        card_values = {
            "all": page.locator(
                '[data-zones-kpi-card="all"] [data-zones-kpi-value="all"]'
            ).inner_text().strip(),
            "pending": page.locator(
                '[data-zones-kpi-card="pending"] [data-zones-kpi-value="pending"]'
            ).inner_text().strip(),
            "moved": page.locator(
                '[data-zones-kpi-card="moved"] [data-zones-kpi-value="moved"]'
            ).inner_text().strip(),
            "cache": page.locator(
                '[data-zones-kpi-card="cache"] [data-zones-kpi-value="cache"]'
            ).inner_text().strip(),
        }
        if card_values != {
            "all": "3",
            "pending": "1",
            "moved": "0",
            "cache": "1/1",
        }:
            raise AssertionError(f"1440 KPI 卡片数值异常: {card_values}")
        if (
            page.locator('[data-zones-kpi-card="all"]').get_attribute(
                "aria-pressed"
            )
            != "true"
            or page.locator('[data-zones-kpi-card="pending"]').get_attribute(
                "aria-pressed"
            )
            != "false"
            or page.locator('[data-zones-kpi-card="moved"]').get_attribute(
                "aria-pressed"
            )
            != "false"
        ):
            raise AssertionError("默认应选中“全部域名”筛选卡片")
        if (
            page.locator('[data-zones-kpi-card="cache"]').get_attribute(
                "data-zones-cache-state"
            )
            != "fresh"
        ):
            raise AssertionError("默认缓存卡片状态应为 fresh")
        cache_card = page.locator('[data-zones-kpi-card="cache"]')
        cache_sync = cache_card.locator("[data-zones-cache-sync]")
        if (
            cache_card.evaluate("(el) => el.tagName") != "DIV"
            or cache_sync.count() != 1
            or cache_sync.evaluate("(el) => el.tagName") != "BUTTON"
            or cache_sync.get_attribute("aria-label") != "同步全部"
            or cache_sync.get_attribute("title") != "同步全部"
            or cache_sync.is_disabled()
            or cache_sync.get_attribute("aria-busy") is not None
        ):
            raise AssertionError("缓存卡应保持只读卡片且刷新图标为可用同步按钮")
        for filter_key in ("all", "pending", "moved"):
            if (
                page.locator(f'[data-zones-kpi-card="{filter_key}"]').evaluate(
                    "(el) => el.tagName"
                )
                != "BUTTON"
            ):
                raise AssertionError(f"状态筛选卡 {filter_key} 应保持按钮语义")
        cache_sync.focus()
        if not page.evaluate(
            "document.activeElement?.hasAttribute('data-zones-cache-sync')"
        ):
            raise AssertionError("缓存卡同步按钮不可键盘聚焦")
        if page.locator(".zones-overview .zones-count").count() != 0:
            raise AssertionError("未筛选时概览不应常驻显示筛选计数")
        if "自动拉取已关闭" in page.locator(".zones-head").inner_text():
            raise AssertionError("默认配置说明不应常驻页头")
        if page.get_by_role("button", name="刷新", exact=True).count() != 0:
            raise AssertionError("页头不应保留与同步面板重复的刷新按钮")
        tools_trigger = page.locator("[data-zones-tools-trigger]")
        if not tools_trigger.is_visible():
            raise AssertionError("页头缺少“工具”菜单入口")
        if (
            page.locator("[data-find-trigger]").count() != 0
            or page.locator("[data-list-removal-trigger]").count() != 0
            or page.locator("[data-moved-removal-trigger]").count() != 0
        ):
            raise AssertionError("低频查找/清理入口应收进工具菜单")
        tools_trigger.focus()
        page.keyboard.press("ArrowDown")
        tools_menu = page.locator('.bulk-tools-menu[aria-label="工具"]')
        tools_menu.wait_for(state="visible", timeout=5_000)
        page.wait_for_function(
            "document.activeElement?.hasAttribute('data-find-trigger')",
            timeout=2_000,
        )
        tool_titles = tools_menu.locator(
            ".bulk-tools-item-copy strong"
        ).all_inner_texts()
        if tool_titles != ["跨账号查找", "按清单移除", "移除待迁移"]:
            raise AssertionError(f"工具菜单动作异常: {tool_titles}")
        page.keyboard.press("Escape")
        tools_menu.wait_for(state="detached", timeout=5_000)
        if not page.evaluate(
            "document.activeElement?.hasAttribute('data-zones-tools-trigger')"
        ):
            raise AssertionError("Esc 关闭工具菜单后未回焦触发按钮")
        bell = page.locator("[data-zones-notice-trigger]")
        if not bell.is_visible():
            raise AssertionError("1440 页眉缺少通知铃铛")
        if not (bell.get_attribute("aria-label") or "").startswith("通知"):
            raise AssertionError("1440 页眉通知铃铛可访问名称异常")
        if (
            bell.get_attribute("aria-haspopup") != "dialog"
            or bell.get_attribute("aria-expanded") != "false"
        ):
            raise AssertionError("通知铃铛可访问属性异常")
        if page.locator(".zones-notice-badge").count() != 0:
            raise AssertionError("没有需关注提示时铃铛不应显示角标")
        bell.click()
        notice_popover = page.locator(".zones-notice-popover")
        notice_popover.wait_for(state="visible", timeout=5_000)
        notice_text = notice_popover.inner_text()
        if "自动拉取已关闭（严格手动）" not in notice_text:
            raise AssertionError(f"通知浮层缺少严格手动说明: {notice_text[:300]}")
        if notice_popover.locator('[data-zone-notice="zones-pending"]').count() != 1:
            raise AssertionError("通知浮层缺少待激活域名提示")
        if notice_popover.locator('a[href="/settings"]').count() != 1:
            raise AssertionError("通知浮层缺少前往设置入口")
        if page.locator(".zones-overview").inner_text().find("严格手动") >= 0:
            raise AssertionError("严格手动长说明不应回到概览常驻")
        if notice_popover.locator('[data-zone-notice="zones-pending"] a').count() != 0:
            raise AssertionError("待激活通知不应重复提供卡片已有的筛选动作")
        search_input = page.get_by_label("过滤域名", exact=True)
        search_input.click()
        notice_popover.wait_for(state="detached", timeout=5_000)
        if not page.evaluate(
            "document.activeElement?.getAttribute('aria-label') === '过滤域名'"
        ):
            raise AssertionError("点击外部关闭通知不应抢走焦点")
        bell.click()
        notice_popover.wait_for(state="visible", timeout=5_000)
        page.keyboard.press("Escape")
        notice_popover.wait_for(state="detached", timeout=5_000)
        if not page.evaluate(
            "document.activeElement?.hasAttribute('data-zones-notice-trigger')"
        ):
            raise AssertionError("Esc 关闭通知后未回焦铃铛")
        bell.click()
        notice_popover.wait_for(state="visible", timeout=5_000)
        page.wait_for_function(
            "document.activeElement?.getAttribute('aria-label') === '关闭通知'",
            timeout=2_000,
        )
        page.keyboard.press("Shift+Tab")
        notice_popover.wait_for(state="detached", timeout=5_000)
        if not page.evaluate(
            "document.activeElement?.hasAttribute('data-zones-notice-trigger')"
        ):
            raise AssertionError("Tab 离开通知后未回焦铃铛")

        # KPI 卡片可直接筛选状态，不发额外 API 请求；表格内同步出现生效筛选条与真实/全部计数。
        page.locator('[data-zones-kpi-card="pending"]').click()
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 1 && document.querySelector('[data-zone-row]')?.getAttribute('data-zone-row') === 'pending.example.org'",
            timeout=5_000,
        )
        if (
            page.locator('[data-zones-kpi-card="pending"]').get_attribute(
                "aria-pressed"
            )
            != "true"
            or page.locator('[data-zones-kpi-card="all"]').get_attribute(
                "aria-pressed"
            )
            != "false"
        ):
            raise AssertionError("KPI 卡片筛选状态未同步")
        active_bar = page.locator(".zones-panel [data-active-filter-bar]")
        if (
            active_bar.count() != 1
            or "状态 等于 待激活" not in active_bar.inner_text()
            or "筛选后 1 / 全部 3 个域名" not in active_bar.inner_text()
            or page.locator(".zones-pagination").inner_text().find("第 1–1 条，共 1 条（筛选前 3 条）")
            < 0
        ):
            raise AssertionError(
                f"待激活卡片筛选未在表格内联动回显: {active_bar.all_inner_texts()}"
            )
        more_trigger = page.locator(".zones-toolbar [data-toolbar-more-trigger]")
        if (
            more_trigger.get_attribute("aria-label") != "更多操作"
            or more_trigger.locator(".filter-trigger-count").count() != 0
        ):
            raise AssertionError("状态筛选生效后更多按钮不应显示筛选计数")
        sheet = open_more(page)
        if sheet.locator('select[aria-label="状态筛选"]').count() != 0:
            raise AssertionError("更多操作不应重复提供状态下拉")
        if sheet.locator(".toolbar-sheet-section").count() != 0:
            raise AssertionError("表格视图更多操作不应包含状态下拉分区")
        close_sheet(page, sheet)

        requests_before_cards = data_request_count()
        page.locator('[data-zones-kpi-card="moved"]').click()
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 0 && document.body.innerText.includes('没有匹配域名')",
            timeout=5_000,
        )
        if (
            page.locator('[data-zones-kpi-card="moved"]').get_attribute(
                "aria-pressed"
            )
            != "true"
            or page.locator(".zones-overview .zones-count").inner_text().strip()
            != "筛选 0/3"
            or "筛选后 0 / 全部 3 个域名" not in active_bar.inner_text()
            or page.locator("[data-zones-clear-filters]").count() != 1
        ):
            raise AssertionError("待迁移卡片筛选状态、空态清除入口或筛选计数异常")
        active_bar.get_by_role(
            "button", name="清除全部筛选", exact=True
        ).click()
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 3",
            timeout=5_000,
        )
        if (
            active_bar.count() != 0
            or page.locator('[data-zones-kpi-card="all"]').get_attribute(
                "aria-pressed"
            )
            != "true"
        ):
            raise AssertionError("清除全部筛选后未恢复全部行或卡片状态")
        page.locator('[data-zones-kpi-card="pending"]').click()
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 1 && document.querySelector('[data-zone-row]')?.getAttribute('data-zone-row') === 'pending.example.org'",
            timeout=5_000,
        )
        page.locator('[data-zones-kpi-card="all"]').click()
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 3",
            timeout=5_000,
        )
        if page.locator(".zones-overview .zones-count").count() != 0:
            raise AssertionError("恢复全部状态后应隐藏筛选计数")
        if data_request_count() != requests_before_cards:
            raise AssertionError("KPI 卡片筛选不应发起额外 API 请求")

        # 筛选结果等于全量时仍保持筛选回显；搜索/状态/条件组合进入统一筛选条并可单层或全部清除。
        search_input = page.get_by_label("过滤域名", exact=True)
        search_input.fill("example")
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 3",
            timeout=5_000,
        )
        if (
            page.locator(".zones-overview .zones-count").inner_text().strip()
            != "筛选 3/3"
            or active_bar.count() != 1
            or "搜索：example" not in active_bar.inner_text()
            or "筛选后 3 / 全部 3 个域名" not in active_bar.inner_text()
            or "筛选前 3 条" not in page.locator(".zones-pagination").inner_text()
        ):
            raise AssertionError("筛选结果等于全量或筛选条计数回显异常")
        search_input.fill("shop")
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 1",
            timeout=5_000,
        )
        search_input.fill("pending")
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 1 && !!document.querySelector('[data-zone-row=\"pending.example.org\"]')",
            timeout=5_000,
        )
        page.locator(".zones-toolbar .filter-trigger").click()
        filter_panel = page.locator(".popover-panel.filter-conditions-panel")
        filter_panel.wait_for(state="visible", timeout=5_000)
        if (
            filter_panel.locator(
                ".filter-condition-pinned, [data-zones-condition-status]"
            ).count()
            != 0
        ):
            raise AssertionError("条件筛选面板不应插入独立状态槽")
        filter_field_options = filter_panel.locator(
            ".filter-condition-field option"
        ).all_inner_texts()
        if filter_field_options != [
            "域名",
            "账号",
            "状态",
            "Zone ID",
            "Nameservers",
        ]:
            raise AssertionError(
                f"条件行字段应包含原生状态字段: {filter_field_options}"
            )
        filter_panel.get_by_label("第 1 条筛选值").fill("pending")
        filter_panel.get_by_role(
            "button", name="应用筛选", exact=True
        ).click()
        filter_panel.wait_for(state="detached", timeout=5_000)
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 1 && !!document.querySelector('[data-zone-row=\"pending.example.org\"]')",
            timeout=5_000,
        )
        condition_trigger = page.locator(".zones-toolbar .filter-trigger")
        if condition_trigger.locator(".filter-trigger-count").inner_text().strip() != "1":
            raise AssertionError("应用域名条件后条件筛选计数异常")
        page.locator('[data-zones-kpi-card="pending"]').click()
        page.wait_for_timeout(150)
        active_bar = page.locator(".zones-panel [data-active-filter-bar]")
        bar_text = active_bar.inner_text()
        if (
            "状态 等于 待激活" not in bar_text
            or "搜索：pending" not in bar_text
            or "域名 包含 pending" not in bar_text
            or "全部满足 (AND)" not in bar_text
            or "筛选后 1 / 全部 3 个域名" not in bar_text
            or page.locator(".zones-pagination").inner_text().find("（筛选前 3 条）") < 0
        ):
            raise AssertionError(f"组合筛选条内容异常: {bar_text}")
        if condition_trigger.locator(".filter-trigger-count").inner_text().strip() != "2":
            raise AssertionError("卡片状态与条件行应计入同一条件面板计数")
        active_bar.get_by_role(
            "button", name="移除筛选：搜索 pending", exact=True
        ).click()
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 1 && document.querySelector('[aria-label=\"过滤域名\"]')?.value === ''",
            timeout=5_000,
        )
        if (
            "搜索：pending" in active_bar.inner_text()
            or "状态 等于 待激活" not in active_bar.inner_text()
            or "域名 包含 pending" not in active_bar.inner_text()
        ):
            raise AssertionError("移除搜索 chip 未只清除搜索层")
        if condition_trigger.locator(".filter-trigger-count").inner_text().strip() != "2":
            raise AssertionError("移除搜索 chip 不应清除状态或域名条件")
        active_bar.get_by_role(
            "button", name="清除全部筛选", exact=True
        ).click()
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 3",
            timeout=5_000,
        )
        if (
            active_bar.count() != 0
            or page.get_by_label("过滤域名", exact=True).input_value() != ""
            or page.locator('[data-zones-kpi-card="all"]').get_attribute("aria-pressed") != "true"
            or condition_trigger.locator(".filter-trigger-count").count() != 0
        ):
            raise AssertionError("统一清除全部筛选后仍有筛选层残留")
        requests_before_switch_search = data_request_count()

        # 切换视图保留搜索、页码等状态，不发起额外请求，不渲染旧卡片容器。
        timer.mark("卡片视图、显示选项、排序与选择本页。")
        page.get_by_label("过滤域名", exact=True).fill("shop")
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 1",
            timeout=5_000,
        )
        filter_count = page.locator(".zones-overview .zones-count")
        if filter_count.count() != 1 or filter_count.inner_text().strip() != "筛选 1/3":
            raise AssertionError(
                f"筛选生效时概览应显示筛选计数: {filter_count.all_inner_texts()}"
            )
        if account_scope_options(page) != scope_options:
            raise AssertionError("账号范围缓存计数不应随当前搜索变化")
        if account_scope_display(page)["count"] != "3":
            raise AssertionError("账号范围触发按钮计数不应随当前搜索变化")
        requests_before_switch = data_request_count()
        if requests_before_switch != requests_before_switch_search:
            raise AssertionError(
                "组合筛选与清除不应发起额外 API 请求: "
                f"count {requests_before_switch_search} -> {requests_before_switch}; "
                f"recent={data_requests[-6:]}"
            )
        page.locator(".toolbar-inline-view-switch").get_by_role(
            "button", name="卡片视图", exact=True
        ).click()
        page.wait_for_selector(".zones-card-grid", timeout=5_000)
        if page.locator(".zones-table").count() != 0 or page.locator(".zone-card").count() != 1:
            raise AssertionError("切换到卡片视图后应只挂载卡片 DOM")
        if page.evaluate("localStorage.getItem('cf-zones-view-mode')") != "card":
            raise AssertionError("切换卡片视图未写入显式偏好")
        if page.get_by_label("过滤域名", exact=True).input_value() != "shop":
            raise AssertionError("切换视图丢失搜索条件")
        if data_request_count() != requests_before_switch:
            raise AssertionError("切换视图不应发起额外 API 请求")
        if page.locator(".zones-sort").count() != 0:
            raise AssertionError("卡片视图不应保留旧版顶部排序控制条")
        if card_labels(page, "shop.example.net") != [
            "账号",
            "状态",
            "同步时间",
            "Zone ID",
            "Nameservers",
        ]:
            raise AssertionError(
                f"简洁卡片摘要字段/键名异常: {card_labels(page, 'shop.example.net')}"
            )
        card_sync_cell = page.locator(
            '[data-zone-card="shop.example.net"] [data-card-field="syncedAt"] time.zone-sync-time'
        )
        if (
            card_sync_cell.count() != 1
            or card_sync_cell.inner_text().strip() != "3 小时前"
            or card_sync_cell.get_attribute("datetime") != shop_sync_at
            or "同步时间：" not in (card_sync_cell.get_attribute("title") or "")
        ):
            raise AssertionError("简洁卡片缺少条目同步时间或精确提示")
        if page.locator('[data-zone-card="shop.example.net"] [data-card-field="rawStatus"]').count() != 0:
            raise AssertionError("简洁卡片不应展示原始状态")
        if not page.locator('[data-zone-card="shop.example.net"] .zone-card-expand').is_visible():
            raise AssertionError("简洁卡片缺少“更多字段与操作”入口")
        page.screenshot(path=os.path.join(shots, "zones_card_wide_1440.png"))
        page.locator(".zones-toolbar [data-selection-scope-trigger]").click()
        zones_scope_menu = page.locator(".selection-scope-popover")
        zones_scope_menu.wait_for(state="visible", timeout=5_000)
        wait_for_animations(page, ".selection-scope-popover")
        page.screenshot(
            path=os.path.join(shots, "zones_selection_scope_1440.png")
        )
        page.keyboard.press("Escape")
        zones_scope_menu.wait_for(state="detached", timeout=5_000)

        # 宽档卡片视图“更多操作”包含列表头等价入口，且不重复行内动作/视图切换。
        sheet = open_more(page)
        sheet_text = sheet.inner_text()
        if "显示 1/3" not in sheet_text or "全部账号" not in sheet_text:
            raise AssertionError(f"更多弹窗摘要缺少计数: {sheet_text[:200]}")
        if sheet.locator('[data-toolbar-action="condition-filter"]').count() != 0:
            raise AssertionError("行内条件筛选不应在更多弹窗重复")
        if sheet.locator('[data-toolbar-action="display-options"]').count() != 0:
            raise AssertionError("行内显示选项不应在更多弹窗重复")
        if "列表视图" in sheet.locator(".toolbar-sheet-extra").inner_text():
            raise AssertionError("宽档行内视图切换不应在更多弹窗重复")
        if sheet.locator('select[aria-label="状态筛选"]').count() != 0:
            raise AssertionError("卡片视图更多弹窗不应重复提供状态下拉")
        if "状态" in [
            label.strip()
            for label in sheet.locator(".toolbar-sheet-section-label").all_inner_texts()
        ]:
            raise AssertionError("卡片视图更多弹窗不应包含状态分区")
        if sheet.locator('select[aria-label="排序"]').count() != 1:
            raise AssertionError("卡片视图更多弹窗缺少排序分区")
        card_display = sheet.locator('[aria-label="卡片显示模式"]')
        if (
            card_display.get_by_role("button", name="简洁", exact=True).get_attribute("aria-pressed")
            != "true"
        ):
            raise AssertionError("卡片默认应为简洁模式")
        card_display.get_by_role("button", name="详细", exact=True).click()
        sheet.wait_for(state="detached", timeout=5_000)
        if page.evaluate("localStorage.getItem('cf-zones-card-display-mode')") != "detailed":
            raise AssertionError("卡片详细模式未持久化")
        if (
            page.locator('[data-zone-card="shop.example.net"]').get_attribute("data-display-mode")
            != "detailed"
        ):
            raise AssertionError("卡片未切换到详细模式")
        if card_labels(page, "shop.example.net") != [
            "账号",
            "状态",
            "同步时间",
            "Zone ID",
            "Nameservers",
            "原始状态",
        ]:
            raise AssertionError(
                f"详细卡片字段顺序异常: {card_labels(page, 'shop.example.net')}"
            )
        if page.locator('[data-zone-card="shop.example.net"] .zone-card-expand').count() != 0:
            raise AssertionError("详细卡片不应显示展开按钮")

        # 简洁模式遵循显示选项列显隐；详细模式忽略列显隐。
        sheet = open_more(page)
        sheet.locator('[aria-label="卡片显示模式"]').get_by_role(
            "button", name="简洁", exact=True
        ).click()
        sheet.wait_for(state="detached", timeout=5_000)
        page.locator(".zones-toolbar [data-table-display-trigger]").click()
        display_panel = page.locator(".popover-panel.display-panel")
        display_panel.wait_for(state="visible", timeout=5_000)
        for label in ("Zone ID", "Nameservers"):
            display_panel.locator(".display-item", has_text=label).locator(
                "input[type=checkbox]"
            ).uncheck()
        display_panel.get_by_role("button", name="完成", exact=True).click()
        display_panel.wait_for(state="detached", timeout=5_000)
        wait_display_focus_restore(page)
        wait_for_layout(page)
        if card_labels(page, "shop.example.net") != [
            "账号",
            "状态",
            "同步时间",
        ]:
            raise AssertionError(
                f"简洁卡片未遵循显示选项列显隐: {card_labels(page, 'shop.example.net')}"
            )
        sheet = open_more(page)
        sheet.locator('[aria-label="卡片显示模式"]').get_by_role(
            "button", name="详细", exact=True
        ).click()
        sheet.wait_for(state="detached", timeout=5_000)
        if card_labels(page, "shop.example.net") != [
            "账号",
            "状态",
            "同步时间",
            "Zone ID",
            "Nameservers",
            "原始状态",
        ]:
            raise AssertionError(
                f"详细卡片未忽略显示选项列显隐: {card_labels(page, 'shop.example.net')}"
            )
        page.locator(".zones-toolbar [data-table-display-trigger]").click()
        display_panel = page.locator(".popover-panel.display-panel")
        display_panel.wait_for(state="visible", timeout=5_000)
        card_store_key = (
            "cf-zones-directory-cols"
            if page.evaluate(
                "Boolean(localStorage.getItem('cf-zones-directory-cols'))"
            )
            else "cf-zones-cols"
        )
        card_widths_before = json.loads(
            page.evaluate("(key) => localStorage.getItem(key)", card_store_key)
        )["widths"]
        display_panel.get_by_role("tab", name="列宽", exact=True).click()
        if (
            not display_panel.locator("[data-display-fit-all]").is_disabled()
            or display_panel.locator(
                "[data-display-fit-column]:not(:disabled)"
            ).count()
            != 0
            or "当前为卡片视图，切换到表格视图后可用"
            not in display_panel.locator(".display-fit-note").inner_text()
            or "（隐藏）"
            not in display_panel.locator(
                '[data-display-width-key="id"]'
            ).inner_text()
        ):
            raise AssertionError("域名卡片视图列宽自适应应禁用并显示原因")
        card_widths_after = json.loads(
            page.evaluate("(key) => localStorage.getItem(key)", card_store_key)
        )["widths"]
        if card_widths_after != card_widths_before:
            raise AssertionError("域名卡片视图禁用态不应改写列宽")
        display_panel.get_by_role("tab", name="显示列", exact=True).click()
        for label in ("Zone ID", "Nameservers"):
            display_panel.locator(".display-item", has_text=label).locator(
                "input[type=checkbox]"
            ).check()
        display_panel.get_by_role("button", name="完成", exact=True).click()
        display_panel.wait_for(state="detached", timeout=5_000)
        wait_display_focus_restore(page)

        # 清除搜索后卡片排序与选择本页。
        page.get_by_label("过滤域名", exact=True).fill("")
        try:
            page.wait_for_function(
                "document.querySelectorAll('[data-zone-card]').length === 3",
                timeout=5_000,
            )
        except Exception as exc:
            state = page.evaluate(
                """() => ({
                  filter: document.querySelector('[aria-label="过滤域名"]')?.value,
                  viewMode: localStorage.getItem('cf-zones-view-mode'),
                  cards: document.querySelectorAll('[data-zone-card]').length,
                  rows: document.querySelectorAll('[data-zone-row]').length,
                  table: !!document.querySelector('.zones-table'),
                  grid: !!document.querySelector('.zones-card-grid'),
                  activeBar: document.querySelector('[data-active-filter-bar]')?.textContent || '',
                  bodyText: document.body.innerText.slice(0, 500),
                })"""
            )
            raise AssertionError(
                f"清除搜索后未恢复 3 张卡片: {state}; "
                f"errors={zone_errors}; recent={data_requests[-6:]}"
            ) from exc
        sheet = open_more(page)
        sheet.locator('select[aria-label="排序"]').select_option("-name")
        sheet.wait_for(state="detached", timeout=5_000)
        wait_for_layout(page)
        if (
            page.locator(".zone-card .zone-name-button").first.inner_text().strip()
            != "shop.example.net"
        ):
            raise AssertionError("卡片排序未按名称降序生效")
        sheet = open_more(page)
        sheet.locator('select[aria-label="排序"]').select_option("")
        sheet.wait_for(state="detached", timeout=5_000)
        sheet = open_more(page)
        sheet.get_by_role(
            "button", name="选择本页全部 3 个域名", exact=True
        ).click()
        sheet.wait_for(state="detached", timeout=5_000)
        page.wait_for_selector(".zones-bulk-bar", timeout=5_000)
        card_zone_bulk = page.locator(".zones-bulk-bar")
        if "已选 3 个域名" not in card_zone_bulk.inner_text():
            raise AssertionError("卡片选择本页全部未生效")
        if "反选当前页（3）" not in card_zone_bulk.inner_text():
            raise AssertionError("域名批量条缺少反选当前页")
        page.screenshot(
            path=os.path.join(shots, "zones_selection_bulk_card_1440.png")
        )
        card_zone_bulk.locator("[data-zone-invert-page]").click()
        page.wait_for_selector(".zones-bulk-bar", state="detached", timeout=5_000)

        # 切回表格视图并验证摘要抽屉（宽屏非模态分层覆盖）。
        timer.mark("宽屏摘要抽屉、复制/催激活、键盘与点外关闭。")
        page.locator(".toolbar-inline-view-switch").get_by_role(
            "button", name="表格视图", exact=True
        ).click()
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 3",
            timeout=5_000,
        )
        if page.locator(".zone-card").count() != 0 or page.locator(".zones-table").count() != 1:
            raise AssertionError("切回表格后应只挂载表格 DOM")
        if page.evaluate("localStorage.getItem('cf-zones-view-mode')") != "table":
            raise AssertionError("切换表格视图未写入显式偏好")
        wait_for_layout(page)
        layout_before = page.evaluate(
            """() => ({
              main: document.querySelector('.main').getBoundingClientRect().width,
              bodyClass: document.body.className,
            })"""
        )
        page.locator('[data-zone-row="example.com"] td').nth(4).click()
        drawer = page.locator(".side-summary-drawer")
        drawer.wait_for(state="visible", timeout=5_000)
        wait_for_animations(page, ".side-summary-drawer")
        drawer_metrics = page.evaluate(
            """() => {
              const drawer = document.querySelector('.side-summary-drawer');
              if (!drawer) return { error: 'missing-drawer' };
              const style = getComputedStyle(drawer);
              const box = drawer.getBoundingClientRect();
              const active = document.activeElement;
              return {
                role: drawer.getAttribute('role'),
                modal: drawer.getAttribute('aria-modal'),
                presentation: drawer.getAttribute('data-presentation'),
                position: style.position,
                top: box.top,
                right: document.documentElement.clientWidth - box.right,
                width: box.width,
                boxShadow: style.boxShadow,
                borderLeftWidth: style.borderLeftWidth,
                overflowX: document.documentElement.scrollWidth - window.innerWidth,
                activeInside: Boolean(active && drawer.contains(active)),
                mainWidth: document.querySelector('.main').getBoundingClientRect().width,
                bodyClass: document.body.className,
                backdropCount: document.querySelectorAll('.modal-backdrop').length,
              };
            }"""
        )
        if drawer_metrics.get("error"):
            raise AssertionError(f"摘要抽屉未挂载: {drawer_metrics}")
        if (
            drawer_metrics["role"] != "dialog"
            or drawer_metrics["modal"] != "false"
            or drawer_metrics["presentation"] != "overlay"
            or drawer_metrics["position"] != "fixed"
            or abs(drawer_metrics["top"] - 56) > 1
            or drawer_metrics["right"] < -1
            or drawer_metrics["right"] > 16
            or not (300 <= drawer_metrics["width"] <= 360)
            or drawer_metrics["boxShadow"] == "none"
            or drawer_metrics["borderLeftWidth"] != "1px"
            or drawer_metrics["activeInside"]
            or abs(drawer_metrics["mainWidth"] - layout_before["main"]) > 1
            or drawer_metrics["bodyClass"] != layout_before["bodyClass"]
            or drawer_metrics["backdropCount"] != 0
            or drawer_metrics["overflowX"] > 1
        ):
            raise AssertionError(f"宽屏摘要抽屉形态不符合非模态分层覆盖: {drawer_metrics}")
        drawer_text = drawer.inner_text()
        for expected in (
            "example.com",
            "同步时间",
            "t1",
            "已激活",
            "active",
            "z1",
            "ns1.example.com",
            "套餐",
            "Free",
            "类型",
            "full",
            "暂停",
            "未暂停",
            "开发模式",
            "关闭",
            "创建时间",
            "激活时间",
            "修改时间",
            "原始 Nameservers",
            "orig.example.com",
            "Cloudflare 账号",
            "CF t1",
        ):
            if expected not in drawer_text:
                raise AssertionError(f"摘要抽屉缺少字段 {expected}: {drawer_text[:400]}")
        for field in (
            "syncedAt",
            "createdOn",
            "activatedOn",
            "modifiedOn",
            "originalNameServers",
        ):
            if drawer.locator(f'[data-summary-field="{field}"]').count() != 1:
                raise AssertionError(f"摘要抽屉缺少快照字段: {field}")
        sync_summary = drawer.locator('[data-summary-value="syncedAt"]').inner_text()
        if (
            not re.search(r"\d+ 天前 · \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", sync_summary)
        ):
            raise AssertionError(f"摘要同步时间未同时显示相对与精确时间: {sync_summary!r}")

        # 只读邮箱转发与 DNS 摘要：缓存缺失时只读加载，展示摘要字段与预览。
        email_section = drawer.locator('[data-summary-section="email"]')
        dns_section = drawer.locator('[data-summary-section="dns"]')
        email_section.locator(
            '[data-summary-section-field="emailStatus"]'
        ).wait_for(timeout=5_000)
        dns_section.locator(
            '[data-summary-section-field="dnsTotal"]'
        ).wait_for(timeout=5_000)
        email_expected = {
            "emailStatus": "未启用",
            "emailSubaddress": "未启用",
            "emailCatchAll": "未开启",
            "emailRules": "3 条（3 条启用）",
            "emailMx": "1 条 Cloudflare MX",
        }
        for field, expected in email_expected.items():
            actual = email_section.locator(
                f'[data-summary-section-field="{field}"]'
            ).inner_text().strip()
            if actual != expected:
                raise AssertionError(
                    f"邮箱摘要字段 {field} 异常: {actual!r} != {expected!r}"
                )
        dns_expected = {
            "dnsTotal": "3 条",
            "dnsTypes": "A 2 · CNAME 1",
            "dnsProxied": "2 条",
        }
        for field, expected in dns_expected.items():
            actual = dns_section.locator(
                f'[data-summary-section-field="{field}"]'
            ).inner_text().strip()
            if actual != expected:
                raise AssertionError(
                    f"DNS 摘要字段 {field} 异常: {actual!r} != {expected!r}"
                )
        record_rows = dns_section.locator("[data-summary-record]")
        if record_rows.count() != 3:
            raise AssertionError(f"DNS 预览条数异常: {record_rows.count()}")
        first_record_text = record_rows.first.inner_text()
        for expected in ("A", "example.com", "203.0.113.10", "已代理"):
            if expected not in first_record_text:
                raise AssertionError(
                    f"DNS 预览首条缺少 {expected}: {first_record_text!r}"
                )
        third_record_text = record_rows.nth(2).inner_text()
        if "CNAME" not in third_record_text or "origin.example.net" not in third_record_text:
            raise AssertionError(f"DNS 预览缺少 CNAME 记录: {third_record_text!r}")
        if "已代理" in third_record_text:
            raise AssertionError("未代理 DNS 记录不应标注已代理")
        for path in ("/api/v1/records", "/api/v1/email-routing/status"):
            if ("GET", path) not in data_requests:
                raise AssertionError(f"摘要抽屉未发起只读加载: {path}")
            if any(
                method != "GET" and request_path == path
                for method, request_path in data_requests
            ):
                raise AssertionError(f"摘要抽屉不应写入 {path}")

        if drawer.locator('[data-summary-action="detail"]').count() != 1:
            raise AssertionError("摘要抽屉缺少详情动作")
        if drawer.locator('[data-summary-action="email"]').count() != 1:
            raise AssertionError("摘要抽屉缺少邮箱动作")
        if drawer.locator('[data-summary-action="copy-ns"]').count() != 1:
            raise AssertionError("摘要抽屉缺少复制 NS 动作")
        if drawer.locator('[data-summary-action="copy-id"]').count() != 1:
            raise AssertionError("摘要抽屉缺少复制 Zone ID 动作")
        if drawer.locator('[data-summary-action="activate"]').count() != 0:
            raise AssertionError("已激活域名不应显示催激活动作")
        if page.locator('[data-zone-row="example.com"]').get_attribute("data-active") != "true":
            raise AssertionError("摘要抽屉打开后当前行缺少活动标识")
        detail_href = drawer.locator('[data-summary-action="detail"]').get_attribute("href")
        email_href = drawer.locator('[data-summary-action="email"]').get_attribute("href")
        if detail_href != "/zones/t1/example.com" or email_href != "/zones/t1/example.com":
            raise AssertionError(f"摘要抽屉详情/邮箱链接异常: {detail_href} / {email_href}")
        active_row_marker = page.evaluate(
            """() => {
              const cell = document.querySelector('[data-zone-row="example.com"] td');
              return cell ? getComputedStyle(cell).boxShadow : '';
            }"""
        )
        if active_row_marker in {"", "none"}:
            raise AssertionError(f"活动行缺少视觉强调: {active_row_marker!r}")
        # 允许适度阴影与聚焦层次；焦点进入抽屉仅做视觉强调，不阻断外部点击（下文点击另一行验证）。
        drawer.locator(".side-summary-close").focus()
        page.wait_for_function(
            """(baseline) => {
              const drawer = document.querySelector('.side-summary-drawer');
              return Boolean(
                drawer
                && drawer.matches(':focus-within')
                && getComputedStyle(drawer).boxShadow !== baseline
              );
            }""",
            arg=drawer_metrics["boxShadow"],
            timeout=3_000,
        )
        focused_shadow = page.evaluate(
            "getComputedStyle(document.querySelector('.side-summary-drawer')).boxShadow"
        )
        if focused_shadow in {"", "none"} or focused_shadow == drawer_metrics["boxShadow"]:
            raise AssertionError(f"摘要抽屉 focus-within 缺少聚焦层次: {focused_shadow!r}")
        page.screenshot(path=os.path.join(shots, "zones_summary_drawer_1440.png"))

        # 点击另一行直接切换内容，不重挂载抽屉元素。
        page.evaluate(
            "window.__zoneSummaryNode = document.querySelector('.side-summary-drawer'); true"
        )
        page.locator('[data-zone-row="shop.example.net"] td').nth(4).click()
        page.wait_for_function(
            "document.querySelector('.side-summary-drawer h2')?.textContent?.trim() === 'shop.example.net'",
            timeout=5_000,
        )
        if not page.evaluate(
            "document.querySelector('.side-summary-drawer') === window.__zoneSummaryNode"
        ):
            raise AssertionError("切换到另一行不应重新挂载摘要抽屉")
        if page.locator('[data-zone-row="shop.example.net"]').get_attribute("data-active") != "true":
            raise AssertionError("切换摘要后新行缺少活动标识")
        if page.locator('[data-zone-row="example.com"]').get_attribute("data-active") is not None:
            raise AssertionError("切换摘要后旧行仍保留活动标识")

        drawer.locator('[data-summary-action="copy-ns"]').click()
        page.wait_for_function(
            "document.querySelector('.toast')?.textContent.includes('已复制 shop.example.net 的 2 个 NS')",
            timeout=5_000,
        )
        copied_ns = page.evaluate("navigator.clipboard.readText()").replace(
            "\r\n", "\n"
        )
        if copied_ns != "ns1.example.net\nns2.example.net":
            raise AssertionError(f"摘要抽屉复制 NS 内容异常: {copied_ns!r}")
        drawer.locator('[data-summary-action="copy-id"]').click()
        page.wait_for_function(
            "document.querySelector('.toast')?.textContent.includes('已复制 shop.example.net 的 Zone ID')",
            timeout=5_000,
        )
        if page.evaluate("navigator.clipboard.readText()").strip() != "z2":
            raise AssertionError("摘要抽屉复制 Zone ID 内容异常")
        if drawer.count() != 1:
            raise AssertionError("复制动作不应关闭摘要抽屉")

        # Esc 关闭并回焦当前行名称按钮。
        page.keyboard.press("Escape")
        drawer.wait_for(state="detached", timeout=5_000)
        wait_for_layout(page)
        if not page.evaluate(
            "document.activeElement?.classList.contains('zone-name-button') && document.activeElement?.closest('[data-zone-row]')?.getAttribute('data-zone-row') === 'shop.example.net'"
        ):
            raise AssertionError("Esc 关闭摘要后焦点未回到当前行名称按钮")

        # 键盘名称按钮打开待激活域名抽屉；DNS 摘要失败可就地重试后展示，再催激活。
        records_failures["remaining"] = 2
        page.locator('[data-zone-row="pending.example.org"] .zone-name-button').click()
        drawer.wait_for(state="visible", timeout=5_000)
        if "pending.example.org" not in drawer.locator("h2").inner_text():
            raise AssertionError("名称按钮未打开对应域名摘要")
        dns_error = drawer.locator(
            '[data-summary-section="dns"] [data-summary-section-state="error"]'
        )
        dns_error.wait_for(timeout=8_000)
        if "读取失败" not in dns_error.inner_text():
            raise AssertionError(f"DNS 摘要错误态文案异常: {dns_error.inner_text()!r}")
        drawer.locator('[data-summary-retry="dns"]').click()
        drawer.locator(
            '[data-summary-section="dns"] [data-summary-section-field="dnsTotal"]'
        ).wait_for(timeout=5_000)
        if "3 条" not in drawer.locator(
            '[data-summary-section="dns"] [data-summary-section-field="dnsTotal"]'
        ).inner_text():
            raise AssertionError("DNS 摘要重试后未恢复数据")
        activate_action = drawer.locator('[data-summary-action="activate"]')
        if activate_action.count() != 1:
            raise AssertionError("待激活域名摘要缺少催激活动作")
        activation_requests.clear()
        activate_action.click()
        page.wait_for_function(
            "document.querySelector('.toast')?.textContent.includes('已请求催激活：pending.example.org')",
            timeout=5_000,
        )
        if activation_requests != [{"account": "t1", "zone": "pending.example.org"}]:
            raise AssertionError(f"摘要抽屉催激活请求异常: {activation_requests}")
        if drawer.count() != 1:
            raise AssertionError("催激活后摘要抽屉应保持打开")

        # 宽屏点击抽屉外部默认关闭且不抢走实际点击目标焦点。
        search_input = page.get_by_label("过滤域名", exact=True)
        search_input.click()
        drawer.wait_for(state="detached", timeout=5_000)
        wait_for_layout(page)
        if not page.evaluate(
            "document.activeElement?.getAttribute('aria-label') === '过滤域名'"
        ):
            raise AssertionError("宽屏点外关闭摘要不应抢走实际点击目标焦点")

        # 重新打开：点击抽屉内部不关闭，关闭按钮关闭后回焦当前行。
        page.locator('[data-zone-row="pending.example.org"] .zone-name-button').click()
        drawer.wait_for(state="visible", timeout=5_000)
        drawer.locator('[data-summary-field="zoneId"]').click()
        if drawer.count() != 1:
            raise AssertionError("点击抽屉内部不应关闭摘要")
        drawer.locator(".side-summary-close").click()
        drawer.wait_for(state="detached", timeout=5_000)
        wait_for_layout(page)
        if not page.evaluate(
            "document.activeElement?.closest('[data-zone-row]')?.getAttribute('data-zone-row') === 'pending.example.org'"
        ):
            raise AssertionError("关闭按钮关闭摘要后焦点未回到当前行")

        # 点击勾选框与文本选择不触发摘要抽屉。
        page.locator('[data-zone-row="example.com"] .check-cell input').check()
        page.wait_for_selector(".zones-bulk-bar", timeout=5_000)
        if page.locator(".side-summary-drawer").count() != 0:
            raise AssertionError("点击勾选框不应触发摘要抽屉")
        page.locator('[data-zone-row="example.com"] .check-cell input').uncheck()
        page.wait_for_selector(".zones-bulk-bar", state="detached", timeout=5_000)
        page.evaluate(
            """() => {
              const el = document.querySelector('[data-zone-row="example.com"] .zone-name-button');
              const range = document.createRange();
              range.selectNodeContents(el);
              const selection = window.getSelection();
              selection.removeAllRanges();
              selection.addRange(range);
            }"""
        )
        page.locator('[data-zone-row="example.com"] td').nth(4).evaluate(
            "el => el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))"
        )
        page.wait_for_timeout(80)
        if page.locator(".side-summary-drawer").count() != 0:
            raise AssertionError("已有文本选区时点击行不应触发摘要抽屉")
        page.evaluate("window.getSelection().removeAllRanges()")

        # 摘要详情动作沿用 zoneDetailPath 与列表视图状态。
        page.get_by_label("过滤域名", exact=True).fill("shop")
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 1",
            timeout=5_000,
        )
        page.locator('[data-zone-row="shop.example.net"] .zone-name-button').click()
        drawer.wait_for(state="visible", timeout=5_000)
        drawer.locator('[data-summary-action="detail"]').click()
        page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
        if page.evaluate("window.location.pathname") != "/zones/t1/shop.example.net":
            raise AssertionError("摘要详情动作未导航到统一详情路由")
        page.locator("[data-zone-detail-back]").click()
        page.wait_for_selector("[data-zone-detail-page]", state="detached", timeout=10_000)
        page.wait_for_selector("[data-zones-page]", timeout=10_000)
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 1",
            timeout=5_000,
        )
        if page.get_by_label("过滤域名", exact=True).input_value() != "shop":
            raise AssertionError("从摘要进入详情返回后未恢复列表搜索")
        if page.locator(".side-summary-drawer").count() != 0:
            raise AssertionError("返回列表后摘要抽屉不应残留")
        page.get_by_label("过滤域名", exact=True).fill("")
        page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 3",
            timeout=5_000,
        )

        # 表格宽档：更多操作不重复筛选与行内项，仅包含动作（按清单勾选、仅看已选、重置排序）。
        timer.mark("表格宽档更多操作、内联筛选、深色/减少动效与卡片持久化。")
        page.locator(".zones-table thead th").filter(
            has=page.get_by_role("button", name="域名", exact=True)
        ).first.get_by_role("button", name="域名", exact=True).click()
        wait_for_layout(page)
        sheet = open_more(page)
        if sheet.locator('[data-toolbar-action="condition-filter"]').count() != 0:
            raise AssertionError("表格宽档更多弹窗重复条件筛选")
        if sheet.locator('[data-toolbar-action="display-options"]').count() != 0:
            raise AssertionError("表格宽档更多弹窗重复显示选项")
        if sheet.locator('select[aria-label="排序"]').count() != 0:
            raise AssertionError("表格视图更多弹窗不应显示卡片排序")
        if sheet.locator('select[aria-label="状态筛选"]').count() != 0:
            raise AssertionError("表格视图更多弹窗不应重复提供状态下拉")
        if sheet.locator(".toolbar-sheet-section").count() != 0:
            raise AssertionError("表格视图更多弹窗不应包含状态下拉分区")
        if (
            sheet.locator("[data-zone-list-select-trigger]").count() != 1
            or sheet.locator("[data-zones-selected-only]").count() != 1
        ):
            raise AssertionError("表格宽档更多弹窗缺少动作项")
        sheet.get_by_role("button", name="重置排序", exact=True).click()
        sheet.wait_for(state="detached", timeout=5_000)

        # 内联条件筛选与显示选项仍可用。
        page.locator(".zones-toolbar .filter-trigger").click()
        panel = page.locator(".popover-panel.filter-conditions-panel")
        panel.wait_for(state="visible", timeout=5_000)
        page.keyboard.press("Escape")
        panel.wait_for(state="detached", timeout=5_000)
        page.locator(".zones-toolbar [data-table-display-trigger]").click()
        panel = page.locator(".popover-panel.display-panel")
        panel.wait_for(state="visible", timeout=5_000)
        panel.get_by_role("tab", name="列宽", exact=True).click()
        zones_store_key = (
            "cf-zones-directory-cols"
            if page.locator(
                '.zones-table thead th[data-column-key="account"]'
            ).count()
            else "cf-zones-cols"
        )
        zones_default_rendered = page.locator(
            ".zones-table thead th[data-column-key]"
        ).evaluate_all(
            "(els) => Object.fromEntries(els.map((el) => [el.dataset.columnKey, Math.round(el.getBoundingClientRect().width)]))"
        )
        zones_fit_all = panel.locator("[data-display-fit-all]")
        zones_fit_nameservers = panel.locator(
            '[data-display-fit-column="nameservers"]'
        )
        if zones_fit_all.is_disabled() or zones_fit_nameservers.is_disabled():
            raise AssertionError("域名表表格视图下最适合列宽入口不应禁用")
        zones_fit_nameservers.click()
        wait_for_layout(page)
        zones_single_store = json.loads(
            page.evaluate("(key) => localStorage.getItem(key)", zones_store_key)
        )["widths"]
        zones_fitted_nameservers = zones_single_store["nameservers"]
        zones_nameservers_header = page.locator(
            '.zones-table thead th[data-column-key="nameservers"]'
        )
        if (
            zones_fitted_nameservers != round(
                zones_nameservers_header.bounding_box()["width"]
            )
            or not (160 <= zones_fitted_nameservers <= 480)
            or f"{zones_fitted_nameservers}px"
            not in panel.locator(
                '[data-display-width-key="nameservers"]'
            ).inner_text()
            or "已按当前页内容将“Nameservers”列宽设为"
            not in panel.locator('[role="status"]').inner_text()
        ):
            raise AssertionError(
                f"域名表单列最适合列宽结果异常: {zones_fitted_nameservers}"
            )
        panel.get_by_role("button", name="恢复默认列宽", exact=True).click()
        wait_for_layout(page)
        if (
            abs(
                zones_nameservers_header.bounding_box()["width"]
                - zones_default_rendered["nameservers"]
            )
            > 1
            or not panel.get_by_role(
                "button", name="恢复默认列宽", exact=True
            ).is_disabled()
        ):
            raise AssertionError("域名表恢复默认列宽后未回到默认宽度")
        zones_fit_all.click()
        wait_for_layout(page)
        zones_all_store = json.loads(
            page.evaluate("(key) => localStorage.getItem(key)", zones_store_key)
        )["widths"]
        zones_rendered_after = page.locator(
            ".zones-table thead th[data-column-key]"
        ).evaluate_all(
            "(els) => Object.fromEntries(els.map((el) => [el.dataset.columnKey, Math.round(el.getBoundingClientRect().width)]))"
        )
        if (
            zones_all_store["nameservers"] != zones_fitted_nameservers
            or all(
                zones_all_store.get(key) == width
                for key, width in zones_default_rendered.items()
            )
            or any(
                zones_all_store.get(key) != width
                for key, width in zones_rendered_after.items()
            )
            or f"已按当前页内容自适应 {len(zones_rendered_after)} 个可见列"
            not in panel.locator('[role="status"]').inner_text()
        ):
            raise AssertionError(
                f"域名表全部自适应结果异常: store={zones_all_store}, rendered={zones_rendered_after}"
            )
        panel.get_by_role("button", name="恢复默认列宽", exact=True).click()
        wait_for_layout(page)
        panel.get_by_role("button", name="完成", exact=True).click()
        panel.wait_for(state="detached", timeout=5_000)

        # 深色主题与减少动效下摘要/更多弹窗仍可关闭并回焦。
        page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
        page.locator('[data-zone-row="example.com"] .zone-name-button').click()
        drawer.wait_for(state="visible", timeout=5_000)
        dark_bg = drawer.evaluate("el => getComputedStyle(el).backgroundColor")
        if dark_bg == "rgb(255, 255, 255)":
            raise AssertionError("深色主题下摘要抽屉背景仍为浅色")
        page.keyboard.press("Escape")
        drawer.wait_for(state="detached", timeout=5_000)
        page.evaluate("document.documentElement.removeAttribute('data-theme')")
        page.emulate_media(reduced_motion="reduce")
        page.locator('[data-zone-row="example.com"] .zone-name-button').click()
        drawer.wait_for(state="visible", timeout=5_000)
        page.keyboard.press("Escape")
        drawer.wait_for(state="detached", timeout=5_000)
        sheet = open_more(page)
        page.keyboard.press("Escape")
        sheet.wait_for(state="detached", timeout=5_000)
        if not page.evaluate(
            "document.activeElement?.hasAttribute('data-toolbar-more-trigger')"
        ):
            raise AssertionError("减少动效下关闭更多弹窗未回焦触发按钮")
        page.emulate_media(reduced_motion="no-preference")

        # 卡片/详细模式持久化与卡片多列。
        page.set_viewport_size({"width": 1440, "height": 1000})
        page.locator(".toolbar-inline-view-switch").get_by_role(
            "button", name="卡片视图", exact=True
        ).click()
        page.wait_for_selector(".zones-card-grid", timeout=5_000)
        card_x_positions = page.locator(".zone-card").evaluate_all(
            "(els) => [...new Set(els.map((el) => Math.round(el.getBoundingClientRect().left)))]"
        )
        if len(card_x_positions) < 2:
            raise AssertionError(f"宽屏卡片视图应为多列: {card_x_positions}")
        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector("[data-zones-page]", timeout=10_000)
        page.wait_for_selector(".zone-card", timeout=10_000)
        if page.locator(".zones-table").count() != 0:
            raise AssertionError("刷新后应恢复卡片视图且不挂载表格")
        if (
            page.evaluate("localStorage.getItem('cf-zones-card-display-mode')") != "detailed"
            or page.locator(".zone-card").first.get_attribute("data-display-mode")
            != "detailed"
        ):
            raise AssertionError("刷新后未恢复卡片详细模式")
        page.close()

        # 手动模式缓存过期：KPI 显示待更新，通知提供手动同步动作且不常驻模式说明。
        timer.mark("过期缓存 KPI、通知手动同步与概览恢复。")
        directory_state["account_state"] = {
            "t1": {"stale": True, "needs_sync": True}
        }
        directory_state["sync"] = None
        directory_requests.clear()
        stale_page = new_page(1440)
        try:
            stale_page.goto(base + "/zones", wait_until="domcontentloaded")
            stale_page.wait_for_selector("[data-zones-page]", timeout=10_000)
            stale_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 3",
                timeout=10_000,
            )
            wait_for_layout(stale_page)
            stale_overview = stale_page.locator(".zones-overview")
            stale_text = stale_overview.inner_text()
            if (
                "待更新" not in stale_text
                or "1 个账号待更新" not in stale_text
                or "更新于" not in stale_text
                or "自动拉取已关闭" in stale_text
            ):
                raise AssertionError(f"过期缓存概览 KPI 异常: {stale_text}")
            cache_card = stale_page.locator('[data-zones-kpi-card="cache"]')
            if cache_card.get_attribute("data-zones-cache-state") != "stale":
                raise AssertionError("缓存过期时缓存卡片状态应为 stale")
            if stale_page.locator(".zones-notice-badge").count() != 1:
                raise AssertionError("缓存过期时通知铃铛应显示需关注角标")
            stale_page.locator("[data-zones-notice-trigger]").click()
            stale_popover = stale_page.locator(".zones-notice-popover")
            stale_popover.wait_for(state="visible", timeout=5_000)
            stale_notice = stale_popover.locator(
                '[data-zone-notice="accounts-stale"]'
            )
            if (
                stale_notice.count() != 1
                or "自动拉取已关闭" not in stale_notice.inner_text()
            ):
                raise AssertionError(
                    f"过期通知缺少手动模式原因: {stale_popover.inner_text()[:300]}"
                )
            sync_before = [
                payload
                for method, path, payload in directory_requests
                if method == "POST" and path.endswith("/zones/directory/sync")
            ]
            if sync_before:
                raise AssertionError(f"打开通知不应自动同步: {sync_before}")
            stale_notice.get_by_role(
                "button", name="同步全部", exact=True
            ).click()
            stale_popover.wait_for(state="detached", timeout=5_000)
            if not stale_page.evaluate(
                "document.activeElement?.hasAttribute('data-zones-notice-trigger')"
            ):
                raise AssertionError("执行通知同步动作后未回焦铃铛")
            stale_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 3 && document.querySelector('[data-zones-kpi-card=\"cache\"]')?.getAttribute('data-zones-cache-state') === 'fresh'",
                timeout=10_000,
            )
            if "全部账号缓存最新" not in cache_card.inner_text():
                raise AssertionError("同步完成后缓存卡片文案未恢复")
            sync_after = [
                payload
                for method, path, payload in directory_requests
                if method == "POST" and path.endswith("/zones/directory/sync")
            ]
            if sync_after != [{"accounts": [], "stale_only": False}]:
                raise AssertionError(f"通知同步动作请求异常: {sync_after}")
            if stale_page.locator(".zones-notice-badge").count() != 0:
                raise AssertionError("同步完成后通知角标应清除")
        finally:
            directory_state["account_state"] = {}
            directory_state["sync"] = None
            stale_page.close()

        # 缓存卡刷新图标：同步中禁用/减少动效、提交忙态、范围载荷、筛选保留与失败提示。
        timer.mark("缓存卡同步按钮：忙态、范围载荷与失败提示。")
        saved_directory_state = {
            "revision": directory_state["revision"],
            "sync": directory_state["sync"],
            "counter": directory_state["counter"],
            "zone_map": directory_state["zone_map"],
            "mode": directory_state["mode"],
            "account_state": directory_state["account_state"],
        }
        sync_path = "/api/v1/zones/directory/sync"
        running_sync = {
            "sync_id": "zs-card-running",
            "status": "running",
            "stale_only": False,
            "params": {
                "account_workers": 4,
                "interval": 0.5,
                "max_retries": 5,
            },
            "accounts_total": 1,
            "accounts_finished": 0,
            "accounts_done": 0,
            "accounts_failed": 0,
            "accounts_cancelled": 0,
            "zones_total": 0,
            "retryable_failed": 0,
            "in_flight": ["t1"],
            "can_cancel": True,
            "can_retry": False,
            "accounts": [
                {
                    "account": "t1",
                    "status": "syncing",
                    "zones_total": 0,
                    "error": "",
                    "error_kind": "",
                    "retryable": False,
                    "attempts": 0,
                    "retry_delay": 0.0,
                    "retry_until": "",
                    "retry_kind": "",
                    "started_at": "2026-11-15T17:00:01+08:00",
                    "finished_at": "",
                    "elapsed_ms": 100,
                }
            ],
            "events": [
                {
                    "ts": "2026-11-15T17:00:00+08:00",
                    "level": "info",
                    "account": "",
                    "message": "同步任务已创建，目标 1 个账号",
                }
            ],
            "error": "",
            "started_at": "2026-11-15T17:00:01+08:00",
            "finished_at": "",
            "elapsed_ms": 100,
            "revision": directory_state["revision"],
        }
        busy_page = new_page(1440)
        try:
            directory_state["account_state"] = {
                "t1": {"stale": True, "needs_sync": True}
            }
            directory_state["sync"] = running_sync
            directory_requests.clear()
            busy_page.goto(base + "/zones", wait_until="domcontentloaded")
            busy_page.wait_for_selector("[data-zones-page]", timeout=10_000)
            busy_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 3",
                timeout=10_000,
            )
            busy_page.wait_for_function(
                "document.querySelector('[data-zones-kpi-card=\"cache\"]')?.getAttribute('data-zones-cache-state') === 'syncing'",
                timeout=10_000,
            )
            busy_button = busy_page.locator(
                '[data-zones-kpi-card="cache"] [data-zones-cache-sync]'
            )
            if (
                busy_button.count() != 1
                or not busy_button.is_disabled()
                or busy_button.get_attribute("aria-busy") != "true"
                or busy_button.get_attribute("aria-label") != "同步全部"
                or busy_button.get_attribute("title") != "正在同步…"
                or busy_button.locator("svg.spin").count() != 1
            ):
                raise AssertionError("同步中缓存卡按钮应禁用、旋转并标记 aria-busy")
            normal_anim = busy_page.evaluate(
                "getComputedStyle(document.querySelector('[data-zones-cache-sync] svg')).animationName"
            )
            if "spin" not in normal_anim:
                raise AssertionError(f"常规动效下缓存卡同步图标应旋转: {normal_anim}")
            busy_page.emulate_media(reduced_motion="reduce")
            reduced_anim = busy_page.evaluate(
                "getComputedStyle(document.querySelector('[data-zones-cache-sync] svg')).animationName"
            )
            if reduced_anim != "none":
                raise AssertionError(f"减少动效下缓存卡同步图标不应旋转: {reduced_anim}")
            busy_page.emulate_media(reduced_motion="no-preference")
            auto_posts = [
                payload
                for method, path, payload in directory_requests
                if method == "POST" and path.endswith("/zones/directory/sync")
            ]
            if auto_posts:
                raise AssertionError(f"手动模式同步中不应自动发起同步: {auto_posts}")
        finally:
            busy_page.close()
            directory_state["sync"] = None
            directory_state["account_state"] = saved_directory_state["account_state"]

        card_page = new_page(1440)
        fail_attempts: list[str] = []
        try:
            directory_state["account_state"] = {
                "t1": {"stale": True, "needs_sync": True}
            }
            directory_state["sync"] = None
            directory_requests.clear()
            card_page.goto(base + "/zones", wait_until="domcontentloaded")
            card_page.wait_for_selector("[data-zones-page]", timeout=10_000)
            card_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 3",
                timeout=10_000,
            )
            card_page.wait_for_function(
                "document.querySelector('[data-zones-kpi-card=\"cache\"]')?.getAttribute('data-zones-cache-state') === 'stale'",
                timeout=10_000,
            )
            sync_button = card_page.locator(
                '[data-zones-kpi-card="cache"] [data-zones-cache-sync]'
            )
            if (
                sync_button.count() != 1
                or sync_button.get_attribute("aria-label") != "同步全部"
                or sync_button.get_attribute("title") != "同步全部"
                or sync_button.is_disabled()
            ):
                raise AssertionError("缓存卡刷新图标未绑定可用同步按钮")

            # 提交中：请求挂起时禁用并旋转，保留旧数据。
            hold_paths.add(sync_path)
            sync_button.click()
            card_page.wait_for_function(
                "(() => { const btn = document.querySelector('[data-zones-cache-sync]'); return Boolean(btn && btn.disabled && btn.getAttribute('aria-busy') === 'true' && btn.getAttribute('title') === '正在同步…' && btn.querySelector('svg.spin')); })()",
                timeout=5_000,
            )
            if card_page.locator("[data-zone-row]").count() != 3:
                raise AssertionError("缓存卡提交同步中不应清空旧数据")
            release_held(sync_path, ctx.directory_sync_snapshot())
            card_page.wait_for_function(
                "(() => { const btn = document.querySelector('[data-zones-cache-sync]'); return Boolean(btn && !btn.disabled && btn.getAttribute('aria-busy') !== 'true' && !btn.querySelector('svg.spin')); })()",
                timeout=10_000,
            )

            # 全部账号范围：点击保留当前筛选并发起 manual 同步。
            filter_input = card_page.get_by_label("过滤域名", exact=True)
            filter_input.fill("shop")
            card_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 1",
                timeout=5_000,
            )
            directory_requests.clear()
            sync_button.click()
            card_page.wait_for_function(
                "(() => { const btn = document.querySelector('[data-zones-cache-sync]'); const card = document.querySelector('[data-zones-kpi-card=\"cache\"]'); return Boolean(btn && !btn.disabled && btn.getAttribute('aria-busy') !== 'true' && card?.getAttribute('data-zones-cache-state') === 'fresh'); })()",
                timeout=10_000,
            )
            all_posts = [
                payload
                for method, path, payload in directory_requests
                if method == "POST" and path.endswith("/zones/directory/sync")
            ]
            if all_posts != [{"accounts": [], "stale_only": False}]:
                raise AssertionError(f"全部账号缓存卡同步载荷异常: {all_posts}")
            if (
                filter_input.input_value() != "shop"
                or card_page.locator("[data-zone-row]").count() != 1
                or card_page.locator('[data-zones-kpi-card="all"]').get_attribute(
                    "aria-pressed"
                )
                != "true"
            ):
                raise AssertionError("缓存卡同步不应重置当前搜索或状态筛选")
            filter_input.fill("")
            card_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 3",
                timeout=5_000,
            )

            # 单账号范围：文案与载荷切换到当前账号，支持键盘触发。
            directory_requests.clear()
            select_account_scope(card_page, "t1")
            card_page.wait_for_function(
                "document.querySelector('[data-zones-cache-sync]')?.getAttribute('aria-label') === '同步当前账号'",
                timeout=5_000,
            )
            if (
                sync_button.get_attribute("title") != "同步当前账号"
                or [
                    payload
                    for method, path, payload in directory_requests
                    if method == "POST"
                    and path.endswith("/zones/directory/sync")
                ]
            ):
                raise AssertionError("切换单账号范围后缓存卡同步文案异常或自动触发同步")
            sync_button.focus()
            card_page.keyboard.press("Enter")
            card_page.wait_for_function(
                "(() => { const btn = document.querySelector('[data-zones-cache-sync]'); return Boolean(btn && !btn.disabled && btn.getAttribute('aria-busy') !== 'true'); })()",
                timeout=10_000,
            )
            scoped_posts = [
                payload
                for method, path, payload in directory_requests
                if method == "POST" and path.endswith("/zones/directory/sync")
            ]
            if scoped_posts != [{"accounts": ["t1"], "stale_only": False}]:
                raise AssertionError(f"单账号缓存卡同步载荷异常: {scoped_posts}")

            # 提交失败：沿用“同步失败：…”提示，保留旧数据并恢复按钮可用。
            def fail_sync(route):
                if route.request.method == "POST" and route.request.url.endswith(
                    "/api/v1/zones/directory/sync"
                ):
                    fail_attempts.append(route.request.url)
                    route.fulfill(
                        status=502,
                        content_type="application/json",
                        body='{"detail":"模拟同步失败"}',
                    )
                    return
                route.fallback()

            card_page.route("**/api/v1/**", fail_sync)
            try:
                sync_button.click()
                card_page.wait_for_function(
                    "document.querySelector('.toast')?.textContent.includes('同步失败：模拟同步失败')",
                    timeout=10_000,
                )
            finally:
                card_page.unroute("**/api/v1/**", fail_sync)
            if len(fail_attempts) != 1:
                raise AssertionError(f"缓存卡失败场景应只提交一次同步: {fail_attempts}")
            card_page.wait_for_function(
                "!document.querySelector('[data-zones-cache-sync]')?.disabled",
                timeout=5_000,
            )
            if (
                card_page.locator("[data-zone-row]").count() != 3
                or card_page.locator('[data-zones-kpi-card="cache"]').get_attribute(
                    "data-zones-cache-state"
                )
                != "fresh"
            ):
                raise AssertionError("缓存卡同步失败后应保留旧数据并恢复按钮")
        finally:
            if sync_path in hold_paths:
                release_held(sync_path, ctx.directory_sync_snapshot())
            card_page.close()
            directory_state.update(saved_directory_state)
            directory_requests.clear()

        # ---------------- 2. 390 窄屏：搜索弹窗、卡片单列、模态抽屉与显式视图 ----------------
        timer.mark("390 窄屏卡片、搜索弹窗、模态摘要与显式视图。")
        mobile = new_page(390, 900)
        mobile.goto(base + "/zones", wait_until="domcontentloaded")
        mobile.wait_for_selector("[data-zones-page]", timeout=10_000)
        mobile.wait_for_selector(".zone-card", timeout=10_000)
        if mobile.locator(".zone-card").count() != 3:
            raise AssertionError("390 默认卡片视图应展示全部 3 个域名")
        if mobile.locator(".zones-table").count() != 0:
            raise AssertionError("390 默认卡片视图不应挂载表格")
        card_lefts = mobile.locator("[data-zones-kpi-card]").evaluate_all(
            "(els) => [...new Set(els.map((el) => Math.round(el.getBoundingClientRect().left)))]"
        )
        if mobile.locator("[data-zones-kpi-card]").count() != 4 or len(card_lefts) != 2:
            raise AssertionError(
                f"390 KPI 卡片应为 4 张两列布局: {card_lefts}"
            )
        if mobile.evaluate(
            "document.documentElement.scrollWidth - window.innerWidth"
        ) > 1:
            raise AssertionError("390 KPI 卡片导致页面横向溢出")
        if assert_toolbar_single_row(mobile, 390) != "compact":
            raise AssertionError("390 工具栏应为紧凑档")
        if mobile.locator(".toolbar-inline-view-switch").count() != 0:
            raise AssertionError("390 工具栏不应内联视图切换")
        if mobile.locator(".zones-search input").count() != 0:
            raise AssertionError("390 工具栏不应内联搜索框")
        search_trigger = mobile.locator("[data-zones-search-trigger]")
        if not search_trigger.is_visible():
            raise AssertionError("390 缺少搜索图标按钮")
        card_x = mobile.locator(".zone-card").evaluate_all(
            "(els) => [...new Set(els.map((el) => Math.round(el.getBoundingClientRect().left)))]"
        )
        if len(card_x) != 1:
            raise AssertionError(f"390 卡片应为单列: {card_x}")

        # 390 通知浮层不越出视口且正文可滚动。
        mobile.locator("[data-zones-notice-trigger]").click()
        mobile_popover = mobile.locator(".zones-notice-popover")
        mobile_popover.wait_for(state="visible", timeout=5_000)
        popover_metrics = mobile_popover.evaluate(
            """(el) => {
              const box = el.getBoundingClientRect();
              const list = el.querySelector('.zones-notice-list');
              return {
                left: box.left,
                right: box.right,
                top: box.top,
                bottom: box.bottom,
                vw: window.innerWidth,
                vh: window.innerHeight,
                pageOverflow: document.documentElement.scrollWidth - window.innerWidth,
                listOverflowY: list ? getComputedStyle(list).overflowY : '',
              };
            }"""
        )
        if (
            popover_metrics["left"] < -1
            or popover_metrics["right"] > popover_metrics["vw"] + 1
            or popover_metrics["top"] < -1
            or popover_metrics["bottom"] > popover_metrics["vh"] + 1
            or popover_metrics["pageOverflow"] > 1
            or popover_metrics["listOverflowY"] not in {"auto", "scroll"}
        ):
            raise AssertionError(f"390 通知浮层布局异常: {popover_metrics}")
        mobile.keyboard.press("Escape")
        mobile_popover.wait_for(state="detached", timeout=5_000)

        search_trigger.click()
        search_sheet = mobile.locator("dialog.table-sheet.zones-search-sheet")
        search_sheet.wait_for(timeout=5_000)
        if "搜索域名" not in search_sheet.inner_text():
            raise AssertionError("搜索弹窗缺少标题")
        mobile.wait_for_function(
            "document.activeElement?.getAttribute('aria-label') === '过滤域名'",
            timeout=2_000,
        )
        search_sheet.get_by_label("过滤域名", exact=True).fill("shop")
        mobile.wait_for_function(
            "document.querySelectorAll('[data-zone-card]').length === 1",
            timeout=5_000,
        )
        search_sheet.locator(".table-sheet-footer").get_by_role(
            "button", name="清除搜索", exact=True
        ).click()
        mobile.wait_for_function(
            "document.querySelectorAll('[data-zone-card]').length === 3",
            timeout=5_000,
        )
        if mobile.locator(".zones-panel [data-active-filter-bar]").count() != 0:
            raise AssertionError("390 清除搜索生效筛选条未隐藏")
        if mobile.evaluate("document.activeElement?.getAttribute('aria-label')") != "过滤域名":
            raise AssertionError("清除搜索后未回焦搜索输入框")
        search_sheet.get_by_label("过滤域名", exact=True).fill("pending")
        mobile.wait_for_function(
            "document.querySelectorAll('[data-zone-card]').length === 1",
            timeout=5_000,
        )
        search_sheet.get_by_label("过滤域名", exact=True).press("Enter")
        search_sheet.wait_for(state="detached", timeout=5_000)
        mobile_bar = mobile.locator(".zones-panel [data-active-filter-bar]")
        if (
            mobile_bar.count() != 1
            or "搜索：pending" not in mobile_bar.inner_text()
            or "筛选后 1 / 全部 3 个域名" not in mobile_bar.inner_text()
        ):
            raise AssertionError("390 搜索筛选生效后缺少表内生效筛选条")
        mobile_bar_metrics = mobile_bar.evaluate(
            """(el) => {
              const box = el.getBoundingClientRect();
              return {
                left: box.left,
                right: box.right,
                width: window.innerWidth,
                pageOverflow: document.documentElement.scrollWidth - window.innerWidth,
              };
            }"""
        )
        if (
            mobile_bar_metrics["left"] < -1
            or mobile_bar_metrics["right"] > mobile_bar_metrics["width"] + 1
            or mobile_bar_metrics["pageOverflow"] > 1
        ):
            raise AssertionError(f"390 生效筛选条布局异常: {mobile_bar_metrics}")
        if mobile.evaluate("document.activeElement?.hasAttribute('data-zones-search-trigger')") is False:
            raise AssertionError("搜索弹窗 Enter 关闭后未回焦搜索按钮")
        if search_trigger.get_attribute("aria-label") != "搜索域名，已有搜索条件":
            raise AssertionError("搜索激活后搜索按钮可访问名异常")
        if search_trigger.get_attribute("data-active") != "true":
            raise AssertionError("搜索激活后搜索按钮缺少激活态")
        search_trigger.click()
        search_sheet = mobile.locator("dialog.table-sheet.zones-search-sheet")
        search_sheet.wait_for(timeout=5_000)
        mobile.keyboard.press("Escape")
        search_sheet.wait_for(state="detached", timeout=5_000)
        if not mobile.evaluate(
            "document.activeElement?.hasAttribute('data-zones-search-trigger')"
        ):
            raise AssertionError("搜索弹窗 Esc 关闭后未回焦搜索按钮")
        search_trigger.click()
        search_sheet = mobile.locator("dialog.table-sheet.zones-search-sheet")
        search_sheet.wait_for(timeout=5_000)
        search_sheet.get_by_role("button", name="完成", exact=True).click()
        search_sheet.wait_for(state="detached", timeout=5_000)
        search_trigger.click()
        search_sheet = mobile.locator("dialog.table-sheet.zones-search-sheet")
        search_sheet.wait_for(timeout=5_000)
        mobile.mouse.click(10, 10)
        search_sheet.wait_for(state="detached", timeout=5_000)
        if not mobile.evaluate(
            "document.activeElement?.hasAttribute('data-zones-search-trigger')"
        ):
            raise AssertionError("搜索弹窗遮罩关闭后未回焦搜索按钮")
        search_trigger.click()
        search_sheet = mobile.locator("dialog.table-sheet.zones-search-sheet")
        search_sheet.wait_for(timeout=5_000)
        search_sheet.locator(".table-sheet-footer").get_by_role(
            "button", name="清除搜索", exact=True
        ).click()
        search_sheet.get_by_role("button", name="完成", exact=True).click()
        search_sheet.wait_for(state="detached", timeout=5_000)
        mobile.wait_for_function(
            "document.querySelectorAll('[data-zone-card]').length === 3",
            timeout=5_000,
        )

        # 390 紧凑档更多弹窗：分区与动作完整、可滚动、视口内。
        sheet = open_more(mobile)
        if sheet.get_attribute("aria-modal") != "true":
            raise AssertionError("更多操作弹窗应为模态 dialog")
        if sheet.locator('[data-toolbar-action="condition-filter"]').count() != 1:
            raise AssertionError("390 更多弹窗缺少条件筛选")
        if sheet.locator('[data-toolbar-action="display-options"]').count() != 1:
            raise AssertionError("390 更多弹窗缺少显示选项")
        if sheet.locator("[data-selection-scope-more-trigger]").count() != 1:
            raise AssertionError("390 更多弹窗缺少选择范围")
        if sheet.locator("[data-zone-list-select-trigger]").count() != 1:
            raise AssertionError("390 更多弹窗缺少按清单勾选")
        if sheet.locator("[data-zones-selected-only]").count() != 1:
            raise AssertionError("390 更多弹窗缺少仅看已选")
        if sheet.locator('[data-toolbar-action="select-page"]').count() != 1:
            raise AssertionError("390 更多弹窗缺少选择本页全部")
        if sheet.locator('select[aria-label="状态筛选"]').count() != 0:
            raise AssertionError("390 更多弹窗不应重复提供状态下拉")
        if "状态" in [
            label.strip()
            for label in sheet.locator(".toolbar-sheet-section-label").all_inner_texts()
        ]:
            raise AssertionError("390 更多弹窗不应包含状态分区")
        if sheet.locator('select[aria-label="排序"]').count() != 1:
            raise AssertionError("390 更多弹窗缺少排序分区")
        if sheet.locator('[aria-label="卡片显示模式"]').count() != 1:
            raise AssertionError("390 更多弹窗缺少卡片显示分区")
        if sheet.locator('[aria-label="列表视图"]').count() != 1:
            raise AssertionError("390 更多弹窗缺少列表视图分区")
        sheet_metrics = mobile.evaluate(
            """() => {
              const sheet = document.querySelector('dialog.table-sheet.toolbar-sheet');
              const body = sheet?.querySelector('.table-sheet-body');
              const box = sheet?.getBoundingClientRect();
              return {
                within: Boolean(box && box.left >= -1 && box.right <= window.innerWidth + 1),
                overflow: document.documentElement.scrollWidth - window.innerWidth,
                bodyOverflowY: body ? getComputedStyle(body).overflowY : '',
              };
            }"""
        )
        if (
            not sheet_metrics["within"]
            or sheet_metrics["overflow"] > 1
            or sheet_metrics["bodyOverflowY"] not in {"auto", "scroll"}
        ):
            raise AssertionError(f"390 更多操作弹窗布局异常: {sheet_metrics}")
        mobile.screenshot(path=os.path.join(shots, "zones_more_sheet_390.png"))
        close_sheet(mobile, sheet)
        if not mobile.evaluate(
            "document.activeElement?.hasAttribute('data-toolbar-more-trigger')"
        ):
            raise AssertionError("关闭更多弹窗后未回焦更多按钮")

        # 390 选择范围：从更多弹窗退出后锚定更多按钮，短视口内列表滚动且键盘可达末项。
        sheet = open_more(mobile)
        sheet.locator("[data-selection-scope-more-trigger]").click()
        sheet.wait_for(state="detached", timeout=5_000)
        mobile_scope = mobile.locator(".selection-scope-popover")
        mobile_scope.wait_for(state="visible", timeout=5_000)
        wait_for_animations(mobile, ".selection-scope-popover")
        mobile_scope_text = mobile_scope.inner_text()
        if (
            mobile_scope.locator("[data-selection-scope-action]").count() != 4
            or "全选当前筛选结果（3）" not in mobile_scope_text
            or "全部反选（3）" not in mobile_scope_text
            or "扣除已选 0 条，选中其余 3 条" not in mobile_scope_text
        ):
            raise AssertionError(f"390 选择范围菜单内容异常: {mobile_scope_text}")
        mobile.wait_for_function(
            "document.activeElement?.getAttribute('data-selection-scope-action') === 'toggle-filtered'",
            timeout=2_000,
        )
        mobile.screenshot(path=os.path.join(shots, "zones_selection_scope_390.png"))
        mobile.set_viewport_size({"width": 390, "height": 360})
        mobile.evaluate(
            "document.querySelector('.zones-toolbar')?.scrollIntoView({ block: 'center' })"
        )
        mobile.wait_for_function(
            """() => {
              const panel = document.querySelector('.selection-scope-popover');
              if (!panel) return false;
              const box = panel.getBoundingClientRect();
              return box.top >= 0 && box.bottom <= window.innerHeight + 1 && box.height <= window.innerHeight;
            }""",
            timeout=3_000,
        )
        mobile.keyboard.press("End")
        mobile.wait_for_function(
            "document.activeElement?.getAttribute('data-selection-scope-action') === 'invert-all-filtered'",
            timeout=2_000,
        )
        mobile_scope_scroll = mobile.evaluate(
            """() => {
              const panel = document.querySelector('.selection-scope-popover');
              const list = panel?.querySelector('.selection-scope-list');
              const active = document.activeElement;
              const activeBox = active?.getBoundingClientRect();
              const listBox = list?.getBoundingClientRect();
              return {
                pageOverflow: document.documentElement.scrollWidth - window.innerWidth,
                activeVisible: Boolean(activeBox && listBox && activeBox.top >= listBox.top - 1 && activeBox.bottom <= listBox.bottom + 1),
                scrollable: Boolean(list && list.scrollHeight > list.clientHeight),
                scrolled: Boolean(list && list.scrollTop > 0),
                overflowY: list ? getComputedStyle(list).overflowY : '',
              };
            }"""
        )
        if (
            mobile_scope_scroll["pageOverflow"] > 1
            or not mobile_scope_scroll["activeVisible"]
            or not mobile_scope_scroll["scrollable"]
            or not mobile_scope_scroll["scrolled"]
            or mobile_scope_scroll["overflowY"] not in {"auto", "scroll"}
        ):
            raise AssertionError(f"390 短视口选择范围菜单滚动异常: {mobile_scope_scroll}")
        mobile.keyboard.press("Escape")
        mobile_scope.wait_for(state="detached", timeout=5_000)
        mobile.set_viewport_size({"width": 390, "height": 900})
        if not mobile.evaluate(
            "document.activeElement?.hasAttribute('data-toolbar-more-trigger')"
        ):
            raise AssertionError("390 选择范围菜单 Esc 关闭后未回焦更多按钮")

        # 卡片密度在刷新后保持；切回简洁便于测试展开按钮。
        sheet = open_more(mobile)
        sheet.locator('[aria-label="卡片显示模式"]').get_by_role(
            "button", name="详细", exact=True
        ).click()
        sheet.wait_for(state="detached", timeout=5_000)
        mobile.reload(wait_until="domcontentloaded")
        mobile.wait_for_selector("[data-zones-page]", timeout=10_000)
        mobile.wait_for_selector(".zone-card", timeout=10_000)
        if mobile.locator(".zone-card").first.get_attribute("data-display-mode") != "detailed":
            raise AssertionError("390 刷新后未保持卡片详细模式")
        sheet = open_more(mobile)
        sheet.locator('[aria-label="卡片显示模式"]').get_by_role(
            "button", name="简洁", exact=True
        ).click()
        sheet.wait_for(state="detached", timeout=5_000)

        # 390 摘要抽屉为模态底部弹窗：遮罩、焦点圈定、正文可滚、关闭回焦。
        example_card = mobile.locator('[data-zone-card="example.com"]')
        example_card.locator(".zones-card-fields dd").first.click()
        modal = mobile.locator("dialog.table-sheet.side-summary-sheet")
        modal.wait_for(state="visible", timeout=5_000)
        if modal.get_attribute("aria-modal") != "true":
            raise AssertionError("窄屏摘要抽屉应为模态底部弹窗")
        if not modal.evaluate("el => el.matches(':modal')"):
            raise AssertionError("窄屏摘要抽屉未通过 showModal 打开")
        if "example.com" not in modal.inner_text():
            raise AssertionError("窄屏摘要弹窗缺少域名标题")
        modal.locator(
            '[data-summary-section="email"] [data-summary-section-field="emailStatus"]'
        ).wait_for(timeout=5_000)
        modal.locator(
            '[data-summary-section="dns"] [data-summary-section-field="dnsTotal"]'
        ).wait_for(timeout=5_000)
        if modal.locator("[data-summary-section]").count() != 2:
            raise AssertionError("窄屏摘要弹窗缺少邮箱或 DNS 摘要分区")
        wait_for_animations(mobile, "dialog.side-summary-sheet")
        modal_metrics = mobile.evaluate(
            """() => {
              const modal = document.querySelector('dialog.table-sheet.side-summary-sheet');
              const body = modal?.querySelector('.table-sheet-body');
              const box = modal?.getBoundingClientRect();
              const active = document.activeElement;
              return {
                within: Boolean(box && box.left >= -1 && box.right <= window.innerWidth + 1),
                bottom: box ? Math.round(window.innerHeight - box.bottom) : null,
                overflow: document.documentElement.scrollWidth - window.innerWidth,
                bodyOverflowY: body ? getComputedStyle(body).overflowY : '',
                activeInside: Boolean(active && modal.contains(active)),
                footerActions: modal.querySelectorAll('.side-summary-action').length,
              };
            }"""
        )
        if (
            not modal_metrics["within"]
            or modal_metrics["bottom"] != 0
            or modal_metrics["overflow"] > 1
            or modal_metrics["bodyOverflowY"] not in {"auto", "scroll"}
            or not modal_metrics["activeInside"]
            or modal_metrics["footerActions"] < 4
        ):
            raise AssertionError(f"窄屏摘要弹窗形态异常: {modal_metrics}")
        if "同步时间" not in modal.inner_text() or modal.locator(
            '[data-summary-value="syncedAt"] time'
        ).count() != 1:
            raise AssertionError("窄屏摘要弹窗缺少条目同步时间")
        for _ in range(6):
            mobile.keyboard.press("Tab")
            if not mobile.evaluate(
                "() => { const modal = document.querySelector('dialog.side-summary-sheet'); return Boolean(modal && document.activeElement && modal.contains(document.activeElement)); }"
            ):
                raise AssertionError("窄屏摘要弹窗焦点未圈定在弹窗内")
        mobile.screenshot(path=os.path.join(shots, "zones_summary_sheet_390.png"))
        modal.locator(".table-sheet-close").click()
        modal.wait_for(state="detached", timeout=5_000)
        wait_for_layout(mobile)
        if not mobile.evaluate(
            "document.activeElement?.classList.contains('zone-name-button') && document.activeElement?.closest('[data-zone-card]')?.getAttribute('data-zone-card') === 'example.com'"
        ):
            raise AssertionError("窄屏摘要关闭后未回焦卡片名称按钮")

        # 简洁卡片展开按钮打开同一抽屉，Esc 回焦展开按钮；遮罩点击关闭回焦名称按钮。
        expand_button = example_card.locator(".zone-card-expand")
        expand_button.click()
        modal = mobile.locator("dialog.table-sheet.side-summary-sheet")
        modal.wait_for(state="visible", timeout=5_000)
        mobile.keyboard.press("Escape")
        modal.wait_for(state="detached", timeout=5_000)
        if not mobile.evaluate(
            "document.activeElement?.classList.contains('zone-card-expand') && document.activeElement?.closest('[data-zone-card]')?.getAttribute('data-zone-card') === 'example.com'"
        ):
            raise AssertionError("窄屏摘要 Esc 关闭后未回焦展开按钮")
        expand_button.click()
        modal = mobile.locator("dialog.table-sheet.side-summary-sheet")
        modal.wait_for(state="visible", timeout=5_000)
        mobile.mouse.click(10, 10)
        modal.wait_for(state="detached", timeout=5_000)
        if not mobile.evaluate(
            "document.activeElement?.closest('[data-zone-card]')?.getAttribute('data-zone-card') === 'example.com'"
        ):
            raise AssertionError("窄屏摘要遮罩关闭后未回焦卡片触发元素")

        # 宽窄切换只切换展现形态，保留同一摘要内容。
        example_card.locator(".zone-name-button").click()
        modal = mobile.locator("dialog.table-sheet.side-summary-sheet")
        modal.wait_for(state="visible", timeout=5_000)
        mobile.set_viewport_size({"width": 1440, "height": 900})
        drawer = mobile.locator(".side-summary-drawer")
        drawer.wait_for(state="visible", timeout=5_000)
        modal.wait_for(state="detached", timeout=5_000)
        if "example.com" not in drawer.locator("h2").inner_text():
            raise AssertionError("宽窄切换后摘要内容丢失")
        if mobile.evaluate(
            "document.documentElement.scrollWidth - window.innerWidth"
        ) > 1:
            raise AssertionError("宽窄切换后页面出现横向溢出")
        mobile.set_viewport_size({"width": 390, "height": 900})
        modal = mobile.locator("dialog.table-sheet.side-summary-sheet")
        modal.wait_for(state="visible", timeout=5_000)
        drawer.wait_for(state="detached", timeout=5_000)
        if "example.com" not in modal.inner_text():
            raise AssertionError("切回窄屏后摘要内容丢失")
        mobile.keyboard.press("Escape")
        modal.wait_for(state="detached", timeout=5_000)

        # 显式表格偏好跨断点保持；窄屏表格只在自身容器内横滚。
        sheet = open_more(mobile)
        sheet.locator('[aria-label="列表视图"]').get_by_role(
            "button", name="表格视图", exact=True
        ).click()
        sheet.wait_for(state="detached", timeout=5_000)
        mobile.wait_for_selector(".zones-table", timeout=5_000)
        if mobile.locator(".zone-card").count() != 0:
            raise AssertionError("窄屏显式表格视图不应挂载卡片")
        if mobile.evaluate("localStorage.getItem('cf-zones-view-mode')") != "table":
            raise AssertionError("窄屏更多弹窗切换表格未持久化")
        table_wrap_metrics = mobile.locator(".zones-table-wrap").evaluate(
            """(el) => ({
              display: getComputedStyle(el).display,
              overflowX: getComputedStyle(el).overflowX,
              scrollWidth: el.scrollWidth,
              clientWidth: el.clientWidth,
              pageOverflow: document.documentElement.scrollWidth - window.innerWidth,
            })"""
        )
        if (
            table_wrap_metrics["display"] == "none"
            or table_wrap_metrics["overflowX"] not in {"auto", "scroll"}
            or table_wrap_metrics["scrollWidth"] <= table_wrap_metrics["clientWidth"]
            or table_wrap_metrics["pageOverflow"] > 1
        ):
            raise AssertionError(f"窄屏显式表格视图横滚异常: {table_wrap_metrics}")
        mobile.screenshot(path=os.path.join(shots, "zones_table_explicit_390.png"))
        mobile.set_viewport_size({"width": 1440, "height": 900})
        mobile.wait_for_selector(".zones-table", timeout=5_000)
        if mobile.locator(".zone-card").count() != 0:
            raise AssertionError("显式表格偏好未跨到宽屏保持")
        mobile.set_viewport_size({"width": 390, "height": 900})
        mobile.wait_for_selector(".zones-table", timeout=5_000)
        mobile.evaluate("localStorage.removeItem('cf-zones-view-mode')")
        mobile.reload(wait_until="domcontentloaded")
        mobile.wait_for_selector("[data-zones-page]", timeout=10_000)
        mobile.wait_for_selector(".zone-card", timeout=10_000)
        if mobile.locator(".zones-table").count() != 0:
            raise AssertionError("清除视图偏好后窄屏未回退默认卡片视图")
        mobile.close()

        # ---------------- 3. 断点宽度：单行工具栏分档、无横滚、搜索切换 ----------------
        timer.mark("断点工具栏分档（1594–320）与默认视图。")
        expected_tiers = {
            1594: "wide",
            1440: "wide",
            1280: "wide",
            1024: "wide",
            801: "medium",
            800: "compact",
            390: "compact",
            320: "compact",
        }
        for width, expected_tier in expected_tiers.items():
            probe = new_page(width, 900)
            probe.goto(base + "/zones", wait_until="domcontentloaded")
            probe.wait_for_selector("[data-zones-page]", timeout=10_000)
            probe.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 3 || document.querySelectorAll('[data-zone-card]').length === 3",
                timeout=10_000,
            )
            wait_for_layout(probe)
            actual_tier = assert_toolbar_single_row(probe, width)
            if actual_tier != expected_tier:
                raise AssertionError(
                    f"{width} 工具栏分档应为 {expected_tier}，实际 {actual_tier}"
                )
            if width <= 800:
                if probe.locator(".zone-card").count() != 3 or probe.locator(".zones-table").count() != 0:
                    raise AssertionError(f"{width} 默认应为卡片视图")
                card_columns = probe.locator(".zone-card").evaluate_all(
                    "(els) => [...new Set(els.map((el) => Math.round(el.getBoundingClientRect().left)))]"
                )
                if len(card_columns) != 1:
                    raise AssertionError(f"{width} 卡片视图应为单列: {card_columns}")
                if probe.locator(".zones-search-trigger").count() != 1:
                    raise AssertionError(f"{width} 应显示搜索图标按钮")
            else:
                if probe.locator(".zones-table").count() != 1 or probe.locator(".zone-card").count() != 0:
                    raise AssertionError(f"{width} 默认应为表格视图")
                if probe.locator(".zones-search input").count() != 1:
                    raise AssertionError(f"{width} 应显示内联搜索框")
            medium_or_wide = expected_tier in {"medium", "wide"}
            if probe.locator(".zones-toolbar .filter-trigger").count() != (1 if medium_or_wide else 0):
                raise AssertionError(f"{width} 条件筛选内联状态与档位不符")
            if probe.locator(".zones-toolbar [data-table-display-trigger]").count() != (
                1 if medium_or_wide else 0
            ):
                raise AssertionError(f"{width} 显示选项内联状态与档位不符")
            if probe.locator(
                ".zones-toolbar [data-selection-scope-trigger]"
            ).count() != (1 if medium_or_wide else 0):
                raise AssertionError(f"{width} 选择范围内联状态与档位不符")
            if probe.locator(".toolbar-inline-view-switch").count() != (
                1 if expected_tier == "wide" else 0
            ):
                raise AssertionError(f"{width} 视图切换内联状态与档位不符")
            if width == 801:
                panel = open_more(probe)
                if (
                    probe.locator("dialog.table-sheet.toolbar-sheet").count() != 0
                    or panel.get_attribute("role") != "dialog"
                ):
                    raise AssertionError("801 桌面视口应使用锚定气泡而非底部弹窗")
                if panel.locator('[data-toolbar-action="condition-filter"]').count() != 0:
                    raise AssertionError("801 中档更多弹窗不应重复条件筛选")
                if panel.locator('[data-toolbar-action="display-options"]').count() != 0:
                    raise AssertionError("801 中档更多弹窗不应重复显示选项")
                if panel.locator('[aria-label="列表视图"]').count() != 1:
                    raise AssertionError("801 中档更多弹窗缺少列表视图切换")
                close_sheet(probe, panel)
            if width == 800:
                panel = open_more(probe)
                if (
                    probe.locator(".popover-panel.toolbar-more-popover").count() != 0
                    or panel.get_attribute("aria-modal") != "true"
                ):
                    raise AssertionError("800 窄屏应使用模态底部弹窗而非锚定气泡")
                close_sheet(probe, panel)
            probe.close()

        # 扩展状态：条件面板原生“状态”行与概览卡片共用单一状态源，状态文案本地化。
        timer.mark("扩展状态筛选与条件面板单一状态源。")
        extended_item = {
            "name": "paused.example.org",
            "status": "deactivated",
            "id": "z4",
            "name_servers": [
                "ns1.paused.example.org",
                "ns2.paused.example.org",
            ],
        }
        ZONES["items"].append(extended_item)
        ZONES["total"] = len(ZONES["items"])
        ext_page = new_page(1440)
        try:
            ext_page.goto(base + "/zones", wait_until="domcontentloaded")
            ext_page.wait_for_selector("[data-zones-page]", timeout=10_000)
            ext_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 4",
                timeout=10_000,
            )
            ext_page.locator(".zones-toolbar .filter-trigger").click()
            ext_panel = ext_page.locator(
                ".popover-panel.filter-conditions-panel"
            )
            ext_panel.wait_for(state="visible", timeout=5_000)
            if (
                ext_panel.locator(
                    ".filter-condition-pinned, [data-zones-condition-status]"
                ).count()
                != 0
            ):
                raise AssertionError("条件面板不应包含独立状态下拉槽")
            status_row = ext_panel.locator(".filter-condition-row").first
            status_row.locator(".filter-condition-field").select_option("status")
            status_operator = status_row.locator(".filter-condition-operator")
            if (
                status_operator.input_value() != "equals"
                or not status_operator.is_disabled()
            ):
                raise AssertionError("状态条件行操作符应为禁用的“等于”")
            status_select = status_row.locator(".filter-condition-value")
            status_options = status_select.locator("option").evaluate_all(
                "(els) => els.map((el) => [el.value, (el.textContent || '').trim()])"
            )
            if status_options != [
                ["", "选择状态"],
                ["active", "已激活"],
                ["pending", "待激活"],
                ["moved", "待迁移"],
                ["initializing", "初始化中"],
                ["deactivated", "已停用"],
                ["deleted", "已删除"],
            ]:
                raise AssertionError(f"状态条件行选项异常: {status_options}")
            status_select.select_option("deactivated")
            ext_panel.get_by_role("button", name="应用筛选", exact=True).click()
            ext_panel.wait_for(state="detached", timeout=5_000)
            ext_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 1 && !!document.querySelector('[data-zone-row=\"paused.example.org\"]')",
                timeout=5_000,
            )
            ext_bar = ext_page.locator(".zones-panel [data-active-filter-bar]")
            if (
                "状态 等于 已停用" not in ext_bar.inner_text()
                or "筛选后 1 / 全部 4 个域名" not in ext_bar.inner_text()
                or ext_page.locator(".zones-table .status-badge").inner_text().strip()
                != "已停用"
                or ext_page.locator(".zones-toolbar .filter-trigger .filter-trigger-count").inner_text().strip()
                != "1"
                or any(
                    card.get_attribute("aria-pressed") == "true"
                    for card in ext_page.locator(
                        '[data-zones-kpi-card="all"], [data-zones-kpi-card="pending"], [data-zones-kpi-card="moved"]'
                    ).all()
                )
            ):
                raise AssertionError("扩展状态筛选回显或本地化异常")
            ext_page.locator('[data-zones-kpi-card="pending"]').click()
            ext_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 1 && !!document.querySelector('[data-zone-row=\"pending.example.org\"]')",
                timeout=5_000,
            )
            if (
                "状态 等于 待激活" not in ext_bar.inner_text()
                or ext_page.locator('[data-zones-kpi-card="pending"]').get_attribute(
                    "aria-pressed"
                )
                != "true"
                or ext_page.locator('[data-zones-kpi-card="all"]').get_attribute(
                    "aria-pressed"
                )
                != "false"
            ):
                raise AssertionError("卡片设置状态后筛选条或选中态未同步")
            ext_page.locator(".zones-toolbar .filter-trigger").click()
            ext_panel = ext_page.locator(
                ".popover-panel.filter-conditions-panel"
            )
            ext_panel.wait_for(state="visible", timeout=5_000)
            if (
                ext_panel.locator(".filter-condition-field").input_value()
                != "status"
                or ext_panel.locator(".filter-condition-value").input_value()
                != "pending"
            ):
                raise AssertionError("条件面板状态行未与卡片状态同步")
            ext_panel.locator(".filter-condition-value").select_option("active")
            ext_panel.get_by_role("button", name="应用筛选", exact=True).click()
            ext_panel.wait_for(state="detached", timeout=5_000)
            ext_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 2",
                timeout=5_000,
            )
            if "状态 等于 已激活" not in ext_bar.inner_text() or any(
                card.get_attribute("aria-pressed") == "true"
                for card in ext_page.locator(
                    '[data-zones-kpi-card="all"], [data-zones-kpi-card="pending"], [data-zones-kpi-card="moved"]'
                ).all()
            ):
                raise AssertionError("条件面板设置状态后筛选条或卡片选中态未同步")
            ext_bar.get_by_role(
                "button", name="移除筛选：状态 等于 已激活", exact=True
            ).click()
            ext_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 4",
                timeout=5_000,
            )
            if (
                ext_bar.count() != 0
                or ext_page.locator('[data-zones-kpi-card="all"]').get_attribute(
                    "aria-pressed"
                )
                != "true"
            ):
                raise AssertionError("移除状态 chip 后未恢复全部状态")

            # 状态条件行与其他条件共用 AND/OR 匹配与唯一字段约束。
            ext_page.locator(".zones-toolbar .filter-trigger").click()
            ext_panel = ext_page.locator(
                ".popover-panel.filter-conditions-panel"
            )
            ext_panel.wait_for(state="visible", timeout=5_000)
            first_row = ext_panel.locator(".filter-condition-row").first
            first_row.locator(".filter-condition-field").select_option("status")
            first_row.locator(".filter-condition-value").select_option("pending")
            ext_panel.get_by_role("button", name="添加条件", exact=True).click()
            second_row = ext_panel.locator(".filter-condition-row").nth(1)
            status_option_disabled = second_row.locator(
                '.filter-condition-field option[value="status"]'
            ).evaluate("(el) => el.disabled")
            if not status_option_disabled:
                raise AssertionError("条件面板应限制只保留一条状态条件行")
            second_row.locator(".filter-condition-value").fill("shop")
            ext_panel.locator(".filter-condition-match").click()
            ext_panel.get_by_role("button", name="应用筛选", exact=True).click()
            ext_panel.wait_for(state="detached", timeout=5_000)
            ext_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 2",
                timeout=5_000,
            )
            if (
                "任一满足 (OR)" not in ext_bar.inner_text()
                or "状态 等于 待激活" not in ext_bar.inner_text()
                or "域名 包含 shop" not in ext_bar.inner_text()
                or ext_page.locator('[data-zones-kpi-card="pending"]').get_attribute(
                    "aria-pressed"
                )
                != "true"
            ):
                raise AssertionError("状态行与其他条件未共用 OR 匹配或回显异常")
            ext_bar.get_by_role(
                "button", name="移除筛选：域名 包含 shop", exact=True
            ).click()
            ext_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 1",
                timeout=5_000,
            )
            if (
                "任一满足 (OR)" in ext_bar.inner_text()
                or "状态 等于 待激活" not in ext_bar.inner_text()
            ):
                raise AssertionError("移除其他条件后单状态行匹配方式或回显异常")

            # 条件面板“清除全部”同时清空状态条件并保持面板打开。
            ext_page.locator(".zones-toolbar .filter-trigger").click()
            ext_panel = ext_page.locator(
                ".popover-panel.filter-conditions-panel"
            )
            ext_panel.wait_for(state="visible", timeout=5_000)
            ext_panel.get_by_role(
                "button", name="清除全部", exact=True
            ).click()
            ext_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 4",
                timeout=5_000,
            )
            if (
                ext_bar.count() != 0
                or not ext_panel.is_visible()
                or ext_page.locator('[data-zones-kpi-card="all"]').get_attribute(
                    "aria-pressed"
                )
                != "true"
            ):
                raise AssertionError("条件面板清除全部未清空状态条件或未保持面板打开")
            ext_page.keyboard.press("Escape")
            ext_panel.wait_for(state="detached", timeout=5_000)
        finally:
            ZONES["items"] = [
                item
                for item in ZONES["items"]
                if item.get("name") != "paused.example.org"
            ]
            ZONES["total"] = len(ZONES["items"])
            ext_page.close()

        timer.mark("域名列表行快捷操作气泡与右键菜单。")
        run_quick_actions_checks(ctx, new_page)

        page.close()
    finally:
        ZONES["items"] = saved_items
        ZONES["total"] = saved_total
        ZONES["items"] = [dict(item) for item in ZONES["items"]]
        if zone_errors:
            errors.extend(zone_errors[:3])
