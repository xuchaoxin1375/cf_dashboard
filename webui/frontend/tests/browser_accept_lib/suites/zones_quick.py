# -*- coding: utf-8 -*-
"""域名列表行快捷操作气泡、单 ⋯ 操作列与右键上下文菜单验收。"""

from __future__ import annotations

import os


def run_quick_actions_checks(ctx, new_page) -> None:
    base = ctx.base
    shots = ctx.shots
    ZONES = ctx.ZONES
    activation_requests = ctx.activation_requests
    wait_for_layout = ctx.wait_for_layout
    wait_for_animations = ctx.wait_for_animations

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

    def trigger_for(page, zone_name: str):
        return page.locator(
            f'[data-zone-row="{zone_name}"] .row-quick-trigger, '
            f'[data-zone-card="{zone_name}"] .row-quick-trigger'
        ).first

    def active_label(page) -> str:
        return page.evaluate(
            """() => {
              const item = document.activeElement?.closest?.('[role="menuitem"]');
              return (item?.querySelector('.row-action-label')?.textContent || '').trim();
            }"""
        )

    def wait_toast(page, text: str) -> None:
        page.wait_for_function(
            "(text) => [...document.querySelectorAll('.toast')].some((el) => (el.textContent || '').includes(text))",
            arg=text,
            timeout=5_000,
        )

    def clipboard_text(page) -> str:
        return page.evaluate("navigator.clipboard.readText()").replace("\r\n", "\n")

    def layout_snapshot(page, zone_name: str) -> dict:
        return page.evaluate(
            """(zone) => {
              const row = document.querySelector(`[data-zone-row="${zone}"]`);
              const wrap = document.querySelector('.zones-table-wrap');
              const table = document.querySelector('.zones-table');
              if (!row || !wrap || !table) return { error: 'missing' };
              const check = row.querySelector('.check-cell input');
              const cells = [...row.children].map((td) => td.getBoundingClientRect().width);
              return {
                rowHeight: row.getBoundingClientRect().height,
                tableWidth: table.getBoundingClientRect().width,
                scrollLeft: wrap.scrollLeft,
                scrollTop: wrap.scrollTop,
                checked: check ? check.checked : null,
                cells,
              };
            }""",
            zone_name,
        )

    def assert_same_layout(before: dict, after: dict, label: str) -> None:
        check(
            before.get("error") is None and after.get("error") is None,
            f"{label} 缺少表格布局取样: {before} / {after}",
        )
        check(
            abs(before["rowHeight"] - after["rowHeight"]) <= 0.5,
            f"{label} 行高变化: {before['rowHeight']} -> {after['rowHeight']}",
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
        check(
            before["checked"] == after["checked"],
            f"{label} 勾选状态变化",
        )
        check(
            len(before["cells"]) == len(after["cells"])
            and all(
                abs(a - b) <= 0.5
                for a, b in zip(before["cells"], after["cells"])
            ),
            f"{label} 列宽变化: {before['cells']} -> {after['cells']}",
        )

    added_bare = False
    if not any(item.get("name") == "bare.example.org" for item in ZONES["items"]):
        ZONES["items"].append(
            {
                "name": "bare.example.org",
                "status": "pending",
                "id": "",
                "name_servers": [],
            }
        )
        ZONES["total"] = len(ZONES["items"])
        added_bare = True

    quick = new_page(1440)
    quick.context.grant_permissions(["clipboard-read", "clipboard-write"])
    mobile = None
    try:
        quick.goto(base + "/zones", wait_until="domcontentloaded")
        quick.wait_for_selector("[data-zones-page]", timeout=10_000)
        quick.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 4",
            timeout=10_000,
        )
        wait_for_layout(quick)

        # ---- AC-01 操作列收窄为 76px 与单 ⋯ 按钮 ----
        col = quick.evaluate(
            """() => {
              const table = document.querySelector('.zones-table');
              const th = table.querySelector('thead .sticky-action');
              const rows = [...table.querySelectorAll('tbody tr')];
              const first = rows[0];
              const cell = first.querySelector('.sticky-action');
              const btn = first.querySelector('.row-quick-trigger');
              const btnRect = btn ? btn.getBoundingClientRect() : null;
              return {
                headerText: (th.textContent || '').trim(),
                headerWidth: th.getBoundingClientRect().width,
                cellWidth: cell.getBoundingClientRect().width,
                headerPosition: getComputedStyle(th).position,
                cellPosition: getComputedStyle(cell).position,
                legacyCount: table.querySelectorAll('.zone-actions, .table-action').length,
                perRowTriggers: rows.map((tr) => tr.querySelectorAll('.row-quick-trigger').length),
                rowHeights: rows.map((tr) => tr.getBoundingClientRect().height),
                buttonWidth: btnRect ? btnRect.width : 0,
                buttonHeight: btnRect ? btnRect.height : 0,
              };
            }"""
        )
        check(col["headerText"] == "操作", f"操作列表头应为‘操作’: {col}")
        check(abs(col["headerWidth"] - 76) <= 1.5, f"操作列表头宽应为 76px: {col}")
        check(abs(col["cellWidth"] - 76) <= 1.5, f"操作列单元格宽应为 76px: {col}")
        check(
            col["headerPosition"] == "sticky" and col["cellPosition"] == "sticky",
            f"操作列未粘右: {col}",
        )
        check(col["legacyCount"] == 0, f"域名表仍存在横排文字行操作: {col}")
        check(
            all(count == 1 for count in col["perRowTriggers"]),
            f"每行应仅有单个 ⋯ 按钮: {col['perRowTriggers']}",
        )
        check(
            all(abs(h - 44) <= 1.5 for h in col["rowHeights"]),
            f"行高应保持 44px: {col['rowHeights']}",
        )
        check(
            abs(col["buttonWidth"] - 32) <= 1
            and abs(col["buttonHeight"] - 32) <= 1,
            f"⋯ 按钮应为 32px: {col}",
        )

        example_trigger = trigger_for(quick, "example.com")
        check(
            example_trigger.get_attribute("aria-label") == "操作 example.com",
            f"⋯ 按钮可访问名异常: {example_trigger.get_attribute('aria-label')}",
        )
        check(
            example_trigger.get_attribute("title") == "操作",
            "⋯ 按钮缺少 title=操作",
        )
        check(
            example_trigger.get_attribute("aria-haspopup") == "menu",
            "⋯ 按钮缺少 aria-haspopup=menu",
        )
        check(
            example_trigger.get_attribute("aria-expanded") == "false",
            "⋯ 关闭时 aria-expanded 应为 false",
        )
        check(
            example_trigger.get_attribute("aria-controls") is None,
            "⋯ 关闭时不应保留 aria-controls",
        )

        before_button_layout = layout_snapshot(quick, "example.com")
        example_trigger.hover()
        quick.wait_for_timeout(260)
        check(menu_of(quick).count() == 0, "⋯ 按钮悬停不应自动展开气泡")
        example_trigger.click()
        bubble = menu_of(quick)
        bubble.wait_for(state="visible", timeout=5_000)
        check(bubble.get_attribute("role") == "menu", "气泡 role 应为 menu")
        check(
            bubble.get_attribute("data-variant") == "bubble",
            "气泡 data-variant 应为 bubble",
        )
        check(
            bubble.get_attribute("id") == "zone-row-quick-menu",
            "气泡 id 异常",
        )
        check(
            bubble.get_attribute("aria-label") == "快捷操作 example.com",
            f"气泡可访问名异常: {bubble.get_attribute('aria-label')}",
        )
        check(
            example_trigger.get_attribute("aria-expanded") == "true",
            "⋯ 展开时 aria-expanded 应为 true",
        )
        check(
            example_trigger.get_attribute("aria-controls") == "zone-row-quick-menu",
            "⋯ 展开时缺少 aria-controls",
        )
        check(
            bubble.get_attribute("data-placement") == "left",
            f"右侧边缘的 ⋯ 气泡应翻到左侧: {bubble.get_attribute('data-placement')}",
        )
        check(
            [
                t.strip()
                for t in bubble.locator(".row-action-label").all_inner_texts()
            ]
            == ["详情", "邮箱", "复制域名", "复制 NS", "复制 Zone ID"],
            "已激活域名动作顺序或集合异常",
        )
        check(
            quick.locator('[data-zone-row="example.com"]').get_attribute(
                "data-quick-open"
            )
            == "true",
            "气泡打开时对应行未高亮",
        )
        check(
            quick.locator(".row-action-separator").count() == 1,
            "气泡只应在提示行与动作列表之间保留一条分隔线",
        )
        assert_same_layout(
            before_button_layout,
            layout_snapshot(quick, "example.com"),
            "点击 ⋯ 打开气泡",
        )
        example_trigger.click()
        wait_menu_detached(quick)
        check(
            example_trigger.get_attribute("aria-expanded") == "false",
            "再次点击 ⋯ 未关闭气泡",
        )

        # ---- AC-02/AC-03 悬停/聚焦打开、结构、定位、宽限与关闭 ----
        example_name = quick.locator(
            '[data-zone-row="example.com"] .zone-name-button'
        )
        before_hover_layout = layout_snapshot(quick, "example.com")
        example_name.hover()
        quick.wait_for_timeout(40)
        check(menu_of(quick).count() == 0, "悬停不足 150ms 不应立即打开气泡")
        bubble = menu_of(quick)
        bubble.wait_for(state="visible", timeout=5_000)
        check(
            bubble.get_attribute("data-placement") == "right",
            f"主标识右侧有空间时气泡应放右侧: {bubble.get_attribute('data-placement')}",
        )
        check(
            bubble.locator(".row-action-arrow").count() == 1,
            "气泡缺少指向触发元素的箭头",
        )
        bubble_class = bubble.get_attribute("class") or ""
        check(
            "row-action-menu--bubble" in bubble_class
            and "popover-panel" in bubble_class,
            "气泡未复用共享锚定气泡外壳类",
        )
        described_by = bubble.get_attribute("aria-describedby") or ""
        header_text = quick.evaluate(
            "(id) => (document.getElementById(id)?.textContent || '').trim()",
            described_by,
        )
        check("点击域名打开摘要" in header_text, f"气泡提示行异常: {header_text}")
        check(
            bubble.evaluate("(el) => el.parentElement === document.body"),
            "气泡未 portal 到 body",
        )
        menu_box = bubble.bounding_box()
        name_box = example_name.bounding_box()
        check(
            abs(menu_box["width"] - 248) <= 1,
            f"气泡宽度应为 248px: {menu_box}",
        )
        check(
            abs(menu_box["x"] - (name_box["x"] + name_box["width"] + 12)) <= 2,
            f"气泡应距触发元素右侧 12px: {menu_box} vs {name_box}",
        )
        item_height = bubble.locator('[data-row-action="detail"]').bounding_box()[
            "height"
        ]
        check(abs(item_height - 36) <= 1, f"气泡动作行高应为 36px: {item_height}")
        arrow_box = bubble.locator(".row-action-arrow").bounding_box()
        check(
            arrow_box is not None
            and abs(
                (arrow_box["y"] + arrow_box["height"] / 2)
                - (name_box["y"] + name_box["height"] / 2)
            )
            <= 3,
            f"气泡箭头未指向触发元素中心: {arrow_box} vs {name_box}",
        )
        check(
            quick.evaluate(
                "document.activeElement && document.activeElement.matches('.popover-panel')"
            )
            is False,
            "悬停打开气泡不应把焦点移入气泡",
        )
        check(
            example_name.get_attribute("aria-haspopup") == "dialog",
            "域名按钮主操作仍应保持 dialog 语义",
        )
        assert_same_layout(
            before_hover_layout,
            layout_snapshot(quick, "example.com"),
            "悬停打开气泡",
        )
        wait_for_animations(quick, "[data-row-action-menu]")
        quick.screenshot(
            path=os.path.join(shots, "zones_row_quick_bubble_1440.png")
        )

        # 宽限期跨间隙移入气泡保持打开，移出后关闭。
        quick.mouse.move(8, 8)
        quick.mouse.move(menu_box["x"] + 40, menu_box["y"] + 40)
        quick.wait_for_timeout(260)
        check(bubble.is_visible(), "宽限期内移入气泡应保持打开")
        quick.mouse.move(8, 8)
        quick.wait_for_timeout(340)
        wait_menu_detached(quick)

        # 点击域名打开摘要时关闭气泡；摘要关闭回焦后不重新触发展开。
        example_name.hover()
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        example_name.click()
        quick.locator(".side-summary-drawer").wait_for(state="visible", timeout=5_000)
        wait_menu_detached(quick)
        quick.keyboard.press("Escape")
        quick.locator(".side-summary-drawer").wait_for(
            state="detached", timeout=5_000
        )
        wait_for_layout(quick)
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('zone-name-button') && document.activeElement?.closest('[data-zone-row]')?.getAttribute('data-zone-row') === 'example.com'"
            ),
            "摘要关闭后焦点未回到域名名称按钮",
        )
        quick.wait_for_timeout(260)
        check(menu_of(quick).count() == 0, "摘要关闭回焦后不应重新触发气泡")

        # 已有模态 dialog[open] 时不弹出气泡。
        quick.evaluate(
            """() => {
              const dialog = document.createElement('dialog');
              dialog.id = 'quick-modal-probe';
              dialog.open = true;
              dialog.style.cssText = 'position:fixed;left:8px;top:8px;width:4px;height:4px;padding:0;border:0;';
              document.body.appendChild(dialog);
            }"""
        )
        example_name.hover()
        quick.wait_for_timeout(240)
        check(menu_of(quick).count() == 0, "存在 dialog[open] 时不应弹出气泡")
        quick.evaluate("() => document.getElementById('quick-modal-probe')?.remove()")
        quick.mouse.move(8, 8)

        # 键盘聚焦主标识打开、方向键进菜单、跳过禁用项、Esc/Tab 回焦且不重开。
        bare_checkbox = quick.locator(
            '[data-zone-row="bare.example.org"] .check-cell input'
        )
        bare_checkbox.focus()
        quick.keyboard.press("Tab")
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('zone-name-button') && document.activeElement?.closest('[data-zone-row]')?.getAttribute('data-zone-row') === 'bare.example.org'"
            ),
            "Tab 未聚焦到 bare 域名按钮",
        )
        bubble = menu_of(quick)
        bubble.wait_for(state="visible", timeout=5_000)
        labels = [
            t.strip() for t in bubble.locator(".row-action-label").all_inner_texts()
        ]
        check(
            labels
            == ["详情", "邮箱", "复制域名", "复制 NS", "复制 Zone ID", "催激活"],
            f"待激活域名动作集合异常: {labels}",
        )
        disabled_items = bubble.locator(".row-action-item:disabled")
        check(
            disabled_items.count() == 2,
            f"禁用动作数量异常: {disabled_items.count()}",
        )
        disabled_text = " ".join(
            t.strip() for t in disabled_items.all_inner_texts()
        )
        check(
            "无 NS 信息" in disabled_text and "缺少 Zone ID" in disabled_text,
            f"禁用项未显示原因: {disabled_text}",
        )
        quick.keyboard.press("ArrowDown")
        check(active_label(quick) == "详情", f"方向键未进入首项: {active_label(quick)}")
        quick.keyboard.press("ArrowDown")
        check(active_label(quick) == "邮箱", "ArrowDown 未移动到邮箱")
        quick.keyboard.press("End")
        check(
            active_label(quick) == "催激活",
            f"End 未跳到末项可用动作: {active_label(quick)}",
        )
        quick.keyboard.press("ArrowDown")
        check(active_label(quick) == "详情", "ArrowDown 未循环回首项")
        quick.keyboard.press("ArrowUp")
        check(active_label(quick) == "催激活", "ArrowUp 未循环到末项可用动作")
        quick.keyboard.press("Home")
        check(active_label(quick) == "详情", "Home 未回到首项")
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('zone-name-button') && document.activeElement?.closest('[data-zone-row]')?.getAttribute('data-zone-row') === 'bare.example.org'"
            ),
            "Esc 关闭气泡未回焦域名按钮",
        )
        quick.wait_for_timeout(240)
        check(menu_of(quick).count() == 0, "Esc 回焦后不应重新触发展开")

        quick.keyboard.press("ArrowDown")
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        check(
            active_label(quick) == "详情",
            "域名按钮 ArrowDown 应打开气泡并聚焦首项",
        )
        quick.keyboard.press("Tab")
        wait_menu_detached(quick)
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('zone-name-button')"
            ),
            "菜单内 Tab 未回焦触发元素",
        )
        quick.wait_for_timeout(240)
        check(menu_of(quick).count() == 0, "Tab 回焦后不应重新触发展开")
        quick.keyboard.press("ArrowUp")
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        check(
            active_label(quick) == "催激活",
            f"域名按钮 ArrowUp 应聚焦末项可用动作: {active_label(quick)}",
        )
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)

        # ⋯ 按钮键盘 Enter / ArrowUp 打开并管理焦点。
        example_trigger.focus()
        quick.keyboard.press("Enter")
        bubble = menu_of(quick)
        bubble.wait_for(state="visible", timeout=5_000)
        check(active_label(quick) == "详情", "⋯ Enter 应打开气泡并聚焦首项")
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        check(
            quick.evaluate(
                "document.activeElement?.getAttribute('data-zone-quick-trigger') === 'example.com'"
            ),
            "⋯ 气泡 Esc 未回焦触发按钮",
        )
        quick.wait_for_timeout(220)
        check(menu_of(quick).count() == 0, "⋯ 回焦后不应重新触发展开")
        quick.keyboard.press("ArrowUp")
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        check(
            active_label(quick) == "复制 Zone ID",
            f"⋯ ArrowUp 应聚焦末项: {active_label(quick)}",
        )
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)

        # ---- AC-05 复制动作与催激活 ----
        example_trigger.click()
        bubble = menu_of(quick)
        bubble.wait_for(state="visible", timeout=5_000)
        check(
            bubble.locator('[data-row-action="detail"]').get_attribute("href")
            == "/zones/t1/example.com",
            "详情动作链接异常",
        )
        check(
            bubble.locator('[data-row-action="email"]').get_attribute("href")
            == "/zones/t1/example.com",
            "邮箱动作链接异常",
        )
        check(
            bubble.locator('[data-open-zone-detail="example.com"]').count() == 1
            and bubble.locator('[data-open-zone-email="example.com"]').count() == 1,
            "菜单项未保留既有定位属性",
        )
        bubble.locator('[data-row-action="copy-domain"]').click()
        wait_menu_detached(quick)
        wait_toast(quick, "已复制域名 example.com")
        check(clipboard_text(quick) == "example.com", "复制域名剪贴板内容异常")
        check(
            quick.evaluate(
                "document.activeElement?.getAttribute('data-zone-quick-trigger') === 'example.com'"
            ),
            "选择复制域名后未回焦触发按钮",
        )

        example_trigger.click()
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        menu_of(quick).locator('[data-row-action="copy-ns"]').click()
        wait_menu_detached(quick)
        wait_toast(quick, "已复制 example.com 的 2 个 NS")
        check(
            clipboard_text(quick) == "ns1.example.com\nns2.example.com",
            f"复制 NS 内容异常: {clipboard_text(quick)!r}",
        )

        example_trigger.click()
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        menu_of(quick).locator('[data-row-action="copy-id"]').click()
        wait_menu_detached(quick)
        wait_toast(quick, "已复制 example.com 的 Zone ID")
        check(clipboard_text(quick).strip() == "z1", "复制 Zone ID 内容异常")

        ctx.activation_failures["remaining"] = 0
        activation_requests.clear()
        pending_trigger = trigger_for(quick, "pending.example.org")
        pending_trigger.click()
        bubble = menu_of(quick)
        bubble.wait_for(state="visible", timeout=5_000)
        bubble.locator('[data-row-action="activate"]').click()
        wait_menu_detached(quick)
        wait_toast(quick, "已请求催激活：pending.example.org")
        check(
            activation_requests == [{"account": "t1", "zone": "pending.example.org"}],
            f"气泡催激活请求异常: {activation_requests}",
        )

        # ---- AC-06/AC-07 右键上下文菜单 ----
        quick.evaluate(
            """() => {
              window.__ctxPrevented = null;
              window.addEventListener('contextmenu', (event) => {
                window.__ctxPrevented = event.defaultPrevented;
              });
            }"""
        )
        example_row = quick.locator('[data-zone-row="example.com"]')
        status_cell = example_row.locator("td").nth(2)
        cell_box = status_cell.bounding_box()
        pointer_x = cell_box["x"] + cell_box["width"] / 2
        pointer_y = cell_box["y"] + cell_box["height"] / 2
        quick.evaluate("window.__ctxPrevented = null")
        status_cell.click(button="right")
        context = menu_of(quick)
        context.wait_for(state="visible", timeout=5_000)
        check(
            context.get_attribute("data-variant") == "context",
            "右键菜单 variant 异常",
        )
        check(context.get_attribute("role") == "menu", "右键菜单 role 异常")
        check(
            context.get_attribute("aria-label") == "操作 example.com",
            f"右键菜单可访问名异常: {context.get_attribute('aria-label')}",
        )
        check(
            "example.com" in context.locator(".row-action-target").inner_text(),
            "右键菜单缺少对象标识",
        )
        check(
            context.locator(".row-action-arrow").count() == 0,
            "右键菜单不应带箭头",
        )
        check(
            [
                t.strip()
                for t in context.locator(".row-action-label").all_inner_texts()
            ]
            == ["详情", "邮箱", "复制域名", "复制 NS", "复制 Zone ID"],
            "右键菜单动作集与气泡不一致",
        )
        check(
            quick.evaluate("window.__ctxPrevented") is True,
            "自定义右键菜单未阻止原生菜单",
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
        check(
            abs(context_box["x"] - pointer_x) <= 3
            and abs(context_box["y"] - pointer_y) <= 4,
            f"右键菜单未在指针位置打开: {context_box} vs ({pointer_x}, {pointer_y})",
        )
        check(
            context_box["x"] >= 0
            and context_box["y"] >= 0
            and context_box["x"] + context_box["width"] <= 1440 + 1
            and context_box["y"] + context_box["height"] <= 1000 + 1,
            f"右键菜单越出视口: {context_box}",
        )
        wait_for_animations(quick, "[data-row-action-menu]")
        quick.screenshot(
            path=os.path.join(shots, "zones_row_context_menu_1440.png")
        )

        # 点外部关闭且不抢焦点。
        search_input = quick.get_by_label("过滤域名", exact=True)
        search_input.click()
        wait_menu_detached(quick)
        check(
            quick.evaluate(
                "document.activeElement?.getAttribute('aria-label') === '过滤域名'"
            ),
            "右键菜单点外关闭不应抢走实际点击目标焦点",
        )

        # 选择动作后关闭、执行并回焦当前行。
        quick.evaluate("window.__ctxPrevented = null")
        shop_row = quick.locator('[data-zone-row="shop.example.net"]')
        shop_row.locator("td").nth(2).click(button="right")
        context = menu_of(quick)
        context.wait_for(state="visible", timeout=5_000)
        context.locator('[data-row-action="copy-domain"]').click()
        wait_menu_detached(quick)
        wait_toast(quick, "已复制域名 shop.example.net")
        check(clipboard_text(quick) == "shop.example.net", "右键菜单复制域名内容异常")
        check(
            quick.evaluate(
                "document.activeElement?.closest?.('[data-zone-row]')?.getAttribute('data-zone-row') === 'shop.example.net'"
            ),
            "右键菜单选择动作后未回焦当前行",
        )

        # 交互目标、文本选区与空白区域保留浏览器原生菜单。
        quick.evaluate("window.__ctxPrevented = null")
        example_name.click(button="right")
        check(
            quick.evaluate("window.__ctxPrevented") is False
            and menu_of(quick).count() == 0,
            "右键域名按钮应保留原生菜单",
        )
        quick.evaluate("window.__ctxPrevented = null")
        example_row.locator(".check-cell input").click(button="right")
        check(
            quick.evaluate("window.__ctxPrevented") is False
            and menu_of(quick).count() == 0,
            "右键勾选框应保留原生菜单",
        )
        quick.evaluate(
            """() => {
              const el = document.querySelector('[data-zone-row="example.com"] .zone-id');
              const range = document.createRange();
              range.selectNodeContents(el);
              const selection = window.getSelection();
              selection.removeAllRanges();
              selection.addRange(range);
              window.__ctxPrevented = null;
              const rect = el.getBoundingClientRect();
              el.dispatchEvent(new MouseEvent('contextmenu', {
                bubbles: true,
                cancelable: true,
                clientX: rect.left + 2,
                clientY: rect.top + 2,
              }));
            }"""
        )
        check(
            quick.evaluate("window.__ctxPrevented") is False
            and menu_of(quick).count() == 0,
            "存在文本选区时右键应保留原生菜单",
        )
        quick.evaluate("window.getSelection().removeAllRanges()")
        quick.evaluate(
            """() => {
              const el = document.querySelector('.zones-overview');
              window.__ctxPrevented = null;
              el.dispatchEvent(new MouseEvent('contextmenu', {
                bubbles: true,
                cancelable: true,
                clientX: 20,
                clientY: 100,
              }));
            }"""
        )
        check(
            quick.evaluate("window.__ctxPrevented") is False
            and menu_of(quick).count() == 0,
            "空白区域右键不应打开自定义菜单",
        )

        # 键盘 ContextMenu / Shift+F10 打开，方向键导航、Tab 回焦。
        example_name.focus()
        quick.keyboard.press("Shift+F10")
        context = menu_of(quick)
        context.wait_for(state="visible", timeout=5_000)
        check(
            context.get_attribute("data-variant") == "context",
            "Shift+F10 未打开右键菜单",
        )
        check(
            active_label(quick) == "详情",
            f"Shift+F10 应聚焦首项: {active_label(quick)}",
        )
        quick.keyboard.press("ArrowDown")
        check(active_label(quick) == "邮箱", "右键菜单 ArrowDown 异常")
        quick.keyboard.press("End")
        check(active_label(quick) == "复制 Zone ID", "右键菜单 End 异常")
        quick.keyboard.press("ArrowUp")
        check(active_label(quick) == "复制 NS", "右键菜单 ArrowUp 异常")
        quick.keyboard.press("Home")
        check(active_label(quick) == "详情", "右键菜单 Home 异常")
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('zone-name-button') && document.activeElement?.closest('[data-zone-row]')?.getAttribute('data-zone-row') === 'example.com'"
            ),
            "右键菜单 Esc 未回焦触发控件",
        )
        quick.wait_for_timeout(240)
        check(menu_of(quick).count() == 0, "右键菜单 Esc 回焦后不应重新展开气泡")

        example_row.locator(".check-cell input").focus()
        quick.keyboard.press("ContextMenu")
        context = menu_of(quick)
        context.wait_for(state="visible", timeout=5_000)
        check(active_label(quick) == "详情", "ContextMenu 键应聚焦首项")
        quick.keyboard.press("Tab")
        wait_menu_detached(quick)
        check(
            quick.evaluate(
                "document.activeElement?.matches('[data-zone-row=\"example.com\"] .check-cell input')"
            ),
            "右键菜单 Tab 未回焦触发行内控件",
        )

        # 气泡与右键菜单互斥；滚动关闭；视口边缘翻转夹取。
        example_name.hover()
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        quick.evaluate(
            """() => {
              const cell = document.querySelector('[data-zone-row="example.com"] td:nth-child(4)');
              const rect = cell.getBoundingClientRect();
              cell.dispatchEvent(new MouseEvent('contextmenu', {
                bubbles: true,
                cancelable: true,
                clientX: rect.left + rect.width / 2,
                clientY: rect.top + rect.height / 2,
              }));
            }"""
        )
        context = menu_of(quick)
        context.wait_for(state="visible", timeout=5_000)
        check(
            menu_of(quick).count() == 1
            and context.get_attribute("data-variant") == "context",
            "气泡与右键菜单应互斥且只保留一个浮层",
        )
        quick.evaluate(
            """() => {
              document.body.style.minHeight = '2000px';
              window.scrollTo(0, 120);
            }"""
        )
        wait_menu_detached(quick)
        quick.evaluate(
            """() => {
              window.scrollTo(0, 0);
              document.body.style.minHeight = '';
            }"""
        )
        wait_for_layout(quick)

        quick.evaluate(
            """() => {
              const cell = document.querySelector('[data-zone-row="example.com"] td:nth-child(3)');
              window.__ctxPrevented = null;
              cell.dispatchEvent(new MouseEvent('contextmenu', {
                bubbles: true,
                cancelable: true,
                clientX: window.innerWidth - 20,
                clientY: window.innerHeight - 20,
              }));
            }"""
        )
        context = menu_of(quick)
        context.wait_for(state="visible", timeout=5_000)
        check(
            quick.evaluate("window.__ctxPrevented") is True,
            "边缘右键未阻止原生菜单",
        )
        flipped = context.bounding_box()
        check(
            flipped["x"] + flipped["width"] <= 1440 - 10 + 1
            and flipped["y"] + flipped["height"] <= 1000 - 10 + 1,
            f"右键菜单未夹取在视口内: {flipped}",
        )
        check(
            flipped["x"] < 1440 - 20 and flipped["y"] < 1000 - 20,
            f"右下空间不足时右键菜单应向上/向左翻转: {flipped}",
        )
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)

        # ---- AC-04 表格横滚后气泡 portal 不被裁剪，窄屏回退上下方 ----
        quick.set_viewport_size({"width": 820, "height": 900})
        wait_for_layout(quick)
        check(
            quick.locator(".zones-table").count() == 1
            and quick.locator(".zone-card").count() == 0,
            "820 宽度未保持表格视图，无法验证横滚气泡",
        )
        quick.evaluate(
            """() => {
              const wrap = document.querySelector('.zones-table-wrap');
              wrap.scrollLeft = wrap.scrollWidth;
            }"""
        )
        wait_for_layout(quick)
        scrolled = quick.evaluate(
            "document.querySelector('.zones-table-wrap').scrollLeft"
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
                "(el) => el.parentElement === document.body && !el.closest('.zones-table-wrap')"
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

        # ---- AC-08 卡片视图、390/320 窄屏与摘要抽屉同一动作源 ----
        quick.set_viewport_size({"width": 1440, "height": 1000})
        wait_for_layout(quick)
        quick.locator(".toolbar-inline-view-switch").get_by_role(
            "button", name="卡片视图", exact=True
        ).click()
        quick.wait_for_selector(".zone-card", timeout=5_000)
        wait_for_layout(quick)
        card_state = quick.evaluate(
            """() => {
              const card = document.querySelector('[data-zone-card="example.com"]');
              if (!card) return { error: 'missing-card' };
              const head = card.querySelector('.zone-card-head');
              return {
                triggers: card.querySelectorAll('.row-quick-trigger').length,
                headTriggers: head ? head.querySelectorAll('.row-quick-trigger').length : 0,
                legacy: card.querySelectorAll('.zone-actions, .table-action').length,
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

        card_name = quick.locator('[data-zone-card="example.com"] .zone-name-button')
        card_name.hover()
        menu_of(quick).wait_for(state="visible", timeout=5_000)
        check(
            menu_of(quick).get_attribute("aria-label") == "快捷操作 example.com",
            "卡片悬停名称气泡可访问名异常",
        )
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)

        quick.locator(
            '[data-zone-card="example.com"] .zones-card-fields dd'
        ).first.click(button="right")
        card_context = menu_of(quick)
        card_context.wait_for(state="visible", timeout=5_000)
        check(
            card_context.get_attribute("data-variant") == "context"
            and "example.com"
            in card_context.locator(".row-action-target").inner_text(),
            "卡片右键菜单异常",
        )
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)

        card_name.click()
        drawer = quick.locator(".side-summary-drawer")
        drawer.wait_for(state="visible", timeout=5_000)
        wait_for_animations(quick, ".side-summary-drawer")
        summary_keys = drawer.locator("[data-summary-action]").evaluate_all(
            "(els) => els.map((el) => el.getAttribute('data-summary-action'))"
        )
        check(
            summary_keys
            == ["detail", "email", "copy-domain", "copy-ns", "copy-id"],
            f"摘要抽屉动作顺序或集合与行快捷菜单不一致: {summary_keys}",
        )
        drawer.locator('[data-summary-action="copy-domain"]').click()
        wait_toast(quick, "已复制域名 example.com")
        check(clipboard_text(quick) == "example.com", "摘要抽屉复制域名内容异常")
        check(drawer.count() == 1, "摘要抽屉复制动作不应关闭抽屉")
        quick.keyboard.press("Escape")
        drawer.wait_for(state="detached", timeout=5_000)
        wait_for_layout(quick)
        check(
            quick.evaluate(
                "document.activeElement?.classList.contains('zone-name-button')"
            ),
            "摘要抽屉关闭后未回焦卡片名称按钮",
        )
        quick.wait_for_timeout(260)
        check(
            menu_of(quick).count() == 0,
            "摘要关闭回焦卡片名称后不应重新展开气泡",
        )

        # 深色主题与减少动效。
        quick.evaluate(
            "document.documentElement.setAttribute('data-theme', 'dark')"
        )
        card_name.hover()
        bubble = menu_of(quick)
        bubble.wait_for(state="visible", timeout=5_000)
        dark_bg = bubble.evaluate("(el) => getComputedStyle(el).backgroundColor")
        check(
            dark_bg not in {"rgb(255, 255, 255)", "rgba(255, 255, 255, 1)"},
            f"深色主题气泡背景仍为浅色: {dark_bg}",
        )
        wait_for_animations(quick, "[data-row-action-menu]")
        quick.screenshot(
            path=os.path.join(shots, "zones_row_quick_bubble_dark_1440.png")
        )
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        quick.evaluate("document.documentElement.removeAttribute('data-theme')")
        quick.emulate_media(reduced_motion="reduce")
        trigger_for(quick, "example.com").click()
        bubble = menu_of(quick)
        bubble.wait_for(state="visible", timeout=5_000)
        check(
            bubble.evaluate("(el) => getComputedStyle(el).animationName")
            == "none",
            "减少动效下气泡不应播放动画",
        )
        quick.keyboard.press("Escape")
        wait_menu_detached(quick)
        quick.emulate_media(reduced_motion="no-preference")

        # 390 / 320 卡片视图：窄屏回退上下方且完整在视口内、无页面横向溢出。
        mobile = new_page(390, 900)
        mobile.context.grant_permissions(["clipboard-read", "clipboard-write"])
        mobile.goto(base + "/zones", wait_until="domcontentloaded")
        mobile.wait_for_selector("[data-zones-page]", timeout=10_000)
        mobile.wait_for_selector(".zone-card", timeout=10_000)
        wait_for_layout(mobile)
        check(
            mobile.locator(".zones-table").count() == 0
            and mobile.locator(".zone-card").count() == 4,
            "390 默认应为卡片视图且只挂载卡片 DOM",
        )
        check(
            mobile.locator(
                '[data-zone-card="example.com"] .zone-card-head .row-quick-trigger'
            ).count()
            == 1,
            "390 卡片头部缺少 ⋯ 入口",
        )
        mobile.locator('[data-zone-card="example.com"] .row-quick-trigger').click()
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
            path=os.path.join(shots, "zones_row_quick_card_390.png")
        )
        mobile.keyboard.press("Escape")
        wait_menu_detached(mobile)

        mobile.set_viewport_size({"width": 320, "height": 720})
        wait_for_layout(mobile)
        mobile.locator('[data-zone-card="example.com"] .row-quick-trigger').click()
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
        if mobile is not None:
            mobile.close()
        quick.close()
        if added_bare:
            ZONES["items"] = [
                item
                for item in ZONES["items"]
                if item.get("name") != "bare.example.org"
            ]
            ZONES["total"] = len(ZONES["items"])
