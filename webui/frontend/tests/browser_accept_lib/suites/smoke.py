# -*- coding: utf-8 -*-
"""核心链路冒烟：落地页、账号与域名选择、域名详情与查找入口。"""

from __future__ import annotations


def run(ctx) -> None:
    api = ctx.api
    base = ctx.base
    browser = ctx.browser
    errors = ctx.errors
    pick_account = ctx.pick_account
    pick_zone = ctx.pick_zone
    open_zones_tool = ctx.open_zones_tool
    click_zone_row_action = ctx.click_zone_row_action
    timer = ctx.timer

    timer.mark("smoke")
    smoke_errors: list[str] = []
    smoke_page = browser.new_page(
        viewport={"width": 1440, "height": 1000}
    )
    smoke_page.on(
        "pageerror",
        lambda exc: smoke_errors.append(f"smoke pageerror: {exc}"),
    )

    def smoke_on_console(msg) -> None:
        if msg.type == "error" and "Failed to load resource" not in msg.text:
            smoke_errors.append(f"smoke console-{msg.type}: {msg.text}")

    smoke_page.on("console", smoke_on_console)
    smoke_page.route("**/api/v1/**", api)
    try:
        smoke_page.goto(base, wait_until="domcontentloaded")
        smoke_page.wait_for_selector("[data-account-picker]", timeout=10_000)
        if smoke_page.evaluate("window.location.pathname") != "/zones":
            raise AssertionError("冒烟：默认落地页应重定向到 /zones")
        pick_account(smoke_page)
        pick_zone(smoke_page)
        click_zone_row_action(smoke_page, "example.com", "detail")
        smoke_page.wait_for_selector(
            "[data-zone-detail-page]", timeout=10_000
        )
        smoke_page.wait_for_selector(
            ".zone-detail-page .records-table tbody tr", timeout=10_000
        )
        smoke_page.locator("[data-zone-detail-back]").click()
        smoke_page.wait_for_selector(
            "[data-zone-detail-page]", state="detached", timeout=10_000
        )
        smoke_page.wait_for_selector("[data-zones-page]", timeout=10_000)
        open_zones_tool(smoke_page, "[data-find-trigger]")
        smoke_page.wait_for_selector("[data-find-dialog]", timeout=10_000)
    finally:
        smoke_page.close()
    if smoke_errors:
        errors.extend(smoke_errors[:3])
