# -*- coding: utf-8 -*-
"""域名管理页发送到网站拨测：加入清单、立即拨测、加入并拨测与来源标记。"""

from __future__ import annotations

import os
import time


def run(ctx) -> None:
    ZONES = ctx.ZONES
    api = ctx.api
    base = ctx.base
    browser = ctx.browser
    directory_state = ctx.directory_state
    errors = ctx.errors
    shots = ctx.shots
    site_probe_state = ctx.site_probe_state
    timer = ctx.timer

    timer.mark("域名管理页联动：发送到拨测三种动作、预览、单次出口与来源标记。")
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
        {
            "name": "linked-c.example.com",
            "status": "active",
            "id": "zlc",
            "name_servers": ["ns1.linked-c.example.com", "ns2.linked-c.example.com"],
        },
    ]
    ZONES["total"] = len(ZONES["items"])
    directory_state["revision"] += 1
    directory_state["sync"] = None
    directory_state["zone_map"] = {}
    directory_state["account_state"] = {}
    site_probe_state["items"].clear()
    site_probe_state["histories"].clear()
    site_probe_state["runs"].clear()
    site_probe_state["active_run_id"] = None
    site_probe_state["active_single_run_ids"].clear()
    site_probe_state["latest_run"] = None
    site_probe_state["seq"] = 0
    site_probe_state["run_seq"] = 0
    site_probe_state["run_scenario"] = "normal"
    site_probe_state["proxies"] = []
    site_probe_state["proxy_seq"] = 0
    site_probe_state["requests"].clear()
    link_errors: list[str] = []
    link_page = browser.new_page(viewport={"width": 1440, "height": 1000})
    link_page.on(
        "pageerror",
        lambda exc: link_errors.append(f"link pageerror: {exc}"),
    )
    link_page.route("**/api/v1/**", api)

    def open_send_dialog(hosts: list[str]):
        link_page.goto(f"{base}/zones", wait_until="domcontentloaded")
        link_page.wait_for_selector("[data-zones-page]", timeout=10_000)
        link_page.wait_for_function(
            f"document.querySelectorAll('[data-zone-row]').length === {len(ZONES['items'])}",
            timeout=10_000,
        )
        if link_page.locator(".zones-bulk-bar").count():
            clear_button = link_page.locator(".zones-bulk-bar").get_by_role(
                "button", name="清除选择", exact=True
            )
            if clear_button.count():
                clear_button.click()
                link_page.wait_for_selector(
                    ".zones-bulk-bar", state="detached", timeout=5_000
                )
        for host in hosts:
            link_page.locator(
                f'[data-zone-row="{host}"] input[type="checkbox"]'
            ).check()
        link_page.locator(".zones-bulk-bar").get_by_role(
            "button", name="发送到拨测", exact=True
        ).click()
        dialog = link_page.locator(".add-to-probes-modal")
        dialog.wait_for(timeout=10_000)
        dialog.locator(".site-probe-send-preview .status-pill").first.wait_for(
            timeout=5_000
        )
        return dialog

    # 1) 加入清单（默认动作）：只加入、不拨测、来源标记 Cloudflare · t1
    dialog = open_send_dialog(["linked-a.example.com", "linked-b.example.com"])
    if "发送到网站拨测" not in dialog.inner_text():
        raise AssertionError("发送到拨测弹窗标题缺失")
    if "Cloudflare · t1" not in dialog.inner_text():
        raise AssertionError("发送到拨测弹窗未展示来源标签")
    if "将新增 2" not in dialog.inner_text() or "已在清单 0" not in dialog.inner_text():
        raise AssertionError(f"加入清单预览统计异常: {dialog.inner_text()}")
    if "不会立即拨测" not in dialog.inner_text():
        raise AssertionError("加入清单确认未说明仅加入清单")
    if "linked-a.example.com" not in dialog.inner_text():
        raise AssertionError("发送弹窗未列出所选域名")
    dialog.get_by_role("button", name="加入清单", exact=True).click()
    dialog.locator(".site-probe-import-result").wait_for(timeout=5_000)
    result_text = dialog.inner_text()
    if "新增 2" not in result_text or "已存在 0" not in result_text:
        raise AssertionError(f"加入拨测结果统计异常: {result_text}")
    if site_probe_state["runs"]:
        raise AssertionError("加入清单不应创建拨测轮次")
    link_page.screenshot(path=os.path.join(shots, "zones_add_to_probes_1440.png"))
    # 记住的是出口配置页签时，“打开网站拨测”仍应直接进入站点清单。
    link_page.evaluate("localStorage.setItem('cf-site-probes-tab', 'egress')")
    dialog.locator("[data-open-site-probes]").click()
    link_page.wait_for_function(
        "window.location.pathname === '/probes' && window.location.search === ''",
        timeout=10_000,
    )
    link_page.wait_for_selector("[data-site-probes-page]", timeout=10_000)
    if (
        link_page.locator('[data-site-probe-tab="sites"]').get_attribute(
            "aria-selected"
        )
        != "true"
        or link_page.evaluate("localStorage.getItem('cf-site-probes-tab')")
        != "sites"
    ):
        raise AssertionError("打开网站拨测未进入站点清单页签")
    link_page.wait_for_selector(
        '[data-site-row="linked-a.example.com"]', timeout=10_000
    )
    link_page.wait_for_selector(
        '[data-site-row="linked-b.example.com"]', timeout=10_000
    )
    row_a = link_page.locator('[data-site-row="linked-a.example.com"]').inner_text()
    if "Cloudflare · t1" not in row_a:
        raise AssertionError(f"站点清单未显示来源标签: {row_a}")
    linked_a = next(
        item
        for item in site_probe_state["items"]
        if item["host"] == "linked-a.example.com"
    )
    if linked_a["source"] != "cloudflare" or linked_a["source_label"] != "Cloudflare · t1":
        raise AssertionError(f"加入清单来源标记异常: {linked_a}")

    # 2) 立即拨测：不新增站点；已在清单站点更新最新结果与历史；单次直连生效
    dialog = open_send_dialog(["linked-a.example.com", "linked-c.example.com"])
    if "将新增 1" not in dialog.inner_text() or "已在清单 1" not in dialog.inner_text():
        raise AssertionError(f"立即拨测预览统计异常: {dialog.inner_text()}")
    dialog.locator('.site-probe-send-action:has(input[value="run"])').click()
    if "不会把这些域名加入站点清单" not in dialog.inner_text():
        raise AssertionError("立即拨测说明未注明不加入清单")
    dialog.locator("#add-to-probes-egress").select_option("direct")
    dialog.get_by_role("button", name="立即拨测", exact=True).click()
    dialog.locator("[data-site-probe-import-result]").wait_for(timeout=5_000)
    if "已发起一次性拨测" not in dialog.inner_text():
        raise AssertionError(f"立即拨测结果提示异常: {dialog.inner_text()}")
    if len(site_probe_state["items"]) != 2:
        raise AssertionError("立即拨测不应新增站点清单")
    run_records = list(site_probe_state["runs"].values())
    if len(run_records) != 1:
        raise AssertionError("立即拨测未创建轮次记录")
    run_snapshot = run_records[0]["snapshot"]
    if (
        run_snapshot["scope"] != "hosts"
        or run_snapshot["egress_override"] != "direct"
        or run_snapshot["total"] != 2
    ):
        raise AssertionError(f"一次性轮次快照异常: {run_snapshot}")
    by_host = {item["host"]: item for item in run_snapshot["items"]}
    if by_host["linked-a.example.com"]["site_id"] != linked_a["id"]:
        raise AssertionError("已在清单主机未关联站点 ID")
    if by_host["linked-c.example.com"]["site_id"] is not None:
        raise AssertionError("未入清单主机应保持 site_id 为空")
    dialog.locator("[data-open-site-probes]").click()
    link_page.wait_for_function(
        "window.location.pathname === '/probes'", timeout=10_000
    )
    link_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="done"]', timeout=10_000
    )
    link_page.wait_for_function(
        "document.querySelector('[data-site-row=\"linked-a.example.com\"]')?.getAttribute('data-site-verdict') === 'ok'",
        timeout=10_000,
    )
    if any(
        item["host"] == "linked-c.example.com" for item in site_probe_state["items"]
    ):
        raise AssertionError("立即拨测后 linked-c 不应进入站点清单")
    if not linked_a.get("latest_result"):
        raise AssertionError("已在清单站点未更新最新结果")
    if len(site_probe_state["histories"].get(linked_a["id"], [])) != 1:
        raise AssertionError("已在清单站点未写入历史")
    link_page.locator("[data-site-probe-run] .site-probe-run-actions button", has_text="关闭").last.click()
    link_page.wait_for_selector("[data-site-probe-run]", state="detached", timeout=5_000)

    # 3) 加入并拨测：先补新增站点（不重复已存在），再对所选主机发起拨测
    dialog = open_send_dialog(["linked-a.example.com", "linked-c.example.com"])
    if "将新增 1" not in dialog.inner_text() or "已在清单 1" not in dialog.inner_text():
        raise AssertionError("加入并拨测预览统计异常")
    dialog.locator('.site-probe-send-action:has(input[value="join-run"])').click()
    if "先加入未存在站点" not in dialog.inner_text():
        raise AssertionError("加入并拨测说明异常")
    dialog.get_by_role("button", name="加入并拨测", exact=True).click()
    dialog.locator(".site-probe-import-result").first.wait_for(timeout=5_000)
    # 等待两个顺序请求完成：批量导入（新增 1）与创建轮次（2 个主机）
    start = time.time()
    while time.time() - start < 5:
        done = any(
            record["snapshot"].get("scope") == "hosts"
            and record["snapshot"].get("total") == 2
            and record["run_id"] != run_snapshot["run_id"]
            for record in site_probe_state["runs"].values()
        )
        if done:
            break
        link_page.wait_for_timeout(30)
    if len(site_probe_state["items"]) != 3:
        raise AssertionError("加入并拨测后新增站点数量异常")
    linked_c = next(
        item
        for item in site_probe_state["items"]
        if item["host"] == "linked-c.example.com"
    )
    if linked_c["source"] != "cloudflare" or linked_c["source_label"] != "Cloudflare · t1":
        raise AssertionError(f"加入并拨测新站来源标记异常: {linked_c}")
    run_after = list(site_probe_state["runs"].values())
    second_run = next(
        record["snapshot"]
        for record in run_after
        if record["run_id"] != run_snapshot["run_id"]
    )
    if second_run["total"] != 2 or second_run["scope"] != "hosts":
        raise AssertionError(f"加入并拨测轮次范围异常: {second_run}")
    if {item["host"] for item in second_run["items"]} != {
        "linked-a.example.com",
        "linked-c.example.com",
    }:
        raise AssertionError("加入并拨测主机集合异常")
    dialog.locator("[data-open-site-probes]").click()
    link_page.wait_for_function(
        "window.location.pathname === '/probes'", timeout=10_000
    )
    link_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="done"]', timeout=10_000
    )
    link_page.wait_for_selector(
        '[data-site-row="linked-c.example.com"]', timeout=10_000
    )
    if "Cloudflare · t1" not in link_page.locator(
        '[data-site-row="linked-c.example.com"]'
    ).inner_text():
        raise AssertionError("加入并拨测后列表未显示来源标签")
    link_page.close()
    ZONES["items"] = previous_zones
    ZONES["total"] = len(ZONES["items"])
    directory_state["revision"] += 1
    if link_errors:
        errors.extend(link_errors[:3])
