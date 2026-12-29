# -*- coding: utf-8 -*-
"""响应式、390 窄屏、导航与大规模记录/目录展示。"""

from __future__ import annotations

import json
import os
import time

from urllib.parse import parse_qs, urlparse


def run(ctx) -> None:
    api = ctx.api
    base = ctx.base
    browser = ctx.browser
    data_requests = ctx.data_requests
    errors = ctx.errors
    find_batch_state = ctx.find_batch_state
    open_zones_tool = ctx.open_zones_tool
    page = ctx.page
    pick_account = ctx.pick_account
    pick_zone = ctx.pick_zone
    selected = ctx.selected
    shots = ctx.shots
    timer = ctx.timer
    wait_for_animations = ctx.wait_for_animations
    wait_for_layout = ctx.wait_for_layout
    wait_for_shot = ctx.wait_for_shot

    timer.mark("响应式、顶栏导航与 390 布局。")
    if "core" in selected:
        page.locator(".sidebar [data-domain-nav]").click()
        page.wait_for_function(
            "window.location.pathname === '/zones'", timeout=10_000
        )
    else:
        page.goto(base + "/zones", wait_until="domcontentloaded")
    page.wait_for_selector("[data-zones-page]", timeout=10_000)

    tablet = browser.new_page(viewport={"width": 768, "height": 900})
    tablet.on("pageerror", lambda exc: errors.append(f"tablet pageerror: {exc}"))
    tablet.route("**/api/v1/**", api)
    tablet.goto(base, wait_until="domcontentloaded")
    pick_account(tablet)
    pick_zone(tablet)
    ctx.click_zone_row_action(tablet, "example.com", "detail")
    tablet.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    tablet.wait_for_selector(".record-card", state="visible", timeout=10_000)
    tablet_overflow = tablet.evaluate(
        "document.documentElement.scrollWidth - window.innerWidth"
    )
    if tablet_overflow > 1:
        raise AssertionError(f"768 页面横滚 {tablet_overflow}px")
    tablet.screenshot(path=os.path.join(shots, "workspace_768.png"))
    if not tablet.locator(".zone-detail-page .sort-select").is_visible():
        raise AssertionError("768 卡片视图缺少工具栏排序入口")
    tablet.locator(".zone-detail-page .sort-select select").select_option("-name")
    tablet.wait_for_function(
        "document.querySelector('.record-card .record-name')?.textContent?.trim() === 'www'",
        timeout=5_000,
    )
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
    compact.goto(base, wait_until="domcontentloaded")
    pick_account(compact)
    pick_zone(compact)
    ctx.click_zone_row_action(compact, "example.com", "detail")
    compact.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    compact.wait_for_selector(".zone-detail-page .records-table tbody tr", timeout=10_000)
    if not compact.locator(".zone-detail-page .table-wrap").is_visible():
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
    desktop.goto(base, wait_until="domcontentloaded")
    pick_account(desktop)
    pick_zone(desktop)
    ctx.click_zone_row_action(desktop, "example.com", "detail")
    desktop.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    desktop.wait_for_selector(".zone-detail-page .records-table tbody tr", timeout=10_000)
    desktop_overflow = desktop.evaluate(
        "document.documentElement.scrollWidth - window.innerWidth"
    )
    if desktop_overflow > 1:
        raise AssertionError(f"1280 页面横滚 {desktop_overflow}px")
    desktop.locator(".zone-detail-page .records-toolbar [data-table-display-trigger]").click()
    desktop_panel = desktop.locator(".popover-panel.display-panel")
    desktop_panel.wait_for(state="visible", timeout=5_000)
    wait_for_animations(desktop, ".popover-panel.display-panel")
    desktop_panel.get_by_role("tab", name="列宽", exact=True).click()
    desktop_panel_box = desktop_panel.bounding_box()
    if (
        desktop_panel_box["x"] < 0
        or desktop_panel_box["x"] + desktop_panel_box["width"] > 1280
    ):
        raise AssertionError(f"1280 显示选项面板越出视口: {desktop_panel_box}")
    desktop_fit_bad = desktop.evaluate(
        """() => {
          const panel = document.querySelector('.popover-panel.display-panel');
          const box = panel.getBoundingClientRect();
          return [...panel.querySelectorAll('.display-width-toolbar button, .display-width-row')]
            .map((el) => el.getBoundingClientRect())
            .filter((r) => r.left < box.left - 1 || r.right > box.right + 1).length;
        }"""
    )
    if (
        desktop_panel.locator("[data-display-fit-all]").is_disabled()
        or desktop_panel.locator(
            "[data-display-fit-column]:disabled"
        ).count()
        != 0
        or desktop_fit_bad != 0
    ):
        raise AssertionError("1280 表格视图列宽自适应入口异常或越出面板")
    desktop.screenshot(path=os.path.join(shots, "workspace_1280.png"))
    desktop.keyboard.press("Escape")
    desktop_panel.wait_for(state="detached", timeout=5_000)
    desktop.close()

    mobile = browser.new_page(viewport={"width": 390, "height": 900})
    mobile.on("pageerror", lambda exc: errors.append(f"mobile pageerror: {exc}"))
    mobile.route("**/api/v1/**", api)
    mobile.goto(base, wait_until="domcontentloaded")
    pick_account(mobile)
    pick_zone(mobile)
    ctx.click_zone_row_action(mobile, "example.com", "detail")
    mobile.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    mobile.wait_for_selector(".record-card", state="visible", timeout=10_000)
    overflow = mobile.evaluate(
        "document.documentElement.scrollWidth - window.innerWidth"
    )
    if overflow > 1:
        raise AssertionError(f"390 页面横滚 {overflow}px")
    mobile.screenshot(path=os.path.join(shots, "workspace_390.png"))
    mobile.locator(".zone-detail-page .records-toolbar [data-table-display-trigger]").click()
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
    mobile.wait_for_function(
        "document.querySelectorAll('.record-card .record-card-content').length === 0",
        timeout=5_000,
    )
    if mobile.locator(".record-card .record-card-content").count() != 0:
        raise AssertionError("390 卡片视图未同步隐藏内容列")
    mobile_panel.locator(".display-item", has_text="内容").locator(
        "input[type=checkbox]"
    ).check()
    mobile.wait_for_function(
        "document.querySelectorAll('.record-card .record-card-content').length > 0",
        timeout=5_000,
    )
    mobile_panel.get_by_role("tab", name="列宽", exact=True).click()
    mobile_width_panel = mobile.evaluate(
        """() => {
          const panel = document.querySelector('.popover-panel.display-panel');
          const box = panel.getBoundingClientRect();
          const body = panel.querySelector('.display-body:not([hidden])');
          const bad = [...panel.querySelectorAll('.display-width-toolbar button, .display-width-row')]
            .filter((el) => {
              const r = el.getBoundingClientRect();
              return r.left < box.left - 1 || r.right > box.right + 1;
            }).length;
          return {
            bad,
            within: box.left >= -1 && box.right <= window.innerWidth + 1,
            pageOverflow: document.documentElement.scrollWidth - window.innerWidth,
            bodyOverflow: body ? body.scrollWidth - body.clientWidth : null,
          };
        }"""
    )
    if (
        mobile_width_panel["bad"] != 0
        or not mobile_width_panel["within"]
        or mobile_width_panel["pageOverflow"] > 1
        or (mobile_width_panel["bodyOverflow"] or 0) > 1
        or not mobile_panel.locator("[data-display-fit-all]").is_disabled()
        or mobile_panel.locator("[data-display-fit-column]:not(:disabled)").count()
        != 0
        or "当前为卡片视图，切换到表格视图后可用"
        not in mobile_panel.locator(".display-fit-note").inner_text()
    ):
        raise AssertionError(f"390 列宽页签布局或卡片禁用态异常: {mobile_width_panel}")
    mobile.screenshot(
        path=os.path.join(shots, "records_display_widths_390.png")
    )
    mobile.screenshot(path=os.path.join(shots, "records_display_panel_390.png"))
    mobile_panel.get_by_role("tab", name="显示列", exact=True).click()
    mobile_panel.get_by_role("button", name="完成", exact=True).click()
    mobile_panel.wait_for(state="detached", timeout=5_000)

    narrow = browser.new_page(viewport={"width": 320, "height": 720})
    narrow.on("pageerror", lambda exc: errors.append(f"320 pageerror: {exc}"))
    narrow.route("**/api/v1/**", api)
    narrow.goto(base, wait_until="domcontentloaded")
    pick_account(narrow)
    pick_zone(narrow)
    ctx.click_zone_row_action(narrow, "example.com", "detail")
    narrow.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    narrow.wait_for_selector(".record-card", state="visible", timeout=10_000)
    narrow.locator(
        ".zone-detail-page .records-toolbar [data-table-display-trigger]"
    ).click()
    narrow_panel = narrow.locator(".popover-panel.display-panel")
    narrow_panel.wait_for(state="visible", timeout=5_000)
    narrow_panel.get_by_role("tab", name="列宽", exact=True).click()
    narrow_metrics = narrow.evaluate(
        """() => {
          const panel = document.querySelector('.popover-panel.display-panel');
          const box = panel.getBoundingClientRect();
          const body = panel.querySelector('.display-body:not([hidden])');
          const bad = [...panel.querySelectorAll('.display-width-toolbar button, .display-width-row')]
            .filter((el) => {
              const r = el.getBoundingClientRect();
              return r.left < box.left - 1 || r.right > box.right + 1;
            }).length;
          return {
            bad,
            within: box.left >= -1 && box.right <= window.innerWidth + 1,
            pageOverflow: document.documentElement.scrollWidth - window.innerWidth,
            bodyOverflow: body ? body.scrollWidth - body.clientWidth : null,
          };
        }"""
    )
    if (
        narrow_metrics["bad"] != 0
        or not narrow_metrics["within"]
        or narrow_metrics["pageOverflow"] > 1
        or (narrow_metrics["bodyOverflow"] or 0) > 1
        or not narrow_panel.locator("[data-display-fit-all]").is_disabled()
        or narrow_panel.locator("[data-display-fit-column]:not(:disabled)").count()
        != 0
        or "当前为卡片视图，切换到表格视图后可用"
        not in narrow_panel.locator(".display-fit-note").inner_text()
    ):
        raise AssertionError(
            f"320 列宽页签布局或卡片禁用态异常: {narrow_metrics}"
        )
    narrow.screenshot(path=os.path.join(shots, "records_display_widths_320.png"))
    narrow_panel.get_by_role("tab", name="显示列", exact=True).click()
    narrow_panel.get_by_role("button", name="完成", exact=True).click()
    narrow_panel.wait_for(state="detached", timeout=5_000)
    narrow.close()

    timer.mark('390 条件筛选面板：视口内、两行条件网格、无页面横滚。')
    # 390 条件筛选面板：视口内、两行条件网格、无页面横滚。
    mobile.locator(".zone-detail-page .records-toolbar .filter-trigger").click()
    mobile_condition_panel = mobile.locator(
        ".popover-panel.filter-conditions-panel"
    )
    mobile_condition_panel.wait_for(state="visible", timeout=5_000)
    wait_for_animations(mobile, ".popover-panel.filter-conditions-panel")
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

    mobile.goto(f"{base}/zones", wait_until="domcontentloaded")
    mobile.wait_for_selector(".zone-card", state="visible", timeout=10_000)
    ctx.select_account_scope(mobile, "t1")
    mobile.wait_for_selector(".zone-card", state="visible", timeout=10_000)
    zones_overflow = mobile.evaluate(
        "document.documentElement.scrollWidth - window.innerWidth"
    )
    if zones_overflow > 1:
        raise AssertionError(f"390 域名管理横滚 {zones_overflow}px")
    if mobile.locator(".zones-table-wrap").is_visible():
        raise AssertionError("390 域名管理不应显示桌面表格")
    more_trigger = mobile.locator(".zones-toolbar [data-toolbar-more-trigger]")
    if not more_trigger.is_visible():
        raise AssertionError("390 域名工具栏缺少更多操作入口")
    more_trigger.click()
    more_sheet = mobile.locator("dialog.table-sheet.toolbar-sheet")
    more_sheet.wait_for(timeout=5_000)
    sort_select = more_sheet.locator('select[aria-label="排序"]')
    if sort_select.count() != 1:
        raise AssertionError("390 域名卡片视图更多弹窗缺少排序下拉")
    sort_select.select_option("-name")
    more_sheet.wait_for(state="detached", timeout=5_000)
    wait_for_layout(mobile)
    if (
        mobile.locator(".zone-card .zone-name-button").first.inner_text().strip()
        != "shop.example.net"
    ):
        raise AssertionError("390 域名卡片按名称降序结果异常")
    more_trigger.click()
    more_sheet = mobile.locator("dialog.table-sheet.toolbar-sheet")
    more_sheet.wait_for(timeout=5_000)
    sort_select = more_sheet.locator('select[aria-label="排序"]')
    if sort_select.input_value() != "-name":
        raise AssertionError("390 域名排序下拉选择未生效")
    sort_select.select_option("")
    more_sheet.wait_for(state="detached", timeout=5_000)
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
    wait_for_animations(mobile, ".remove-zones-modal")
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
    # 390 域名管理批量工具菜单与动作弹窗：无页面横滚、预览正文内滚、关闭回焦。
    mobile.locator(".zones-bulk-bar").get_by_role(
        "button", name="清除选择", exact=True
    ).click()
    mobile.wait_for_selector(".zones-bulk-bar", state="detached", timeout=5_000)
    mobile.locator("[data-bulk-tools-trigger]").click()
    mobile.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    menu_overflow = mobile.evaluate(
        "document.documentElement.scrollWidth - window.innerWidth"
    )
    if menu_overflow > 1:
        raise AssertionError(f"390 域名批量工具菜单横滚 {menu_overflow}px")
    mobile.wait_for_timeout(180)
    mobile.screenshot(
        path=os.path.join(shots, "zones_bulk_tools_menu_390.png")
    )
    mobile.locator('[data-bulk-action="update"]').click()
    mobile.wait_for_selector("[data-zone-bulk-dialog]", timeout=5_000)
    wait_for_animations(mobile, ".zone-bulk-modal")
    dialog_overflow = mobile.evaluate(
        "document.documentElement.scrollWidth - window.innerWidth"
    )
    if dialog_overflow > 1:
        raise AssertionError(f"390 域名批量工具弹窗横滚 {dialog_overflow}px")
    modal_box = mobile.locator(".zone-bulk-modal").bounding_box()
    if not modal_box or modal_box["x"] < -1 or modal_box["width"] > 392:
        raise AssertionError(f"390 域名批量工具弹窗宽度越界: {modal_box}")
    mobile.locator("#action-update-content").fill("198.51.100.77")
    mobile.get_by_role("button", name="预览变更", exact=True).click()
    mobile.wait_for_selector(
        '[data-zone-bulk-dialog][data-zone-bulk-step="preview"]',
        timeout=10_000,
    )
    preview_overflow = mobile.evaluate(
        "document.documentElement.scrollWidth - window.innerWidth"
    )
    if preview_overflow > 1:
        raise AssertionError(f"390 域名批量预览横滚 {preview_overflow}px")
    scroll_metrics = mobile.locator(
        "[data-zone-bulk-dialog] [data-zone-bulk-scroll]"
    ).evaluate(
        "(el) => ({scrollWidth: el.scrollWidth, clientWidth: el.clientWidth})"
    )
    if scroll_metrics["scrollWidth"] > scroll_metrics["clientWidth"] + 1:
        raise AssertionError(f"390 批量预览正文区出现横向溢出: {scroll_metrics}")
    mobile.wait_for_timeout(180)
    mobile.screenshot(
        path=os.path.join(shots, "zones_bulk_tools_preview_390.png")
    )
    trigger = mobile.locator("[data-bulk-tools-trigger]")
    # 预览完成后面板应保持焦点在弹窗内，Esc 关闭并回焦触发按钮。
    mobile.locator(".preview-panel .form-actions").get_by_role(
        "button", name="返回修改", exact=True
    ).click()
    mobile.wait_for_selector(
        '[data-zone-bulk-dialog][data-zone-bulk-step="form"]',
        timeout=5_000,
    )
    mobile.keyboard.press("Escape")
    mobile.wait_for_selector(
        "[data-zone-bulk-dialog]", state="detached", timeout=5_000
    )
    mobile.wait_for_function(
        "document.activeElement?.hasAttribute('data-bulk-tools-trigger')",
        timeout=2_000,
    )
    if not trigger.is_visible():
        raise AssertionError("390 域名批量工具触发按钮在关闭后应保持可见")
    timer.mark('清掉上一段域名批量测试留下的会话选择，避免域名页批量条遮挡行“详情”。')
    # 清掉上一段域名批量测试留下的会话选择，避免域名页批量条遮挡行“详情”。
    mobile.evaluate("sessionStorage.removeItem('cf-zones-selected')")
    mobile.goto(base, wait_until="domcontentloaded")
    pick_account(mobile)
    pick_zone(mobile)

    mobile.get_by_role("button", name="打开导航", exact=True).click()
    mobile.wait_for_function(
        "document.querySelector('.app.nav-open') !== null", timeout=5_000
    )
    if mobile.locator(".app.nav-open").count() != 1:
        raise AssertionError("390 侧栏未打开")
    if not mobile.locator(".sidebar [data-domain-nav]").is_visible():
        raise AssertionError("390 侧栏展开后域名顶层入口不可见")
    if (
        mobile.locator(".sidebar [data-domain-nav]").get_attribute(
            "aria-current"
        )
        != "page"
    ):
        raise AssertionError("390 域名管理页侧栏域名入口未激活")
    if (
        mobile.locator(
            ".sidebar .nav-submenu, .sidebar .nav-sublink, .sidebar [data-domain-menu], .sidebar [data-domain-add]"
        ).count()
        != 0
    ):
        raise AssertionError("390 侧栏不应保留域名二级菜单或独立添加入口")
    mobile.screenshot(path=os.path.join(shots, "nav_390.png"))
    mobile.get_by_role("button", name="关闭导航", exact=True).click()
    mobile.wait_for_function(
        "document.querySelector('.app.nav-open') === null && getComputedStyle(document.querySelector('.sidebar')).visibility === 'hidden'",
        timeout=5_000,
    )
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
    mobile.wait_for_function(
        "document.querySelector('.app.nav-open') !== null", timeout=5_000
    )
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
    mobile.wait_for_function(
        "document.querySelector('.app.nav-open') === null && getComputedStyle(document.querySelector('.sidebar')).visibility === 'hidden'",
        timeout=5_000,
    )
    if mobile.locator(".app.nav-open").count() != 0:
        raise AssertionError("390 代理弹窗关闭后侧栏未关闭")

    timer.mark('390 域名详情页：卡片视图、批量工具菜单与动作面板覆盖。')
    # 390 域名详情页：卡片视图、批量工具菜单与动作面板覆盖。
    ctx.click_zone_row_action(mobile, "example.com", "detail")
    mobile.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    mobile.wait_for_selector(".record-card", state="visible", timeout=10_000)
    mobile.locator(".record-card input[type=checkbox]").first.check()
    mobile.wait_for_selector("[data-bulk-zone]", timeout=5_000)
    if mobile.locator(".zd-bulk-action-card").count() != 0:
        raise AssertionError("390 批量模式不应再包含动作卡片")
    mobile.locator("[data-bulk-tools-trigger]").click()
    mobile.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    menu_box = mobile.locator(".bulk-tools-popover").bounding_box()
    if (
        not menu_box
        or menu_box["x"] < 0
        or menu_box["x"] + menu_box["width"] > 391
    ):
        raise AssertionError(f"390 批量工具菜单超出视口: {menu_box}")
    if (
        mobile.evaluate(
            "document.documentElement.scrollWidth - window.innerWidth"
        )
        > 1
    ):
        raise AssertionError("390 批量工具菜单出现页面横滚")
    wait_for_shot(ctx, mobile, 180)
    mobile.screenshot(path=os.path.join(shots, "bulk_tools_menu_390.png"))
    mobile.locator('[data-bulk-action="update"]').click()
    mobile.wait_for_selector("#zone-detail-action-drawer .zd-drawer-shell", timeout=10_000)
    wait_for_animations(mobile, "#zone-detail-action-drawer")
    drawer_box = mobile.locator("#zone-detail-action-drawer").bounding_box()
    workspace_box = mobile.locator(".zone-detail-workspace").bounding_box()
    if (
        not drawer_box
        or not workspace_box
        or abs(drawer_box["width"] - workspace_box["width"]) > 1
    ):
        raise AssertionError(
            f"390 动作面板未占满内容区: drawer={drawer_box} workspace={workspace_box}"
        )
    if not mobile.locator(".zone-detail-inner-backdrop").is_visible():
        raise AssertionError("390 动作面板缺少内遮罩")
    if (
        mobile.evaluate(
            "document.documentElement.scrollWidth - window.innerWidth"
        )
        > 1
    ):
        raise AssertionError("390 动作面板出现页面横滚")
    mobile.screenshot(path=os.path.join(shots, "action_drawer_390.png"))
    mobile.locator("[data-action-drawer-close]").click()
    mobile.locator("#zone-detail-action-drawer").wait_for(state="hidden", timeout=5_000)
    if mobile.locator("#zone-detail-action-drawer").is_visible():
        raise AssertionError("390 动作面板未关闭")
    mobile.locator("[data-zone-detail-back]").click()
    mobile.wait_for_selector("[data-zone-detail-page]", state="detached", timeout=10_000)
    mobile.wait_for_selector("[data-zones-page]", timeout=10_000)

    mobile.goto(base + "/advanced", wait_until="domcontentloaded")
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

    timer.mark('390 域名管理页跨账号查找弹窗与命中详情：宽度贴合视口，表格只在自身容器内横滚。')
    # 390 域名管理页跨账号查找弹窗与命中详情：宽度贴合视口，表格只在自身容器内横滚。
    mobile.goto(f"{base}/zones", wait_until="domcontentloaded")
    mobile.wait_for_selector("[data-zones-page]", timeout=10_000)
    open_zones_tool(mobile, "[data-find-trigger]")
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
    mobile.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    if mobile.locator("[data-find-dialog]").count() != 0:
        raise AssertionError("390 打开域名详情后应关闭查找弹窗")
    mobile.wait_for_selector(".record-card", state="visible", timeout=10_000)
    detail_box = mobile.locator("[data-zone-detail-page]").bounding_box()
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
        mobile.locator(".zone-detail-body").evaluate(
            "el => el.scrollWidth - el.clientWidth"
        )
        > 1
    ):
        raise AssertionError("390 详情弹窗正文出现横向溢出")
    mobile.screenshot(path=os.path.join(shots, "find_detail_390.png"))
    mobile.locator("[data-zone-detail-back]").click()
    mobile.wait_for_selector(
        "[data-zone-detail-page]", state="detached", timeout=5_000
    )
    mobile.wait_for_selector("[data-zones-page]", timeout=10_000)

    mobile.get_by_role("button", name="打开导航", exact=True).click()
    mobile.wait_for_function(
        "document.querySelector('.app.nav-open') !== null", timeout=5_000
    )
    mobile.get_by_role("link", name="运行参数", exact=True).click()
    mobile.wait_for_function(
        "window.location.pathname === '/advanced/runtime'", timeout=10_000
    )
    mobile.wait_for_selector("text=速度档位", timeout=10_000)
    mobile.wait_for_function(
        "document.querySelector('.sidebar .nav-link[aria-current=\"page\"]')?.textContent?.includes('运行参数')",
        timeout=10_000,
    )
    mobile.wait_for_function(
        "document.querySelector('.app.nav-open') === null && getComputedStyle(document.querySelector('.sidebar')).visibility === 'hidden'",
        timeout=5_000,
    )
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
    mobile.wait_for_function(
        "document.querySelector('.app.nav-open') !== null", timeout=5_000
    )
    mobile.get_by_role("link", name="邮箱转发", exact=True).click()
    mobile.wait_for_function(
        "window.location.pathname === '/advanced/email-routing'", timeout=10_000
    )
    mobile.wait_for_selector("text=邮箱转发（Email Routing）", timeout=10_000)
    wait_for_layout(mobile)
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
        wait_until="domcontentloaded",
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
    large.goto(base, wait_until="domcontentloaded")
    pick_account(large)
    pick_zone(large)
    ctx.click_zone_row_action(large, "example.com", "detail")
    large.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    large.wait_for_function(
        "document.querySelectorAll('.zone-detail-page .records-table tbody tr:not(.skeleton-row)').length === 50",
        timeout=10_000,
    )
    if "共 620 条" not in large.locator(".zone-detail-page .records-footer span").first.inner_text():
        raise AssertionError("大 zone 未进入服务端分页模式")
    before_large_sort = sum(
        1
        for method, path in data_requests
        if method == "GET" and path.endswith("/api/v1/records")
    )
    large.get_by_role("button", name="名称", exact=True).click()
    deadline = time.time() + 5
    while (
        sum(
            1
            for method, path in data_requests
            if method == "GET" and path.endswith("/api/v1/records")
        )
        <= before_large_sort
        and time.time() < deadline
    ):
        large.wait_for_timeout(20)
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
