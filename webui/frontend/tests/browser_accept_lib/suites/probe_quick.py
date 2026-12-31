# -*- coding: utf-8 -*-
"""网站拨测站点清单：行快捷操作气泡、单 ⋯ 操作列、右键菜单与卡片入口验收。"""

from __future__ import annotations

import os
import re
import time


def run_site_quick_actions_checks(ctx, new_page) -> None:
    base = ctx.base
    shots = ctx.shots
    wait_for_layout = ctx.wait_for_layout
    wait_for_animations = ctx.wait_for_animations
    ctx.timer.mark("站点清单：行快捷操作气泡、右键菜单与卡片入口。")

    EXPECTED_LABELS = ["查看完整详情", "立即拨测", "打开网站", "移出清单"]
    EXPECTED_KEYS = ["detail", "run", "open-site", "remove"]

    def check(condition: bool, message: str) -> None:
        if not condition:
            raise AssertionError(message)

    def menu_of(page):
        return page.locator("[data-row-action-menu]")

    def wait_menu_detached(page) -> None:
        page.wait_for_function(
            "() => !document.querySelector('[data-row-action-menu]')",
            timeout=5_000,
        )

    def item_for(page, host: str):
        return page.locator(
            f'[data-site-row="{host}"], [data-site-card="{host}"]'
        ).first

    def host_button_for(page, host: str):
        return item_for(page, host).locator(".site-probe-host-button").first

    def trigger_for(page, host: str):
        return item_for(page, host).locator(".row-quick-trigger").first

    def active_label(page) -> str:
        return page.evaluate(
            """() => {
              const item = document.activeElement?.closest?.('[role="menuitem"]');
              return (item?.querySelector('.row-action-label')?.textContent || '').trim();
            }"""
        )

    def layout_snapshot(page, host: str) -> dict:
        return page.evaluate(
            """(host) => {
              const row = document.querySelector(`[data-site-row="${host}"]`);
              const card = document.querySelector(`[data-site-card="${host}"]`);
              if (row) {
                const wrap = document.querySelector('.site-probe-table-wrap');
                const table = document.querySelector('.site-probe-table');
                const check = row.querySelector('.check-cell input');
                const cells = [...row.children].map((td) => td.getBoundingClientRect().width);
                return {
                  kind: 'row',
                  height: row.getBoundingClientRect().height,
                  tableWidth: table ? table.getBoundingClientRect().width : 0,
                  scrollLeft: wrap ? wrap.scrollLeft : 0,
                  scrollTop: wrap ? wrap.scrollTop : 0,
                  checked: check ? check.checked : null,
                  cells,
                };
              }
              if (card) {
                const check = card.querySelector('.check-cell input');
                return {
                  kind: 'card',
                  height: card.getBoundingClientRect().height,
                  tableWidth: 0,
                  scrollLeft: 0,
                  scrollTop: 0,
                  checked: check ? check.checked : null,
                  cells: [card.getBoundingClientRect().width],
                };
              }
              return { error: 'missing' };
            }""",
            host,
        )

    def assert_same_layout(before: dict, after: dict, label: str) -> None:
        check(
            before.get("error") is None and after.get("error") is None,
            f"{label} 缺少布局取样: {before} / {after}",
        )
        check(
            abs(before["height"] - after["height"]) <= 0.5,
            f"{label} 行/卡片高度变化: {before['height']} -> {after['height']}",
        )
        check(
            abs(before["tableWidth"] - after["tableWidth"]) <= 0.5,
            f"{label} 表宽变化: {before['tableWidth']} -> {after['tableWidth']}",
        )
        check(
            abs(before["scrollLeft"] - after["scrollLeft"]) <= 0.5
            and abs(before["scrollTop"] - after["scrollTop"]) <= 0.5,
            f"{label} 滚动位置变化: {before} -> {after}",
        )
        check(before["checked"] == after["checked"], f"{label} 勾选状态变化")
        check(
            len(before["cells"]) == len(after["cells"])
            and all(
                abs(a - b) <= 0.5
                for a, b in zip(before["cells"], after["cells"])
            ),
            f"{label} 列宽/宽度变化: {before['cells']} -> {after['cells']}",
        )

    def assert_menu_actions(menu, host: str, variant: str) -> None:
        check(menu.get_attribute("data-variant") == variant, f"{variant} 菜单 variant 异常")
        check(menu.get_attribute("role") == "menu", f"{variant} 菜单 role 异常")
        check(
            menu.get_attribute("aria-label")
            == (f"快捷操作 {host}" if variant == "bubble" else f"操作 {host}"),
            f"{variant} 菜单可访问名异常: {menu.get_attribute('aria-label')}",
        )
        labels = [
            t.strip() for t in menu.locator(".row-action-label").all_inner_texts()
        ]
        check(labels == EXPECTED_LABELS, f"{variant} 动作顺序/集合异常: {labels}")
        keys = menu.locator("[data-row-action]").evaluate_all(
            "(els) => els.map((el) => el.getAttribute('data-row-action'))"
        )
        check(keys == EXPECTED_KEYS, f"{variant} 动作 key 异常: {keys}")
        check(
            menu.locator(".row-action-separator").count() == 1,
            f"{variant} 菜单应仅在提示行后保留一条分隔线",
        )
        check(
            menu.locator(".row-action-item").evaluate_all(
                "(els) => els.every((el) => getComputedStyle(el).borderTopWidth === '0px' && getComputedStyle(el).borderBottomWidth === '0px')"
            ),
            f"{variant} 动作行不应带边框",
        )
        detail = menu.locator('[data-row-action="detail"]')
        run = menu.locator('[data-row-action="run"]')
        open_site = menu.locator('[data-row-action="open-site"]')
        remove = menu.locator('[data-row-action="remove"]')
        check(
            detail.locator("svg").count() == 1
            and run.locator("svg").count() == 1
            and open_site.locator("svg").count() == 1
            and remove.locator("svg").count() == 1,
            f"{variant} 菜单动作缺少图标",
        )
        check(
            open_site.get_attribute("href") == f"https://{host}/"
            and open_site.get_attribute("target") == "_blank"
            and "noopener" in (open_site.get_attribute("rel") or "")
            and "noreferrer" in (open_site.get_attribute("rel") or ""),
            f"{variant} 打开网站外链属性异常",
        )
        check(
            "is-danger" in (remove.get_attribute("class") or ""),
            f"{variant} 移出清单缺少危险样式",
        )
        check(
            detail.get_attribute("data-open-site") == host
            and run.get_attribute("data-run-site") == host,
            f"{variant} 菜单动作未保留站点定位属性",
        )

    quick = new_page(1440)
    pending_page = None
    mobile = None
    try:
        quick.goto(base + "/probes?tab=sites", wait_until="domcontentloaded")
        quick.wait_for_selector(".site-probe-overview", timeout=10_000)
        quick.wait_for_selector('[data-site-row="example.com"]', timeout=10_000)
        wait_for_layout(quick)

        # ---- AC-01 操作列收窄为 76px 与单 ⋯ 按钮 ----
        col = quick.evaluate(
            """() => {
              const table = document.querySelector('.site-probe-table');
              const th = table?.querySelector('thead .sticky-action');
              const rows = [...(table?.querySelectorAll('tbody tr') || [])];
              const first = rows[0];
              const cell = first?.querySelector('.sticky-action');
              const btn = first?.querySelector('.row-quick-trigger');
              const btnRect = btn ? btn.getBoundingClientRect() : null;
              return {
                headerText: th?.textContent?.trim() || '',
                headerWidth: th ? Math.round(th.getBoundingClientRect().width) : 0,
                headerPosition: th ? getComputedStyle(th).position : '',
                cellPosition: cell ? getComputedStyle(cell).position : '',
                cellWidth: cell ? Math.round(cell.getBoundingClientRect().width) : 0,
                rowCount: rows.length,
                triggerCounts: rows.map((row) => row.querySelectorAll('.row-quick-trigger').length),
                legacyActions: table.querySelectorAll('.site-probe-actions, .table-action').length,
                triggerSvg: btn ? btn.querySelectorAll('svg').length : 0,
                triggerSize: btnRect ? [Math.round(btnRect.width), Math.round(btnRect.height)] : null,
                triggerLabel: btn?.getAttribute('aria-label') || '',
                triggerTitle: btn?.getAttribute('title') || '',
                triggerPopup: btn?.getAttribute('aria-haspopup') || '',
                triggerExpanded: btn?.getAttribute('aria-expanded'),
                triggerData: btn?.getAttribute('data-site-quick-trigger') || '',
              };
            }"""
        )
        check(
            col["headerText"] == "操作"
            and abs(col["headerWidth"] - 76) <= 1.5
            and col["headerPosition"] == "sticky"
            and col["cellPosition"] == "sticky"
            and abs(col["cellWidth"] - 76) <= 1.5,
            f"站点操作列宽度/表头/粘右异常: {col}",
        )
        check(
            col["rowCount"] == 6
            and all(count == 1 for count in col["triggerCounts"])
            and col["legacyActions"] == 0,
            f"站点行操作应收敛为单个 ⋯: {col}",
        )
        check(
            col["triggerSvg"] == 1
            and col["triggerSize"] == [32, 32]
            and col["triggerLabel"] == "操作 example.com"
            and col["triggerTitle"] == "操作"
            and col["triggerPopup"] == "menu"
            and col["triggerExpanded"] == "false"
            and col["triggerData"] == "example.com",
            f"站点 ⋯ 按钮可访问属性或尺寸异常: {col}",
        )

        example_host = host_button_for(quick, "example.com")
        example_trigger = trigger_for(quick, "example.com")
        before_bubble_layout = layout_snapshot(quick, "example.com")

        # ---- AC-02 主标识悬停 150ms 气泡、结构、动作同源与布局稳定 ----
        example_host.hover()
        quick.wait_for_timeout(40)
        check(menu_of(quick).count() == 0, "悬停 40ms 不应提前打开气泡")
        bubble = menu_of(quick)
        bubble.wait_for(state="visible", timeout=5_000)
        wait_for_animations(quick, "[data-row-action-menu]")
        check(
            bubble.get_attribute("id") == "site-probe-row-quick-menu"
            and bubble.get_attribute("data-placement") in {"right", "left", "above", "below"},
            "站点气泡 id 或定位异常",
        )
        assert_menu_actions(bubble, "example.com", "bubble")
        hint_id = bubble.get_attribute("aria-describedby") or ""
        hint = bubble.locator(f"#{hint_id}").inner_text().strip() if hint_id else ""
        check(
            "点击主机名打开摘要" in hint
            and bubble.locator(".popover-arrow").count() == 1,
            f"站点气泡提示行或箭头异常: {hint!r}",
        )
        check(
            example_host.get_attribute("aria-haspopup") == "dialog"
            and example_host.get_attribute("aria-controls") == "site-probe-row-quick-menu",
            "主标识应保持 dialog 主操作并关联气泡",
        )
        check(
            item_for(quick, "example.com").get_attribute("data-quick-open") == "true",
            "气泡打开时当前行缺少高亮标记",
        )
        check(
            quick.evaluate(
                "document.activeElement && document.activeElement.matches('.popover-panel')"
            )
            is False,
            "悬停打开气泡不应把焦点移入气泡",
        )
        assert_same_layout(
            before_bubble_layout,
            layout_snapshot(quick, "example.com"),
            "悬停打开气泡",
        )
        quick.screenshot(
            path=os.path.join(shots, "site_probes_row_quick_bubble_1440.png")
        )

        # 180ms 宽限期跨间隙移入气泡保持，移出后关闭。
        menu_box = bubble.bounding_box()
        quick.mouse.move(8, 8)
        quick.mouse.move(menu_box["x"] + 40, menu_box["y"] + 40)
        quick.wait_for_timeout(260)
        check(bubble.is_visible(), "宽限期内移入站点气泡应保持打开")
        quick.mouse.move(8, 8)
        quick.wait_for_timeout(340)
        wait_menu_detached(quick)
        check(
            item_for(quick, "example.com").get_attribute("data-quick-open") is None,
            "气泡关闭后应移除行高亮标记",
        )

        # 点击主机名打开摘要并关闭气泡；摘要动作与行气泡同源；关闭回焦不重开。
        example_host.hover()
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        example_host.click()
        drawer = quick.locator(".side-summary-drawer")
        drawer.wait_for(state="visible", timeout=5_000)
        wait_menu_detached(quick)
        summary_keys = drawer.locator("[data-summary-action]").evaluate_all(
            "(els) => els.map((el) => el.getAttribute('data-summary-action'))"
        )
        summary_labels = [
            t.strip()
            for t in drawer.locator(".side-summary-action").all_inner_texts()
        ]
        check(
            summary_keys == EXPECTED_KEYS and summary_labels == EXPECTED_LABELS,
            f"摘要抽屉动作应与行气泡同源: keys={summary_keys}, labels={summary_labels}",
        )
        quick.keyboard.press("Escape")
        drawer.wait_for(state="detached", timeout=5_000)
        wait_for_layout(quick)
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('site-probe-host-button') && document.activeElement?.closest('[data-site-row]')?.getAttribute('data-site-row') === 'example.com'"
            ),
            "摘要关闭后焦点未回到主机名按钮",
        )
        quick.wait_for_timeout(260)
        check(menu_of(quick).count() == 0, "摘要关闭回焦后不应重新触发气泡")

        # 已有模态 dialog[open] 或站点模态遮罩时不弹出气泡。
        quick.evaluate(
            """() => {
              const dialog = document.createElement('dialog');
              dialog.id = 'site-quick-modal-probe';
              dialog.open = true;
              dialog.style.cssText = 'position:fixed;left:8px;top:8px;width:4px;height:4px;padding:0;border:0;';
              document.body.appendChild(dialog);
            }"""
        )
        quick.mouse.move(8, 8)
        check_checkbox_for_dialog = item_for(quick, "example.com").locator(
            ".check-cell input"
        )
        check_checkbox_for_dialog.focus()
        example_host.hover()
        quick.wait_for_timeout(240)
        check(menu_of(quick).count() == 0, "存在 dialog[open] 时不应弹出站点气泡")
        quick.evaluate("() => document.getElementById('site-quick-modal-probe')?.remove()")
        quick.mouse.move(8, 8)
        quick.evaluate(
            """() => {
              const backdrop = document.createElement('div');
              backdrop.id = 'site-quick-backdrop-probe';
              backdrop.className = 'modal-backdrop';
              backdrop.style.cssText = 'position:fixed;left:0;top:0;width:4px;height:4px;';
              document.body.appendChild(backdrop);
            }"""
        )
        quick.mouse.move(8, 8)
        example_host.hover()
        quick.wait_for_timeout(240)
        check(menu_of(quick).count() == 0, "存在站点模态遮罩时不应弹出气泡")
        quick.evaluate("() => document.getElementById('site-quick-backdrop-probe')?.remove()")
        quick.mouse.move(8, 8)

        # ---- AC-03 键盘聚焦触发的气泡、方向键、Esc/Tab 回焦不重开 ----
        check_checkbox = item_for(quick, "example.com").locator(".check-cell input")
        check_checkbox.focus()
        quick.keyboard.press("Tab")
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('site-probe-host-button') && document.activeElement?.closest('[data-site-row]')?.getAttribute('data-site-row') === 'example.com'"
            ),
            "Tab 未聚焦到站点主机名按钮",
        )
        bubble = menu_of(quick)
        bubble.wait_for(state="visible", timeout=5_000)
        assert_menu_actions(bubble, "example.com", "bubble")
        quick.keyboard.press("ArrowDown")
        check(active_label(quick) == "查看完整详情", f"方向键未进入首项: {active_label(quick)}")
        quick.keyboard.press("ArrowDown")
        check(active_label(quick) == "立即拨测", "ArrowDown 未移动到立即拨测")
        quick.keyboard.press("End")
        check(active_label(quick) == "移出清单", f"End 未跳到末项: {active_label(quick)}")
        quick.keyboard.press("ArrowDown")
        check(active_label(quick) == "查看完整详情", "方向键未循环回首项")
        quick.keyboard.press("ArrowUp")
        check(active_label(quick) == "移出清单", "ArrowUp 未循环到末项")
        quick.keyboard.press("Home")
        check(active_label(quick) == "查看完整详情", "Home 未回到首项")
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('site-probe-host-button') && document.activeElement?.closest('[data-site-row]')?.getAttribute('data-site-row') === 'example.com'"
            ),
            "Esc 关闭气泡未回焦主机名按钮",
        )
        quick.wait_for_timeout(240)
        check(menu_of(quick).count() == 0, "Esc 回焦后不应重新触发气泡")

        quick.keyboard.press("ArrowDown")
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        check(active_label(quick) == "查看完整详情", "主机名 ArrowDown 应打开气泡并聚焦首项")
        quick.keyboard.press("Tab")
        wait_menu_detached(quick)
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('site-probe-host-button')"
            ),
            "菜单内 Tab 未回焦主机名按钮",
        )
        quick.wait_for_timeout(240)
        check(menu_of(quick).count() == 0, "Tab 回焦后不应重新触发气泡")
        quick.keyboard.press("ArrowUp")
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        check(active_label(quick) == "移出清单", f"主机名 ArrowUp 应聚焦末项: {active_label(quick)}")
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)

        # ⋯ 按钮：悬停不自动展开；点击切换；键盘 Enter/ArrowUp 打开并管理焦点。
        quick.mouse.move(8, 8)
        quick.evaluate("() => document.activeElement instanceof HTMLElement && document.activeElement.blur()")
        example_trigger.hover()
        quick.wait_for_timeout(240)
        check(menu_of(quick).count() == 0, "⋯ 按钮悬停不应自动展开气泡")
        example_trigger.click()
        bubble = menu_of(quick)
        bubble.wait_for(state="visible", timeout=5_000)
        check(
            example_trigger.get_attribute("aria-expanded") == "true"
            and example_trigger.get_attribute("aria-controls") == "site-probe-row-quick-menu",
            "⋯ 按钮展开态/关联 id 未同步",
        )
        assert_menu_actions(bubble, "example.com", "bubble")
        example_trigger.click()
        wait_menu_detached(quick)
        check(
            example_trigger.get_attribute("aria-expanded") == "false",
            "再次点击 ⋯ 应关闭气泡",
        )

        example_trigger.focus()
        quick.keyboard.press("Enter")
        bubble = menu_of(quick)
        bubble.wait_for(state="visible", timeout=5_000)
        check(active_label(quick) == "查看完整详情", "⋯ Enter 应打开气泡并聚焦首项")
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        check(
            quick.evaluate(
                "document.activeElement?.getAttribute('data-site-quick-trigger') === 'example.com'"
            ),
            "⋯ 气泡 Esc 未回焦触发按钮",
        )
        quick.wait_for_timeout(220)
        check(menu_of(quick).count() == 0, "⋯ 回焦后不应重新展开气泡")
        quick.keyboard.press("ArrowUp")
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        check(active_label(quick) == "移出清单", f"⋯ ArrowUp 应聚焦末项: {active_label(quick)}")
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)

        # ---- AC-04 桌面、横滚与窄屏定位 ----
        quick.set_viewport_size({"width": 820, "height": 900})
        wait_for_layout(quick)
        check(
            quick.locator(".site-probe-table").count() == 1
            and quick.locator(".site-probe-card").count() == 0,
            "820 宽度未保持表格视图，无法验证横滚气泡",
        )
        quick.evaluate(
            """() => {
              const wrap = document.querySelector('.site-probe-table-wrap');
              wrap.scrollLeft = wrap.scrollWidth;
            }"""
        )
        wait_for_layout(quick)
        scrolled = quick.evaluate(
            "document.querySelector('.site-probe-table-wrap').scrollLeft"
        )
        check(scrolled > 0, f"820 宽度下表容器未产生横滚: {scrolled}")
        example_trigger.click()
        bubble = menu_of(quick)
        bubble.wait_for(state="visible", timeout=5_000)
        check(
            bubble.get_attribute("data-placement") == "left",
            f"横滚后靠右的 ⋯ 气泡应翻到左侧: {bubble.get_attribute('data-placement')}",
        )
        check(
            bubble.evaluate(
                "(el) => el.parentElement === document.body && !el.closest('.site-probe-table-wrap')"
            ),
            "横滚表格中的气泡应 portal 到 body 而非被表格容器裁剪",
        )
        scroll_box = bubble.bounding_box()
        check(
            scroll_box["x"] >= 0
            and scroll_box["y"] >= 0
            and scroll_box["x"] + scroll_box["width"] <= 820 + 1
            and scroll_box["y"] + scroll_box["height"] <= 900 + 1,
            f"横滚后气泡越出视口: {scroll_box}",
        )
        check(
            quick.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            <= 1,
            "820 宽度气泡打开后出现页面横向溢出",
        )
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        quick.evaluate(
            "() => { const wrap = document.querySelector('.site-probe-table-wrap'); if (wrap) wrap.scrollLeft = 0; }"
        )
        quick.wait_for_timeout(80)
        quick.set_viewport_size({"width": 1440, "height": 1000})
        wait_for_layout(quick)

        # ---- AC-05 右键上下文菜单、键盘入口、排除交互目标与互斥 ----
        quick.evaluate(
            """() => {
              window.__siteCtxPrevented = null;
              window.__siteCtxPoint = null;
              window.addEventListener('contextmenu', (event) => {
                window.__siteCtxPrevented = event.defaultPrevented;
                window.__siteCtxPoint = { x: event.clientX, y: event.clientY };
              });
            }"""
        )
        example_row = quick.locator('[data-site-row="example.com"]')
        status_cell = example_row.locator("td").nth(2)
        status_cell.scroll_into_view_if_needed()
        wait_for_layout(quick)
        before_ctx_layout = layout_snapshot(quick, "example.com")
        quick.evaluate("window.__siteCtxPrevented = null; window.__siteCtxPoint = null")
        status_cell.click(button="right")
        context = menu_of(quick)
        context.wait_for(state="visible", timeout=5_000)
        wait_for_animations(quick, "[data-row-action-menu]")
        assert_menu_actions(context, "example.com", "context")
        check(
            "example.com" in context.locator(".row-action-target").inner_text(),
            "右键菜单缺少对象标识",
        )
        check(
            context.locator(".row-action-arrow").count() == 0,
            "右键菜单不应带箭头",
        )
        check(
            quick.evaluate("window.__siteCtxPrevented") is True,
            "站点自定义右键菜单未阻止原生菜单",
        )
        check(
            example_row.locator(".check-cell input").is_checked() is False,
            "右键菜单不应改变勾选状态",
        )
        check(
            example_row.get_attribute("data-active") is None
            and quick.locator(".side-summary-drawer").count() == 0,
            "右键菜单不应打开摘要抽屉",
        )
        context_box = context.bounding_box()
        context_handle = context.element_handle()
        check(
            quick.evaluate("(el) => getComputedStyle(el).position", context_handle)
            == "fixed"
            and quick.evaluate(
                "(el) => el.parentElement === document.body", context_handle
            ),
            "右键菜单应为 portal 到 body 的 fixed 浮层",
        )
        check(
            abs(context_box["width"] - 248) <= 1,
            f"右键菜单宽度应为 248px: {context_box}",
        )
        context_point = quick.evaluate("window.__siteCtxPoint")
        check(
            abs(context_box["x"] - context_point["x"]) <= 3
            and abs(context_box["y"] - context_point["y"]) <= 4,
            f"右键菜单未在指针位置打开: {context_box} vs {context_point}",
        )
        check(
            context_box["x"] >= 0
            and context_box["y"] >= 0
            and context_box["x"] + context_box["width"] <= 1440 + 1
            and context_box["y"] + context_box["height"] <= 1000 + 1,
            f"右键菜单越出视口: {context_box}",
        )
        assert_same_layout(
            before_ctx_layout,
            layout_snapshot(quick, "example.com"),
            "右键打开菜单",
        )
        quick.screenshot(
            path=os.path.join(shots, "site_probes_row_context_menu_1440.png")
        )
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        check(
            quick.evaluate(
                "document.activeElement?.getAttribute('data-site-row') === 'example.com'"
            ),
            "右键菜单 Esc 未回焦触发行",
        )
        quick.wait_for_timeout(220)
        check(menu_of(quick).count() == 0, "右键菜单 Esc 回焦后不应重新展开气泡")

        # 交互目标/文本选区/空白区域保留原生菜单且不打开自定义菜单（使用可取消的 contextmenu 事件避免悬停气泡干扰）。
        hit_matrix = [
            ('.site-probe-host-button', "右键主机名按钮应保留原生菜单"),
            ('.row-quick-trigger', "右键 ⋯ 按钮应保留原生菜单"),
            ('.check-cell input', "右键勾选框应保留原生菜单"),
        ]
        quick.mouse.move(8, 8)
        quick.wait_for_timeout(200)
        for selector, label in hit_matrix:
            result = quick.evaluate(
                """(selector) => {
                  window.__siteCtxPrevented = null;
                  const el = document.querySelector(`[data-site-row="example.com"] ${selector}`);
                  const rect = el?.getBoundingClientRect();
                  if (!el || !rect) return { error: 'missing' };
                  el.dispatchEvent(new MouseEvent('contextmenu', {
                    bubbles: true,
                    cancelable: true,
                    clientX: rect.left + rect.width / 2,
                    clientY: rect.top + rect.height / 2,
                  }));
                  return {
                    prevented: window.__siteCtxPrevented,
                    contexts: document.querySelectorAll('[data-row-action-menu][data-variant="context"]').length,
                  };
                }""",
                selector,
            )
            check(
                result.get("error") is None
                and result["prevented"] is False
                and result["contexts"] == 0,
                f"{label}: {result}",
            )
        quick.evaluate(
            """() => {
              window.__siteCtxPrevented = null;
              const el = document.querySelector('[data-site-row="example.com"] .site-probe-host-button');
              const range = document.createRange();
              range.selectNodeContents(el);
              const selection = window.getSelection();
              selection.removeAllRanges();
              selection.addRange(range);
              document.querySelector('[data-site-row="example.com"] td')?.dispatchEvent(
                new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 420, clientY: 320 })
              );
            }"""
        )
        quick.wait_for_timeout(120)
        check(
            menu_of(quick).count() == 0
            and quick.evaluate("window.__siteCtxPrevented") is not True,
            "存在文本选区时右键不应打开自定义菜单",
        )
        quick.evaluate("window.getSelection().removeAllRanges()")
        quick.evaluate(
            """() => {
              window.__siteCtxPrevented = null;
              document.querySelector('.site-probes-head')?.dispatchEvent(
                new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 420, clientY: 120 })
              );
            }"""
        )
        quick.wait_for_timeout(120)
        check(
            menu_of(quick).count() == 0
            and quick.evaluate("window.__siteCtxPrevented") is not True,
            "空白区域右键不应打开自定义菜单",
        )

        # 气泡与右键菜单互斥；打开右键菜单替换气泡。
        example_host.hover()
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        status_cell.click(button="right")
        context = menu_of(quick)
        context.wait_for(state="visible", timeout=5_000)
        check(
            menu_of(quick).count() == 1
            and context.get_attribute("data-variant") == "context",
            "右键菜单应替换已打开气泡且保持互斥",
        )
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)

        # 键盘 ContextMenu / Shift+F10，方向键与 Tab 回焦。
        example_host.focus()
        quick.keyboard.press("Shift+F10")
        context = menu_of(quick)
        context.wait_for(state="visible", timeout=5_000)
        assert_menu_actions(context, "example.com", "context")
        check(
            active_label(quick) == "查看完整详情",
            f"Shift+F10 未聚焦首个可用动作: {active_label(quick)}",
        )
        quick.keyboard.press("ArrowDown")
        check(active_label(quick) == "立即拨测", "右键菜单 ArrowDown 未移动到立即拨测")
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('site-probe-host-button') && document.activeElement?.closest('[data-site-row]')?.getAttribute('data-site-row') === 'example.com'"
            ),
            "右键菜单 Esc 未回焦键盘触发控件",
        )
        quick.wait_for_timeout(220)
        check(menu_of(quick).count() == 0, "右键菜单 Esc 回焦后不应重新展开气泡")

        check_checkbox.focus()
        quick.keyboard.press("ContextMenu")
        context = menu_of(quick)
        context.wait_for(state="visible", timeout=5_000)
        check(
            active_label(quick) == "查看完整详情",
            "ContextMenu 键未聚焦首个可用动作",
        )
        quick.keyboard.press("Tab")
        wait_menu_detached(quick)
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('check-cell') === false"
                " && document.activeElement?.closest?.('[data-site-row]')?.getAttribute('data-site-row') === 'example.com'"
                " && document.activeElement?.type === 'checkbox'"
            ),
            "右键菜单 Tab 未回焦触发行内控件",
        )

        # 滚动关闭右键菜单。
        status_cell.click(button="right")
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        quick.evaluate(
            """() => {
              const wrap = document.querySelector('.site-probe-table-wrap');
              if (wrap) wrap.scrollLeft = Math.max(1, wrap.scrollLeft + 40);
            }"""
        )
        wait_menu_detached(quick)
        quick.evaluate(
            """() => {
              const wrap = document.querySelector('.site-probe-table-wrap');
              if (wrap) wrap.scrollLeft = 0;
            }"""
        )
        wait_for_layout(quick)

        # ---- AC-06 动作通过快捷菜单执行：详情/移除/选择动作后关闭并回焦 ----
        example_trigger.click()
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        menu_of(quick).locator('[data-row-action="detail"]').click()
        quick.wait_for_selector(".site-probe-detail-modal", timeout=10_000)
        wait_menu_detached(quick)
        detail_modal = quick.locator(".site-probe-detail-modal")
        check(
            "生效测量条件" in detail_modal.inner_text(),
            "站点快捷菜单查看完整详情未打开详情弹窗",
        )
        detail_modal.locator("header button[aria-label='关闭']").click()
        quick.wait_for_selector(
            ".site-probe-detail-modal", state="detached", timeout=5_000
        )
        quick.wait_for_function(
            "document.activeElement?.getAttribute('data-site-quick-trigger') === 'example.com'",
            timeout=5_000,
        )
        quick.wait_for_timeout(220)
        check(menu_of(quick).count() == 0, "详情弹窗关闭回焦后不应重新展开气泡")

        example_trigger.click()
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        menu_of(quick).locator('[data-row-action="remove"]').click()
        remove_modal = quick.locator(".site-probe-remove-modal")
        remove_modal.wait_for(timeout=10_000)
        wait_menu_detached(quick)
        check(
            "轮次项快照" in remove_modal.inner_text(),
            "站点快捷菜单移出未打开确认弹窗",
        )
        remove_modal.get_by_role("button", name="取消", exact=True).click()
        quick.wait_for_selector(
            ".site-probe-remove-modal", state="detached", timeout=5_000
        )
        quick.wait_for_function(
            "document.activeElement?.getAttribute('data-site-quick-trigger') === 'example.com'",
            timeout=5_000,
        )
        check(
            quick.locator('[data-site-row="example.com"]').count() == 1,
            "取消移出后站点不应被删除",
        )

        # 主标识悬停气泡选择详情，弹窗关闭回焦主机名后不重开气泡。
        example_host.hover()
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        menu_of(quick).locator('[data-row-action="detail"]').click()
        quick.wait_for_selector(".site-probe-detail-modal", timeout=10_000)
        wait_menu_detached(quick)
        quick.keyboard.press("Escape")
        quick.wait_for_selector(
            ".site-probe-detail-modal", state="detached", timeout=5_000
        )
        wait_for_layout(quick)
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('site-probe-host-button') && document.activeElement?.closest('[data-site-row]')?.getAttribute('data-site-row') === 'example.com'"
            ),
            "主机名气泡进入详情后关闭未回焦主机名按钮",
        )
        quick.wait_for_timeout(260)
        check(
            menu_of(quick).count() == 0,
            "主机名气泡进入详情后程序化回焦不应重新展开气泡",
        )

        # 请求挂起时开始拨测处于进行中，快捷菜单禁用动作并显示原因。
        pending_page = new_page(1440)
        pending_page.goto(base + "/probes?tab=sites", wait_until="domcontentloaded")
        pending_page.wait_for_selector('[data-site-row="example.com"]', timeout=10_000)
        held_posts = []

        def hold_start_run(route):
            if route.request.method == "POST":
                held_posts.append(route)
                return
            route.fallback()

        pending_page.route(
            re.compile(r"^.*/api/v1/site-probes/runs$"), hold_start_run
        )
        trigger_for(pending_page, "example.com").click()
        menu_of(pending_page).wait_for(state="visible", timeout=5_000)
        menu_of(pending_page).locator('[data-row-action="run"]').click()
        deadline = time.time() + 5
        while time.time() < deadline and not held_posts:
            pending_page.wait_for_timeout(50)
        check(bool(held_posts), "开始拨测请求未被测试拦截挂起")
        trigger_for(pending_page, "shop.example.net").click()
        pending_menu = menu_of(pending_page)
        pending_menu.wait_for(state="visible", timeout=5_000)
        pending_run = pending_menu.locator('[data-row-action="run"]')
        pending_remove = pending_menu.locator('[data-row-action="remove"]')
        check(
            pending_run.is_disabled()
            and pending_remove.is_disabled()
            and "启动中" in pending_run.inner_text()
            and "启动中" in pending_remove.inner_text(),
            "启动拨测请求挂起时快捷菜单未禁用并说明原因",
        )
        pending_page.keyboard.press("Escape")
        wait_menu_detached(pending_page)
        for held_route in held_posts:
            try:
                held_route.abort()
            except Exception:
                pass
        pending_page.close()
        pending_page = None

        # ---- AC-07 卡片视图、深色与减少动效 ----
        quick.get_by_role("button", name="卡片视图", exact=True).click()
        quick.wait_for_selector(".site-probe-cards .zone-card", timeout=5_000)
        wait_for_layout(quick)
        card_state = quick.evaluate(
            """() => {
              const card = document.querySelector('[data-site-card="example.com"]');
              if (!card) return { error: 'missing-card' };
              const head = card.querySelector('.zone-card-head');
              return {
                triggers: card.querySelectorAll('.row-quick-trigger').length,
                headTriggers: head ? head.querySelectorAll('.row-quick-trigger').length : 0,
                legacy: card.querySelectorAll('.site-probe-actions, .table-action').length,
                expand: card.querySelectorAll('.zone-card-expand').length,
                expandText: (card.querySelector('.zone-card-expand')?.textContent || '').trim(),
              };
            }"""
        )
        check(card_state.get("error") is None, f"卡片视图缺少示例卡片: {card_state}")
        check(
            card_state["triggers"] == 1 and card_state["headTriggers"] == 1,
            f"卡片头部应只有一个 ⋯ 入口: {card_state}",
        )
        check(
            card_state["legacy"] == 0,
            f"卡片仍保留底部横排动作行: {card_state}",
        )
        check(
            card_state["expand"] == 1
            and "更多字段与操作" in card_state["expandText"],
            f"简洁卡片缺少“更多字段与操作”: {card_state}",
        )
        card_host = host_button_for(quick, "example.com")
        card_trigger = trigger_for(quick, "example.com")
        card_host.hover()
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        assert_menu_actions(menu_of(quick), "example.com", "bubble")
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        item_for(quick, "example.com").locator(".zones-card-fields dd").first.click(
            button="right"
        )
        card_context = menu_of(quick)
        card_context.wait_for(state="visible", timeout=5_000)
        assert_menu_actions(card_context, "example.com", "context")
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        card_host.click()
        drawer = quick.locator(".side-summary-drawer")
        drawer.wait_for(state="visible", timeout=5_000)
        wait_for_animations(quick, ".side-summary-drawer")
        summary_keys = drawer.locator("[data-summary-action]").evaluate_all(
            "(els) => els.map((el) => el.getAttribute('data-summary-action'))"
        )
        check(summary_keys == EXPECTED_KEYS, f"卡片摘要动作顺序与行菜单不一致: {summary_keys}")
        quick.keyboard.press("Escape")
        drawer.wait_for(state="detached", timeout=5_000)
        wait_for_layout(quick)
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('site-probe-host-button') && document.activeElement?.closest('[data-site-card]')?.getAttribute('data-site-card') === 'example.com'"
            ),
            "卡片摘要关闭后未回焦卡片主机名按钮",
        )
        quick.wait_for_timeout(260)
        check(menu_of(quick).count() == 0, "卡片摘要回焦后不应重新展开气泡")

        quick.evaluate(
            "document.documentElement.setAttribute('data-theme', 'dark')"
        )
        quick.mouse.move(8, 8)
        card_host.hover()
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        dark_bg = menu_of(quick).evaluate(
            "(el) => getComputedStyle(el).backgroundColor"
        )
        check(
            dark_bg not in {"rgb(255, 255, 255)", "rgba(255, 255, 255, 1)"},
            f"深色主题气泡背景仍为浅色: {dark_bg}",
        )
        wait_for_animations(quick, "[data-row-action-menu]")
        quick.screenshot(
            path=os.path.join(shots, "site_probes_row_quick_dark_1440.png")
        )
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        quick.evaluate("document.documentElement.removeAttribute('data-theme')")
        quick.emulate_media(reduced_motion="reduce")
        card_trigger.click()
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        check(
            menu_of(quick).evaluate("(el) => getComputedStyle(el).animationName")
            == "none",
            "减少动效下站点气泡不应播放动画",
        )
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        quick.emulate_media(reduced_motion="no-preference")

        # ---- AC-08 390 / 320 卡片视图：⋯ 入口、上下回退、无横向溢出 ----
        mobile = new_page(390, 900)
        mobile.goto(base + "/probes?tab=sites", wait_until="domcontentloaded")
        mobile.wait_for_selector(".site-probe-overview", timeout=10_000)
        mobile.wait_for_selector('.site-probe-cards .zone-card', timeout=10_000)
        wait_for_layout(mobile)
        check(
            mobile.locator(".site-probe-table").count() == 0
            and mobile.locator(".site-probe-cards .zone-card").count() == 6,
            "390 默认应为卡片视图且只挂载卡片 DOM",
        )
        check(
            mobile.locator(
                '[data-site-card="example.com"] .zone-card-head .row-quick-trigger'
            ).count()
            == 1,
            "390 卡片头部缺少 ⋯ 入口",
        )
        mobile.locator(
            '[data-site-card="example.com"] .row-quick-trigger'
        ).click()
        mobile_menu = menu_of(mobile)
        mobile_menu.wait_for(state="visible", timeout=5_000)
        placement_390 = mobile_menu.get_attribute("data-placement")
        check(
            placement_390 in {"above", "below"},
            f"390 窄屏气泡应回退上下方: {placement_390}",
        )
        box_390 = mobile_menu.bounding_box()
        check(
            box_390["x"] >= 0
            and box_390["y"] >= 56
            and box_390["x"] + box_390["width"] <= 390 + 1
            and box_390["y"] + box_390["height"] <= 900 + 1,
            f"390 气泡未完整位于视口内: {box_390}",
        )
        check(
            mobile.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            <= 1,
            "390 气泡打开后出现页面横向溢出",
        )
        wait_for_animations(mobile, "[data-row-action-menu]")
        mobile.screenshot(
            path=os.path.join(shots, "site_probes_row_quick_card_390.png")
        )
        mobile.keyboard.press("Escape")
        wait_menu_detached(mobile)

        mobile.set_viewport_size({"width": 320, "height": 720})
        wait_for_layout(mobile)
        mobile.locator(
            '[data-site-card="example.com"] .row-quick-trigger'
        ).click()
        mobile_menu = menu_of(mobile)
        mobile_menu.wait_for(state="visible", timeout=5_000)
        placement_320 = mobile_menu.get_attribute("data-placement")
        check(
            placement_320 in {"above", "below"},
            f"320 窄屏气泡应回退上下方: {placement_320}",
        )
        box_320 = mobile_menu.bounding_box()
        check(
            box_320["x"] >= 0
            and box_320["y"] >= 56
            and box_320["x"] + box_320["width"] <= 320 + 1
            and box_320["y"] + box_320["height"] <= 720 + 1,
            f"320 气泡未完整位于视口内: {box_320}",
        )
        check(
            mobile.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            <= 1,
            "320 气泡打开后出现页面横向溢出",
        )
        mobile.keyboard.press("Escape")
        wait_menu_detached(mobile)
    finally:
        if pending_page is not None:
            pending_page.close()
        if mobile is not None:
            mobile.close()
        quick.close()
