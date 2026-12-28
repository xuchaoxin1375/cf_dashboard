# -*- coding: utf-8 -*-
"""域名邮箱设置与转发设置：列表/详情入口、右侧面板、设置、catch-all、规则与响应式。"""

from __future__ import annotations

import copy
import os
import time

from .. import fixtures_data as data


def run(ctx) -> None:
    api = ctx.api
    base = ctx.base
    browser = ctx.browser
    data_requests = ctx.data_requests
    email_addresses = ctx.email_addresses
    email_control = ctx.email_control
    email_status = ctx.email_status
    pick_account = ctx.pick_account
    pick_zone = ctx.pick_zone
    shots = ctx.shots
    timer = ctx.timer
    wait_for_animations = ctx.wait_for_animations
    wait_for_layout = ctx.wait_for_layout
    wait_for_shot = ctx.wait_for_shot
    wait_for_theme = ctx.wait_for_theme

    timer.mark("邮箱入口、列表视图返回与设置面板开关。")

    saved_addresses = copy.deepcopy(email_addresses)
    saved_status = copy.deepcopy(email_status)
    saved_control = copy.deepcopy(email_control)
    base_addresses = copy.deepcopy(data.EMAIL_ADDRESSES) + [
        {
            "id": "a-ops",
            "email": "ops@example.com",
            "verified": True,
            "created": "",
            "modified": "",
        }
    ]
    base_status = copy.deepcopy(data.EMAIL_STATUS)

    def reset_state() -> None:
        email_addresses[:] = copy.deepcopy(base_addresses)
        email_status.clear()
        email_status.update(copy.deepcopy(base_status))
        email_control.update(
            {
                "account_email": "",
                "auto_verify_account_email": False,
                "fail_settings_remaining": 0,
                "fail_disable_remaining": 0,
                "rule_seq": 100,
            }
        )
        email_control["requests"].clear()

    reset_state()
    email_control["account_email"] = "owner@example.com"

    email_errors: list[str] = []
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    page.on(
        "pageerror", lambda exc: email_errors.append(f"email pageerror: {exc}")
    )
    page.route("**/api/v1/**", api)

    def check(condition: bool, message: str) -> None:
        if not condition:
            raise AssertionError(message)

    def wait_until(predicate, timeout: float = 4.0, message: str = "") -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.05)
        raise AssertionError(message or "等待条件超时")

    def email_requests(path_suffix: str, method: str | None = None, start: int = 0):
        return [
            item
            for item in email_control["requests"][start:]
            if item["path"].endswith(path_suffix)
            and (method is None or item["method"] == method)
        ]

    def panel():
        return page.locator("[data-email-settings-panel]")

    def wait_panel_open() -> None:
        page.wait_for_selector(
            "[data-email-settings-panel].is-open", timeout=10_000
        )
        wait_for_animations(page, "#zone-detail-email-drawer")

    def wait_panel_closed() -> None:
        page.wait_for_function(
            "() => !document.querySelector('#zone-detail-email-drawer')?.classList.contains('is-open')",
            timeout=5_000,
        )

    def open_panel_via_trigger() -> None:
        page.locator("[data-email-settings-trigger]").click()
        wait_panel_open()

    def wait_radio_checked(email: str) -> None:
        page.wait_for_function(
            "(email) => document.querySelector(`input[type=radio][aria-label=\"选择 ${email}\"]`)?.checked === true",
            arg=email,
            timeout=10_000,
        )

    def wait_message(text: str) -> None:
        panel().locator(".email-routing-notice[role='status']").filter(
            has_text=text
        ).wait_for(state="visible", timeout=10_000)

    def wait_rule_row(contains: str):
        row = panel().locator(".email-routing-rule").filter(
            has_text=contains
        )
        row.first.wait_for(state="visible", timeout=10_000)
        return row.first

    def records_request_count() -> int:
        return sum(
            1
            for _method, path in data_requests
            if path.endswith("/api/v1/records")
        )

    try:
        # ---- 域名管理行“邮箱”入口、自动展开与列表视图返回 ----
        page.goto(base + "/zones", wait_until="domcontentloaded")
        page.wait_for_selector("[data-zones-page]", timeout=10_000)
        pick_account(page)
        pick_zone(page)
        page.locator(
            '[data-zone-row="example.com"] .row-quick-trigger, '
            '[data-zone-card="example.com"] .row-quick-trigger'
        ).first.wait_for(timeout=10_000)
        filter_input = page.get_by_label("过滤域名", exact=True)
        filter_input.fill("example.com")
        wait_for_layout(page)
        check(
            filter_input.input_value() == "example.com",
            "域名管理页过滤未生效",
        )
        ctx.click_zone_row_action(page, "example.com", "email")
        page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
        check(
            page.evaluate("window.location.pathname") == "/zones/t1/example.com",
            "行“邮箱”入口未导航到统一详情页",
        )
        wait_panel_open()
        check(
            page.locator(".zone-detail-action-drawer.is-open").count() == 1,
            "右侧同时打开了多个面板",
        )
        box = panel().bounding_box()
        check(
            bool(box) and abs(box["width"] - 400) <= 2,
            f"1440 桌面邮箱面板宽度应为 400，实际 {box}",
        )
        check(
            not page.locator(".zone-detail-inner-backdrop").is_visible(),
            "桌面推挤模式不应显示遮罩",
        )
        check(
            page.locator(".zone-detail-dns .records-table").is_visible(),
            "邮箱面板打开时记录表应保持可见",
        )
        check(
            page.locator(".records-panel").get_attribute("data-locked") == "true",
            "邮箱面板打开时记录表应锁定交互",
        )
        active_in_panel = page.evaluate(
            "() => { const panel = document.querySelector('#zone-detail-email-drawer'); return Boolean(panel && document.activeElement && panel.contains(document.activeElement)); }"
        )
        check(active_in_panel, "打开邮箱面板后焦点未进入面板")

        # 初始内容：账号邮箱已配置为 owner，默认选中已验证地址。
        wait_radio_checked("owner@example.com")
        panel().get_by_text("启用并转发到 owner@example.com", exact=True).wait_for(
            state="visible", timeout=10_000
        )
        panel().get_by_text("域名邮箱设置与转发", exact=True).wait_for(
            state="visible", timeout=5_000
        )
        check(
            panel().locator(".email-routing-scope").count() >= 2,
            "邮箱面板缺少账号级与域名级区块",
        )
        check(
            panel().locator(".email-routing-rule").count() == 3,
            "初始规则列表数量异常",
        )
        wrangler_row = wait_rule_row("w@example.com")
        check(
            "只读" in wrangler_row.inner_text()
            and "Wrangler" in wrangler_row.inner_text(),
            "Wrangler 规则未显示只读原因",
        )
        check(
            wrangler_row.locator("[data-rule-edit]").count() == 0
            and wrangler_row.locator("[data-rule-delete]").count() == 0
            and wrangler_row.locator("[data-rule-toggle]").count() == 0,
            "Wrangler 规则不应提供编辑/删除/启停按钮",
        )
        drop_row = wait_rule_row("spam@example.com")
        check(
            "只读" in drop_row.inner_text()
            and "Drop" in drop_row.inner_text(),
            "Drop 规则未显示只读原因",
        )
        editable_row = wait_rule_row("support@example.com")
        check(
            editable_row.locator("[data-rule-edit]").count() == 1
            and editable_row.locator("[data-rule-delete]").count() == 1
            and editable_row.locator("[data-rule-toggle]").count() == 1,
            "可编辑规则缺少操作按钮",
        )
        page.screenshot(
            path=os.path.join(shots, "email_drawer_1440.png"),
            full_page=True,
        )

        # 关闭按钮回焦触发按钮；面包屑返回恢复列表筛选。
        page.locator("[data-email-drawer-close]").click()
        wait_panel_closed()
        page.wait_for_function(
            "() => document.activeElement?.matches('[data-email-settings-trigger]') === true",
            timeout=5_000,
        )
        page.locator("[data-zone-detail-back]").click()
        page.wait_for_selector("[data-zones-page]", timeout=10_000)
        page.wait_for_selector("[data-zone-detail-page]", state="detached", timeout=10_000)
        restored_filter = page.get_by_label("过滤域名", exact=True)
        check(
            restored_filter.input_value() == "example.com",
            "从邮箱入口进入详情后返回未恢复列表筛选",
        )
        ctx.click_zone_row_action(page, "example.com", "email")
        page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
        wait_panel_open()

        # 记录动作面板与邮箱面板互斥；任务抽屉打开时收起邮箱面板。
        page.locator("[data-bulk-tools-trigger]").click()
        page.wait_for_selector("[data-bulk-action='update']", timeout=5_000)
        page.locator("[data-bulk-action='update']").click()
        page.wait_for_selector(
            "#zone-detail-action-drawer .zd-drawer-shell", timeout=10_000
        )
        check(
            not panel().evaluate("el => el.classList.contains('is-open')"),
            "打开记录动作面板后邮箱面板未收起",
        )
        page.locator("[data-action-drawer-close]").click()
        page.locator("#zone-detail-action-drawer").wait_for(
            state="hidden", timeout=5_000
        )
        open_panel_via_trigger()
        page.locator("[data-tasks-button]").click()
        page.wait_for_selector("[data-task-drawer].open", timeout=10_000)
        check(
            not panel().evaluate("el => el.classList.contains('is-open')"),
            "打开任务抽屉后邮箱面板未收起",
        )
        page.locator("[data-task-drawer-close]").click()
        page.locator("[data-task-drawer]").wait_for(state="hidden", timeout=5_000)
        open_panel_via_trigger()

        # Esc 关闭并回焦“邮箱设置”。
        page.keyboard.press("Escape")
        wait_panel_closed()
        page.wait_for_function(
            "() => document.activeElement?.matches('[data-email-settings-trigger]') === true",
            timeout=5_000,
        )
        open_panel_via_trigger()

        # ---- 启用域名 Email Routing 并设置 catch-all ----
        timer.mark("启用/停用 Email Routing 与子地址开关回滚重试。")
        records_before_enable = records_request_count()
        enable_button = panel().locator("[data-email-enable]")
        enable_button.wait_for(state="visible", timeout=10_000)
        check(
            "启用并转发到 owner@example.com" in enable_button.inner_text(),
            "未启用按钮文案不符合预期",
        )
        enable_button.click()
        wait_message("邮箱转发已配置到 owner@example.com")
        panel().locator(".email-routing-domain-settings").get_by_text(
            "已启用", exact=True
        ).wait_for(state="visible", timeout=10_000)
        wait_until(
            lambda: len(email_requests("/complete", "POST")) == 1,
            message="未提交启用邮箱路由请求",
        )
        complete_payload = email_requests("/complete", "POST")[0]["payload"]
        check(
            complete_payload.get("email") == "owner@example.com",
            f"启用请求目标异常: {complete_payload}",
        )
        wait_until(
            lambda: records_request_count() > records_before_enable,
            message="启用邮箱路由后未刷新 DNS 记录查询",
        )
        wait_until(
            lambda: bool(email_status.get("routing_enabled"))
            and email_status["catch_all"]["enabled"]
            and email_status["catch_all"]["forward_to"] == ["owner@example.com"],
            message="启用后夹具状态未更新",
        )
        page.screenshot(
            path=os.path.join(shots, "email_drawer_enabled_1440.png"),
            full_page=True,
        )

        # 子地址开关：失败回滚 + 重试成功。
        sub_row = panel().locator(".email-routing-subaddress-row")
        sub_row.wait_for(state="visible", timeout=5_000)
        sub_input = panel().locator("[data-email-subaddress-input]")
        check(not sub_input.is_checked(), "子地址默认应关闭")
        settings_start = len(email_control["requests"])
        email_control["fail_settings_remaining"] = 1
        sub_row.locator("label.switch").click()
        panel().locator(".email-routing-domain-settings .error-inline").filter(
            has_text="保存子地址设置失败"
        ).wait_for(state="visible", timeout=10_000)
        check(not sub_input.is_checked(), "子地址保存失败后未回滚开关")
        check(
            not bool(email_status.get("support_subaddress")),
            "子地址保存失败不应改变夹具状态",
        )
        retry_button = panel().locator(
            ".email-routing-domain-settings .error-inline"
        ).get_by_role("button", name="重试")
        retry_button.wait_for(state="visible", timeout=5_000)
        retry_button.click()
        page.wait_for_function(
            "() => document.querySelector('[data-email-subaddress-input]')?.checked === true",
            timeout=10_000,
        )
        wait_until(
            lambda: bool(email_status.get("support_subaddress")),
            message="子地址重试成功后状态未更新",
        )
        settings_requests = email_requests("/settings", "PUT", settings_start)
        check(
            len(settings_requests) >= 2
            and all(
                set(item["payload"].keys())
                == {"account", "zone", "support_subaddress"}
                for item in settings_requests
            ),
            f"设置请求负载应只含 support_subaddress: {settings_requests}",
        )
        # 成功关闭再开启一次，确认正常保存路径。
        sub_row.locator("label.switch").click()
        page.wait_for_function(
            "() => document.querySelector('[data-email-subaddress-input]')?.checked === false",
            timeout=10_000,
        )
        wait_until(
            lambda: not bool(email_status.get("support_subaddress")),
            message="关闭子地址后状态未更新",
        )
        sub_row.locator("label.switch").click()
        page.wait_for_function(
            "() => document.querySelector('[data-email-subaddress-input]')?.checked === true",
            timeout=10_000,
        )

        # ---- catch-all：停用保留动作、切换目标确认覆盖、启用 ----
        timer.mark("catch-all：停用保留、切换目标确认覆盖与启用。")
        panel().get_by_text("catch-all → owner@example.com", exact=True).wait_for(
            state="visible", timeout=5_000
        )
        panel().locator("[data-email-catchall-disable]").click()
        wait_message("catch-all 已停用（保留现有动作）")
        wait_until(
            lambda: not bool(email_status["catch_all"]["enabled"]),
            message="停用 catch-all 后夹具未停用",
        )
        check(
            email_status["catch_all"].get("forward_to") == ["owner@example.com"]
            and email_status["catch_all"].get("action_type") == "forward",
            f"停用 catch-all 应保留原动作: {email_status['catch_all']}",
        )
        check(
            panel().locator(".email-routing-rule").count() == 3,
            "停用 catch-all 不应删除命名规则",
        )

        # 选择另一个已验证目标 ops，启用 catch-all（无覆盖确认）。
        panel().locator('input[type=radio][aria-label="选择 ops@example.com"]').check()
        panel().locator("[data-email-catchall-enable]").filter(
            has_text="启用 catch-all 转发到 ops@example.com"
        ).click()
        wait_message("catch-all 已启用并转发到 ops@example.com")
        wait_until(
            lambda: bool(email_status["catch_all"]["enabled"])
            and email_status["catch_all"]["forward_to"] == ["ops@example.com"],
            message="启用 catch-all 到 ops 失败",
        )
        panel().get_by_text("catch-all → ops@example.com", exact=True).wait_for(
            state="visible", timeout=5_000
        )

        # 切回 owner：目标不同需内联确认覆盖。
        panel().locator('input[type=radio][aria-label="选择 owner@example.com"]').check()
        change_button = panel().locator("[data-email-catchall-enable]")
        change_button.wait_for(state="visible", timeout=5_000)
        check(
            "将 catch-all 改为 owner@example.com" in change_button.inner_text(),
            "切换 catch-all 目标按钮文案异常",
        )
        change_button.click()
        panel().get_by_text("确认覆盖现有 catch-all？", exact=True).wait_for(
            state="visible", timeout=5_000
        )
        panel().get_by_role("button", name="取消", exact=True).last.click()
        check(
            panel().get_by_text("确认覆盖现有 catch-all？", exact=True).count() == 0,
            "取消覆盖确认后确认框未关闭",
        )
        change_button.click()
        panel().locator("[data-email-catchall-confirm]").click()
        wait_message("catch-all 已启用并转发到 owner@example.com")
        wait_until(
            lambda: email_status["catch_all"]["forward_to"] == ["owner@example.com"],
            message="覆盖 catch-all 目标失败",
        )

        # ---- 按前缀规则：创建、重复拒绝、编辑、启停、删除 ----
        timer.mark("按前缀规则：创建、重复拒绝、编辑、启停与删除。")
        panel().locator("[data-rule-add]").click()
        form = panel().locator('[data-rule-form="create"]')
        form.wait_for(state="visible", timeout=5_000)
        check(
            form.locator("[data-rule-forward-select]").input_value()
            == "owner@example.com",
            "新增规则默认转发目标应为当前已验证目标",
        )
        form.locator("[data-rule-address-input]").fill("sales")
        form.locator("[data-rule-save]").click()
        wait_message("已创建转发规则 sales@example.com → owner@example.com")
        sales_row = wait_rule_row("sales@example.com")
        check(
            "forward → owner@example.com" in sales_row.inner_text(),
            "新规则未显示转发目标",
        )
        check(
            form.count() == 0,
            "创建规则成功后表单未关闭",
        )

        # 重复地址：内联错误保留输入。
        panel().locator("[data-rule-add]").click()
        form = panel().locator('[data-rule-form="create"]')
        form.wait_for(state="visible", timeout=5_000)
        form.locator("[data-rule-address-input]").fill("sales")
        form.locator("[data-rule-save]").click()
        form.locator(".error-inline").filter(
            has_text="该收件地址已存在转发规则"
        ).wait_for(state="visible", timeout=10_000)
        check(
            form.locator("[data-rule-address-input]").input_value() == "sales",
            "重复地址保存失败后未保留输入",
        )
        form.get_by_role("button", name="取消", exact=True).click()
        check(form.count() == 0, "取消新增规则后表单未关闭")

        # 编辑：无变更提示、修改地址与启停、合并提交。
        sales_row.locator("[data-rule-edit]").click()
        edit_form = panel().locator('[data-rule-form="edit"]')
        edit_form.wait_for(state="visible", timeout=5_000)
        edit_form.locator("[data-rule-save]").click()
        edit_form.locator(".error-inline").filter(
            has_text="没有需要保存的变更"
        ).wait_for(state="visible", timeout=5_000)
        edit_form.locator("[data-rule-address-input]").fill("orders@example.com")
        edit_form.locator("[data-rule-enabled-input]").uncheck()
        edit_form.locator("[data-rule-save]").click()
        wait_message("已保存转发规则 orders@example.com")
        orders_row = wait_rule_row("orders@example.com")
        check(
            "已停用" in orders_row.inner_text(),
            "编辑规则后未显示已停用状态",
        )
        wait_until(
            lambda: any(
                item.get("address") == "orders@example.com"
                and item.get("enabled") is False
                for item in email_status.get("rules", [])
            ),
            message="编辑规则后夹具未更新",
        )

        # 启停切换。
        orders_row.locator("[data-rule-toggle]").click()
        wait_until(
            lambda: any(
                item.get("address") == "orders@example.com"
                and item.get("enabled") is True
                for item in email_status.get("rules", [])
            ),
            message="规则启停切换失败",
        )
        orders_row = wait_rule_row("orders@example.com")
        orders_row.locator(".email-routing-badge").filter(
            has_text="已启用"
        ).wait_for(state="visible", timeout=10_000)
        orders_row.locator("[data-rule-toggle]").wait_for(state="visible")
        check(
            "已启用" in orders_row.inner_text(),
            "启用规则后未显示已启用状态",
        )

        # 删除：内联确认说明 catch-all 影响。
        orders_row.locator("[data-rule-delete]").click()
        delete_confirm = orders_row.locator(".email-routing-confirm")
        delete_confirm.wait_for(state="visible", timeout=5_000)
        check(
            "落入已启用的 catch-all" in delete_confirm.inner_text(),
            "删除规则确认未说明 catch-all 影响",
        )
        delete_confirm.get_by_role("button", name="确认删除").click()
        wait_message("已删除转发规则 orders@example.com")
        wait_until(
            lambda: not any(
                item.get("address") == "orders@example.com"
                for item in email_status.get("rules", [])
            ),
            message="删除规则后夹具未移除",
        )
        check(
            panel().locator(".email-routing-rule").filter(
                has_text="orders@example.com"
            ).count() == 0,
            "删除规则后列表仍显示该规则",
        )

        # ---- 停用 Email Routing：失败保留启用、取消回焦、成功刷新记录 ----
        timer.mark("停用 Email Routing 失败/取消回滚与重新启用。")
        records_before_disable = records_request_count()
        email_control["fail_disable_remaining"] = 1
        panel().locator("[data-email-disable]").click()
        disable_confirm_box = panel().locator(
            ".email-routing-domain-settings .email-routing-confirm"
        )
        disable_confirm_box.wait_for(state="visible", timeout=5_000)
        check(
            "停止接收" in disable_confirm_box.inner_text()
            and "MX" in disable_confirm_box.inner_text(),
            "停用确认未说明停止收信与移除路由 DNS 记录",
        )
        panel().locator("[data-email-disable-confirm]").click()
        panel().locator(".email-routing-notice[role='alert']").filter(
            has_text="停用失败"
        ).wait_for(state="visible", timeout=10_000)
        check(
            bool(email_status.get("routing_enabled")),
            "停用失败不应改变夹具启用状态",
        )
        panel().locator(".email-routing-domain-settings").get_by_text(
            "已启用", exact=True
        ).wait_for(state="visible", timeout=5_000)

        panel().locator("[data-email-disable]").click()
        panel().locator(
            ".email-routing-domain-settings .email-routing-confirm"
        ).get_by_role("button", name="取消", exact=True).click()
        check(
            panel().get_by_text("确认停用 Email Routing？", exact=True).count()
            == 0,
            "取消停用确认后确认框未关闭",
        )
        panel().locator("[data-email-disable]").click()
        panel().locator("[data-email-disable-confirm]").click()
        wait_message("已停用 Email Routing，并移除 Cloudflare 管理的路由 DNS 记录")
        panel().locator(".email-routing-domain-settings").get_by_text(
            "未启用", exact=True
        ).wait_for(state="visible", timeout=10_000)
        wait_until(
            lambda: not bool(email_status.get("routing_enabled")),
            message="停用后夹具未停用",
        )
        wait_until(
            lambda: records_request_count() > records_before_disable,
            message="停用邮箱路由后未刷新 DNS 记录查询",
        )
        # 重新启用，保持后续账号邮箱 catch-all 场景有一致的启用状态。
        panel().locator("[data-email-enable]").click()
        wait_message("邮箱转发已配置到 owner@example.com")
        panel().locator(".email-routing-domain-settings").get_by_text(
            "已启用", exact=True
        ).wait_for(state="visible", timeout=10_000)
        wait_until(
            lambda: bool(email_status.get("routing_enabled")),
            message="重新启用邮箱路由失败",
        )

        # ---- 账号注册邮箱：页面加载不自动创建；显式写入自动添加并回读 ----
        timer.mark("账号注册邮箱：自动添加回读与待验证阻断。")
        email_control["account_email"] = "auto@example.com"
        email_control["auto_verify_account_email"] = True
        requests_before_load = len(email_control["requests"])
        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
        if not page.locator("[data-email-settings-panel].is-open").count():
            open_panel_via_trigger()
        wait_panel_open()
        candidate = panel().locator("[data-account-email-candidate]")
        candidate.wait_for(state="visible", timeout=10_000)
        check(
            "auto@example.com" in candidate.inner_text()
            and "未添加" in candidate.inner_text()
            and "账号注册邮箱" in candidate.inner_text(),
            "账号注册邮箱候选行未标注未添加状态",
        )
        wait_radio_checked("auto@example.com")
        check(
            len(email_requests("/addresses", "POST", requests_before_load)) == 0,
            "页面加载不应自动创建账号注册邮箱目标地址",
        )

        # 显式覆盖 catch-all 到账号邮箱：先添加、Cloudflare 自动验证后继续。
        auto_requests_start = len(email_control["requests"])
        catchall_start = len(email_control["requests"])
        panel().locator("[data-email-catchall-enable]").click()
        panel().locator("[data-email-catchall-confirm]").wait_for(
            state="visible", timeout=5_000
        )
        panel().locator("[data-email-catchall-confirm]").click()
        wait_message("catch-all 已启用并转发到 auto@example.com")
        wait_until(
            lambda: email_status["catch_all"]["forward_to"] == ["auto@example.com"],
            message="账号注册邮箱自动添加后未继续设置 catch-all",
        )
        post_requests = email_requests(
            "/addresses", "POST", auto_requests_start
        )
        check(
            len(post_requests) == 1
            and post_requests[0]["payload"].get("email") == "auto@example.com",
            f"未按预期添加账号注册邮箱目标: {post_requests}",
        )
        check(
            any(
                item["email"] == "auto@example.com" and item["verified"]
                for item in email_addresses
            ),
            "自动验证后目标列表未包含已验证账号邮箱",
        )
        check(
            len(email_requests("/catch-all", "PUT", catchall_start)) == 1,
            "自动验证后应继续提交 catch-all 设置",
        )

        # 账号邮箱仍待验证：停止且不修改 catch-all。
        email_control["account_email"] = "pending-account@example.com"
        email_control["auto_verify_account_email"] = False
        requests_before_pending_load = len(email_control["requests"])
        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
        if not page.locator("[data-email-settings-panel].is-open").count():
            open_panel_via_trigger()
        wait_panel_open()
        panel().locator("[data-account-email-candidate]").wait_for(
            state="visible", timeout=10_000
        )
        wait_radio_checked("pending-account@example.com")
        check(
            len(email_requests("/addresses", "POST", requests_before_pending_load))
            == 0,
            "加载待验证账号邮箱时不应自动添加",
        )
        pending_start = len(email_control["requests"])
        catchall_before_pending = len(email_requests("/catch-all", "PUT"))
        panel().locator("[data-email-catchall-enable]").click()
        panel().locator("[data-email-catchall-confirm]").wait_for(
            state="visible", timeout=5_000
        )
        panel().locator("[data-email-catchall-confirm]").click()
        panel().locator(".email-routing-notice[role='alert']").filter(
            has_text="仍待验证"
        ).wait_for(state="visible", timeout=10_000)
        check(
            len(email_requests("/addresses", "POST", pending_start)) == 1,
            "显式写入应尝试添加待验证账号邮箱",
        )
        check(
            len(email_requests("/catch-all", "PUT")) == catchall_before_pending,
            "账号邮箱待验证时不应提交 catch-all 修改",
        )
        check(
            email_status["catch_all"]["forward_to"] == ["auto@example.com"],
            f"账号邮箱待验证时不应改动现有 catch-all: {email_status['catch_all']}",
        )
        wait_until(
            lambda: any(
                item["email"] == "pending-account@example.com"
                and not item["verified"]
                for item in email_addresses
            ),
            message="待验证账号邮箱未添加到目标列表",
        )
        # 保存规则时选择待验证账号邮箱：同样阻断且不创建规则。
        rules_before = len(email_status.get("rules", []))
        panel().locator("[data-rule-add]").click()
        rule_form = panel().locator('[data-rule-form="create"]')
        rule_form.wait_for(state="visible", timeout=5_000)
        rule_form.locator("[data-rule-address-input]").fill("blocked")
        rule_form.locator("[data-rule-save]").click()
        rule_form.locator(".error-inline").filter(
            has_text="仍待验证"
        ).wait_for(state="visible", timeout=10_000)
        check(
            rule_form.locator("[data-rule-address-input]").input_value()
            == "blocked",
            "规则保存被待验证目标阻断后未保留输入",
        )
        check(
            len(email_status.get("rules", [])) == rules_before,
            "待验证目标不应创建规则",
        )
        rule_form.get_by_role("button", name="取消", exact=True).click()

        # 恢复账号邮箱为 owner，继续响应式与高级页检查。
        email_control["account_email"] = "owner@example.com"
        email_control["auto_verify_account_email"] = False
        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
        if not page.locator("[data-email-settings-panel].is-open").count():
            open_panel_via_trigger()
        wait_panel_open()
        wait_radio_checked("owner@example.com")

        # ---- 响应式、覆盖/推挤、遮罩、焦点循环与主题 ----
        timer.mark("响应式推挤/覆盖、焦点循环与主题。")
        for width, expect_width, overlay in (
            (1280, 400, False),
            (1024, 360, True),
            (768, None, True),
            (390, None, True),
        ):
            page.set_viewport_size({"width": width, "height": 900})
            wait_for_layout(page)
            wait_for_animations(page, "#zone-detail-email-drawer")
            box = panel().bounding_box()
            workspace_box = page.locator(".zone-detail-workspace").bounding_box()
            check(bool(box) and bool(workspace_box), f"{width} 面板几何不可用")
            if expect_width is not None:
                check(
                    abs(box["width"] - expect_width) <= 2,
                    f"{width} 邮箱面板宽度应为 {expect_width}，实际 {box}",
                )
            else:
                check(
                    abs(box["width"] - workspace_box["width"]) <= 1,
                    f"{width} 邮箱面板应占满记录区: panel={box} workspace={workspace_box}",
                )
            if overlay:
                check(
                    page.locator(".zone-detail-inner-backdrop").is_visible(),
                    f"{width} 邮箱面板缺少覆盖遮罩",
                )
            else:
                check(
                    not page.locator(".zone-detail-inner-backdrop").is_visible(),
                    f"{width} 桌面推挤模式不应显示遮罩",
                )
                dns_box = page.locator(".zone-detail-dns").bounding_box()
                check(
                    bool(dns_box)
                    and abs(
                        (workspace_box["width"] - box["width"] - 12)
                        - dns_box["width"]
                    )
                    <= 3,
                    f"{width} 邮箱面板未推挤记录区: panel={box} dns={dns_box} workspace={workspace_box}",
                )
            overflow = page.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            check(overflow <= 1, f"{width} 邮箱面板出现页面横滚 {overflow}px")
            inner_overflow = panel().locator(
                ".email-routing-drawer-body"
            ).evaluate("el => el.scrollWidth - el.clientWidth")
            check(
                inner_overflow <= 1,
                f"{width} 邮箱面板内容横向溢出 {inner_overflow}px",
            )
            page.screenshot(
                path=os.path.join(shots, f"email_drawer_{width}.png"),
                full_page=True,
            )
            if width == 1024:
                # 覆盖模式焦点循环：最后一个可聚焦元素 Tab 回到第一个。
                focus_info = page.evaluate(
                    """() => {
                      const root = document.querySelector('#zone-detail-email-drawer');
                      if (!root) return null;
                      const selector = 'button:not([disabled]), [href], summary, input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
                      const items = [...root.querySelectorAll(selector)].filter((el) => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden');
                      if (!items.length) return null;
                      items[items.length - 1].focus();
                      return items.length;
                    }"""
                )
                check(focus_info is not None, "1024 面板缺少可聚焦元素")
                page.keyboard.press("Tab")
                wrapped = page.evaluate(
                    """() => {
                      const root = document.querySelector('#zone-detail-email-drawer');
                      const selector = 'button:not([disabled]), [href], summary, input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
                      if (!root) return false;
                      const items = [...root.querySelectorAll(selector)].filter((el) => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden');
                      return Boolean(items.length) && document.activeElement === items[0];
                    }"""
                )
                check(wrapped, "1024 覆盖模式 Tab 未在面板内循环焦点")
                # 遮罩点击关闭并回焦触发按钮。
                page.locator(".zone-detail-inner-backdrop").click(position={"x": 8, "y": 8})
                wait_panel_closed()
                page.wait_for_function(
                    "() => document.activeElement?.matches('[data-email-settings-trigger]') === true",
                    timeout=5_000,
                )
                open_panel_via_trigger()
            if width == 390:
                panel().locator("[data-rule-add]").click()
                rule_form = panel().locator('[data-rule-form="create"]')
                rule_form.wait_for(state="visible", timeout=5_000)
                overflow390 = page.evaluate(
                    "document.documentElement.scrollWidth - window.innerWidth"
                )
                check(overflow390 <= 1, f"390 规则表单出现页面横滚 {overflow390}px")
                form_overflow = panel().locator(
                    ".email-routing-drawer-body"
                ).evaluate("el => el.scrollWidth - el.clientWidth")
                check(
                    form_overflow <= 1,
                    f"390 规则表单横向溢出 {form_overflow}px",
                )
                page.screenshot(
                    path=os.path.join(shots, "email_drawer_390_form.png"),
                    full_page=True,
                )
                panel().locator("[data-rule-add]").click()

        page.set_viewport_size({"width": 1440, "height": 1000})
        wait_for_layout(page)
        page.get_by_role("button", name="切换到深色主题").click()
        wait_for_theme(page, "dark")
        page.screenshot(
            path=os.path.join(shots, "email_drawer_dark_1440.png"),
            full_page=True,
        )
        page.emulate_media(reduced_motion="reduce")
        reduced_ok = page.evaluate(
            """() => {
              const el = document.querySelector('#zone-detail-email-drawer');
              if (!el) return false;
              const durations = getComputedStyle(el).transitionDuration.split(',').map((part) => {
                const text = part.trim();
                const value = parseFloat(text);
                if (Number.isNaN(value)) return 1;
                return text.endsWith('ms') ? value / 1000 : value;
              });
              return durations.every((value) => value <= 0.001);
            }"""
        )
        page.emulate_media(reduced_motion="no-preference")
        check(reduced_ok, "prefers-reduced-motion 下抽屉过渡未关闭")
        page.get_by_role("button", name="切换到浅色主题").click()
        wait_for_theme(page, "light")
        wait_for_shot(ctx, page, 120)

        # ---- 高级页邮箱转发：同一组区块、默认目标与注意事项同步 ----
        timer.mark("高级页邮箱转发区块与注意事项同步。")
        page.get_by_role("link", name="邮箱转发", exact=True).click()
        page.wait_for_function(
            "window.location.pathname === '/advanced/email-routing'", timeout=10_000
        )
        page.wait_for_selector("text=邮箱转发（Email Routing）", timeout=10_000)
        advanced_panel = page.locator("section.panel").filter(
            has_text="邮箱转发（Email Routing）"
        )
        advanced_panel.locator("[data-email-domain-settings]").wait_for(
            state="visible", timeout=10_000
        )
        advanced_panel.locator("[data-email-catchall]").wait_for(
            state="visible", timeout=5_000
        )
        advanced_panel.locator("[data-email-rules]").wait_for(
            state="visible", timeout=5_000
        )
        account_select = advanced_panel.locator(".email-routing-account-row select")
        if account_select.count():
            account_select.select_option("t1")
        domain_select = advanced_panel.locator(".email-routing-domain-form select")
        if domain_select.count():
            page.wait_for_function(
                "() => { const sels = [...document.querySelectorAll('.email-routing-domain-form select')]; return sels.length && [...sels[0].options].some(o => o.value === 'example.com'); }",
                timeout=10_000,
            )
            if domain_select.input_value() != "example.com":
                domain_select.select_option("example.com")
        wait_radio_checked("owner@example.com")
        check(
            advanced_panel.locator(".email-routing-scope").count() == 2,
            "高级页邮箱转发应保持账号级与域名级双列区块",
        )
        overflow = page.evaluate(
            "document.documentElement.scrollWidth - window.innerWidth"
        )
        check(overflow <= 1, f"高级页邮箱面板出现页面横滚 {overflow}px")
        advanced_panel.get_by_text("邮箱转发注意事项（首次配置必看）").click()
        notes_text = advanced_panel.locator(".forward-notes").inner_text()
        check(
            "cf_account_email" in notes_text
            and "停用 Email Routing" in notes_text
            and "WebUI 目前只配置 catch-all" not in notes_text
            and "第一个域名也不例外" not in notes_text,
            "邮箱转发注意事项未同步新边界",
        )
        page.screenshot(
            path=os.path.join(shots, "email_advanced_1440.png"),
            full_page=True,
        )

        # ---- 配置向导：默认账号注册邮箱、未验证阻断与添加快捷入口 ----
        timer.mark("配置向导：账号邮箱默认值、验证阻断与添加快捷入口。")
        page.get_by_role("link", name="配置向导", exact=True).click()
        page.wait_for_function(
            "window.location.pathname === '/advanced/provision'", timeout=10_000
        )
        page.wait_for_selector("text=域名配置向导", timeout=10_000)
        provision_panel = page.locator("section.panel").filter(
            has_text="域名配置向导"
        )
        provision_account = provision_panel.locator("select").first
        if provision_account.input_value() != "t1":
            provision_account.select_option("t1")

        email_control["account_email"] = "prov-auto@example.com"
        email_control["auto_verify_account_email"] = True
        requests_before_prov = len(email_control["requests"])
        page.goto(base + "/advanced/provision", wait_until="domcontentloaded")
        page.wait_for_selector("text=域名配置向导", timeout=10_000)
        provision_panel = page.locator("section.panel").filter(
            has_text="域名配置向导"
        )
        provision_account = provision_panel.locator("select").first
        if provision_account.input_value() != "t1":
            provision_account.select_option("t1")
        provision_target = provision_panel.locator("label.field").filter(
            has_text="邮箱转发目标"
        ).locator("select")
        provision_target.locator(
            'option[value="prov-auto@example.com"]'
        ).wait_for(state="attached", timeout=10_000)
        page.wait_for_function(
            "() => { const sel = [...document.querySelectorAll('section.panel select')].find((s) => s.closest('label')?.textContent?.includes('邮箱转发目标')); return sel?.value === 'prov-auto@example.com'; }",
            timeout=10_000,
        )
        preview_button = provision_panel.get_by_role("button", name="预览配置")
        check(
            preview_button.is_disabled(),
            "配置向导账号注册邮箱未验证时仍可预览",
        )
        check(
            provision_panel.get_by_text(
                "尚未在目标地址列表中"
            ).first.is_visible(),
            "配置向导未说明账号注册邮箱未添加",
        )
        check(
            len(email_requests("/addresses", "POST", requests_before_prov)) == 0,
            "配置向导加载时不应自动添加账号注册邮箱",
        )
        provision_panel.get_by_role("button", name="刷新验证状态").wait_for(
            state="visible", timeout=5_000
        )
        provision_panel.get_by_role("button", name="添加账号邮箱").click()
        provision_panel.get_by_text(
            "已添加账号注册邮箱，Cloudflare 已自动标记验证通过。"
        ).wait_for(state="visible", timeout=10_000)
        check(
            not preview_button.is_disabled(),
            "配置向导添加并验证账号注册邮箱后仍阻断",
        )
        check(
            provision_target.input_value() == "prov-auto@example.com",
            "配置向导添加后未保持选中账号注册邮箱",
        )

        # 待验证场景：添加后仍阻断并可刷新。
        email_control["account_email"] = "prov-pending@example.com"
        email_control["auto_verify_account_email"] = False
        page.goto(base + "/advanced/provision", wait_until="domcontentloaded")
        page.wait_for_selector("text=域名配置向导", timeout=10_000)
        provision_panel = page.locator("section.panel").filter(
            has_text="域名配置向导"
        )
        provision_account = provision_panel.locator("select").first
        if provision_account.input_value() != "t1":
            provision_account.select_option("t1")
        provision_target = provision_panel.locator("label.field").filter(
            has_text="邮箱转发目标"
        ).locator("select")
        provision_target.locator(
            'option[value="prov-pending@example.com"]'
        ).wait_for(state="attached", timeout=10_000)
        page.wait_for_function(
            "() => { const sel = [...document.querySelectorAll('section.panel select')].find((s) => s.closest('label')?.textContent?.includes('邮箱转发目标')); return sel?.value === 'prov-pending@example.com'; }",
            timeout=10_000,
        )
        preview_button = provision_panel.get_by_role("button", name="预览配置")
        check(preview_button.is_disabled(), "待验证账号注册邮箱应阻断预览")
        provision_panel.get_by_role("button", name="添加账号邮箱").click()
        provision_panel.get_by_text(
            "已添加目标邮箱，Cloudflare 已发送验证邮件"
        ).wait_for(state="visible", timeout=10_000)
        check(preview_button.is_disabled(), "账号注册邮箱待验证时不应解除阻断")
        check(
            "尚未验证" in provision_panel.inner_text(),
            "配置向导未提示账号注册邮箱待验证",
        )
        provision_panel.get_by_role("button", name="刷新验证状态").click()
        provision_panel.get_by_text("仍未验证").wait_for(
            state="visible", timeout=10_000
        )
        check(preview_button.is_disabled(), "刷新后仍待验证时不应解除阻断")
    finally:
        page.close()
        email_addresses[:] = saved_addresses
        email_status.clear()
        email_status.update(saved_status)
        email_control.clear()
        email_control.update(saved_control)
        if email_errors:
            raise AssertionError("; ".join(email_errors[:6]))
