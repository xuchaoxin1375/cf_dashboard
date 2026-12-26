# -*- coding: utf-8 -*-
"""域名管理页勾选并加入网站拨测清单联动。"""

from __future__ import annotations

import os


def run(ctx) -> None:
    ZONES = ctx.ZONES
    api = ctx.api
    base = ctx.base
    browser = ctx.browser
    directory_state = ctx.directory_state
    errors = ctx.errors
    shots = ctx.shots
    timer = ctx.timer

    timer.mark('域名管理页联动：勾选域名 -> 加入拨测清单 -> 打开网站拨测。')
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
    link_page.goto(f"{base}/zones", wait_until="domcontentloaded")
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
