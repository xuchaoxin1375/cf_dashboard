# -*- coding: utf-8 -*-
"""工作台与域名管理主流程：记录表、批量动作、查找、域名表与批量移除。"""

from __future__ import annotations

import csv
import io
import json
import os
import tempfile
import time
from datetime import datetime, timezone


def run(ctx) -> None:
    DETAIL_CSV_FIELDNAMES = ctx.DETAIL_CSV_FIELDNAMES
    OFFLINE_EMAIL_NOTE = ctx.OFFLINE_EMAIL_NOTE
    ZONES = ctx.ZONES
    account_scope_display = ctx.account_scope_display
    account_scope_options = ctx.account_scope_options
    activation_failures = ctx.activation_failures
    activation_requests = ctx.activation_requests
    api = ctx.api
    assert_table_baseline = ctx.assert_table_baseline
    base = ctx.base
    browser = ctx.browser
    bulk_update_posts = ctx.bulk_update_posts
    data_requests = ctx.data_requests
    errors = ctx.errors
    expected_resource_errors = ctx.expected_resource_errors
    open_zones_tool = ctx.open_zones_tool
    find_batch_cancel_posts = ctx.find_batch_cancel_posts
    find_batch_continue_posts = ctx.find_batch_continue_posts
    find_batch_posts = ctx.find_batch_posts
    find_batch_preview_posts = ctx.find_batch_preview_posts
    find_batch_state = ctx.find_batch_state
    held_routes = ctx.held_routes
    hold_paths = ctx.hold_paths
    job_posts = ctx.job_posts
    page = ctx.page
    pick_account = ctx.pick_account
    pick_zone = ctx.pick_zone
    record_posts = ctx.record_posts
    records_state = ctx.records_state
    select_account_scope = ctx.select_account_scope
    wait_for_animations = ctx.wait_for_animations
    shots = ctx.shots
    timer = ctx.timer
    wait_for_attr = ctx.wait_for_attr
    wait_for_layout = ctx.wait_for_layout
    wait_for_shot = ctx.wait_for_shot
    wait_for_theme = ctx.wait_for_theme
    zone_batch_state = ctx.zone_batch_state
    zone_delete_fail_zones = ctx.zone_delete_fail_zones
    zone_delete_requests = ctx.zone_delete_requests

    timer.mark("landing")
    page.goto(base, wait_until="domcontentloaded")
    page.wait_for_selector("[data-account-picker]", timeout=10_000)
    if page.evaluate("window.location.pathname") != "/zones":
        raise AssertionError("默认落地页应重定向到 /zones")
    if "选择账号" not in page.locator("[data-account-picker]").inner_text():
        raise AssertionError("账号不应默认选中")
    if "选择域名" not in page.locator("[data-zone-picker]").inner_text():
        raise AssertionError("域名不应默认选中")
    if any(path.endswith("/api/v1/zones") for _m, path in data_requests):
        raise AssertionError("默认加载不应读取账号域名列表")
    # 并行跑全部验收组时懒加载页面分块可能晚于顶栏壳层出现，等待页面就绪再断言。
    page.wait_for_selector("[data-zones-page]", timeout=10_000)
    if not page.locator("[data-zones-page]").is_visible():
        raise AssertionError("默认落地页应显示域名管理")
    if page.get_by_role("link", name="DNS 记录", exact=True).count() != 0:
        raise AssertionError("侧栏不应保留 DNS 记录入口")
    if page.locator(".brand").get_attribute("href") != "/zones":
        raise AssertionError("顶栏品牌链接应返回域名管理")
    if page.locator(".brand").get_attribute("aria-label") != "Cloudflare DNS 控制台，返回域名管理":
        raise AssertionError("顶栏品牌可访问名称未改为返回域名管理")
    domain_nav = page.locator(".sidebar [data-domain-nav]")
    if domain_nav.count() != 1 or not domain_nav.is_visible():
        raise AssertionError("侧栏应只有一个可见的域名顶层入口")
    if domain_nav.get_attribute("aria-current") != "page":
        raise AssertionError("域名管理页侧栏域名入口未激活")
    if (
        page.locator(
            ".sidebar [data-domain-menu], .sidebar [data-domain-add], .sidebar .nav-submenu, .sidebar .nav-sub, .sidebar .nav-sublink"
        ).count()
        != 0
    ):
        raise AssertionError("侧栏不应保留域名二级菜单或独立添加入口")
    if page.locator(".sidebar").get_by_text("添加域名", exact=True).count() != 0:
        raise AssertionError("侧栏不应保留添加域名入口")
    page.screenshot(path=os.path.join(shots, "zones_landing_1440.png"))
    page.locator("[data-add-zone]").click()
    page.wait_for_selector(".zone-add-modal", timeout=10_000)
    if any(path.endswith("/api/v1/zones") for _m, path in data_requests):
        raise AssertionError("从域名管理页添加域名不应读取已有域名列表")
    page.locator(".zone-add-modal .icon-button").click()
    page.wait_for_selector(
        ".zone-add-modal", state="detached", timeout=5_000
    )
    pick_account(page)
    if any(path.endswith("/api/v1/zones") for _m, path in data_requests):
        raise AssertionError("仅选择账号不应读取域名列表")
    pick_zone(page)
    if page.locator("[data-zone-detail-page]").count() != 0:
        raise AssertionError("顶栏选择域名不应自动打开域名详情")
    if page.locator(".sidebar .nav-link").count() < 3:
        raise AssertionError("全局侧栏导航项数量不符合预期")
    if page.locator(".app.rail").count() != 0:
        raise AssertionError("桌面首次访问侧栏应默认展开")
    if page.get_by_role("button", name="展开侧栏").count() != 0:
        raise AssertionError("顶栏不应保留重复的侧栏折叠按钮")
    expanded_width = page.locator(".sidebar").evaluate(
        "el => Math.round(el.getBoundingClientRect().width)"
    )
    if expanded_width < 240:
        raise AssertionError(f"桌面展开侧栏宽度异常: {expanded_width}")
    sidebar_gaps = page.evaluate(
        """() => {
          const groups = [...document.querySelectorAll('.sidebar .nav-group')];
          const link = groups[0]?.querySelector('.nav-link.active');
          const title = groups[1]?.querySelector('.nav-group-title');
          const first = groups[1]?.querySelector('.nav-link');
          if (!link || !title || !first) return null;
          const lr = link.getBoundingClientRect();
          const tr = title.getBoundingClientRect();
          const fr = first.getBoundingClientRect();
          const ts = getComputedStyle(title);
          return {
            above: Math.round(tr.top + parseFloat(ts.paddingTop) - lr.bottom),
            below: Math.round(fr.top - (tr.bottom - parseFloat(ts.paddingBottom))),
          };
        }"""
    )
    if not sidebar_gaps or sidebar_gaps["above"] < 8 or sidebar_gaps["below"] < 6:
        raise AssertionError(f"侧栏分组标题与相邻项间距不足: {sidebar_gaps}")
    page.screenshot(path=os.path.join(shots, "sidebar_expanded_1440.png"))
    timer.mark('切换器选中域名后焦点回到触发器；把焦点移回文档起点再验证 Tab 顺序。')
    # 切换器选中域名后焦点回到触发器；把焦点移回文档起点再验证 Tab 顺序。
    page.evaluate(
        "document.body.setAttribute('tabindex', '-1'); document.body.focus();"
    )
    page.keyboard.press("Tab")
    if not page.evaluate(
        "document.activeElement?.classList.contains('skip-link')"
    ):
        raise AssertionError("首个 Tab 未聚焦跳到主要内容")
    page.keyboard.press("Enter")
    page.wait_for_function("document.activeElement?.id === 'main'", timeout=5_000)
    if not page.evaluate("document.activeElement?.id === 'main'"):
        raise AssertionError("跳到主要内容未把焦点移到 main")
    page.locator("[data-account-picker]").click()
    page.wait_for_selector("[data-account-menu]", timeout=10_000)
    if page.locator('[data-resource-kind="account"]').count() != 1:
        raise AssertionError("账号数量不符合预期")
    page.keyboard.press("Escape")
    page.wait_for_selector(
        "[data-account-menu]", state="detached", timeout=5_000
    )
    if not page.evaluate(
        "document.activeElement === document.querySelector('[data-account-picker]')"
    ):
        raise AssertionError("账号选择器关闭后焦点未回到触发器")
    page.locator("[data-zone-picker]").click()
    page.wait_for_selector("[data-zone-menu]", timeout=10_000)
    if page.locator('[data-resource-kind="zone"]').count() != 2:
        raise AssertionError("域名数量不符合预期")
    page.keyboard.press("Escape")
    page.wait_for_selector(
        "[data-zone-menu]", state="detached", timeout=5_000
    )
    if not page.evaluate(
        "document.activeElement === document.querySelector('[data-zone-picker]')"
    ):
        raise AssertionError("域名选择器关闭后焦点未回到触发器")

    proxy_trigger = page.locator('[data-proxy-trigger="topbar"]')
    proxy_trigger.click()
    page.wait_for_selector("#proxy-settings-title", timeout=10_000)
    page.wait_for_function(
        'document.activeElement?.id === "proxy-add-url"',
        timeout=5_000,
    )
    page.keyboard.press("Escape")
    page.wait_for_selector(
        "#proxy-settings-title", state="detached", timeout=5_000
    )
    if not page.evaluate(
        'document.activeElement === document.querySelector(\'[data-proxy-trigger="topbar"]\')'
    ):
        raise AssertionError("代理设置弹窗关闭后焦点未回到顶栏徽标")

    timer.mark('新增但未保存：关闭应提示丢弃，且不影响当前生效配置。')
    # 新增但未保存：关闭应提示丢弃，且不影响当前生效配置。
    proxy_trigger.click()
    page.wait_for_selector("#proxy-settings-title", timeout=10_000)
    if page.locator(".proxy-table tbody tr").count() != 0:
        raise AssertionError("初始代理列表应为空")
    page.locator("#proxy-add-url").fill("http://127.0.0.1:7897")
    page.locator(".proxy-add-row").get_by_role("button", name="添加").click()
    if page.locator(".proxy-table tbody tr").count() != 1:
        raise AssertionError("添加代理后列表未更新")
    page.keyboard.press("Escape")
    if not page.get_by_text("再次关闭或按 Esc 将丢弃").is_visible():
        raise AssertionError("有未保存修改时关闭未提示")
    if "代理 0" not in proxy_trigger.inner_text():
        raise AssertionError("未保存的代理不应影响当前生效配置")
    page.keyboard.press("Escape")
    page.wait_for_selector(
        "#proxy-settings-title", state="detached", timeout=5_000
    )

    proxy_trigger.click()
    page.wait_for_selector("#proxy-settings-title", timeout=10_000)
    if page.locator(".proxy-table tbody tr").count() != 0:
        raise AssertionError("放弃修改后代理列表不应保留草稿")
    page.locator("#proxy-add-url").fill("socks5://127.0.0.1:1080")
    page.locator(".proxy-add-row").get_by_role("button", name="添加").click()
    if not page.get_by_text(
        "仅支持 http:// 或 https:// 代理"
    ).is_visible():
        raise AssertionError("非 http(s) 代理未在添加时拦截")

    for proxy_url in (
        "http://127.0.0.1:7897",
        "http://127.0.0.1:7898",
    ):
        page.locator("#proxy-add-url").fill(proxy_url)
        page.locator(".proxy-add-row").get_by_role(
            "button", name="添加"
        ).click()
    if page.locator(".proxy-table tbody tr").count() != 2:
        raise AssertionError("批量添加代理后列表数量不符")
    proxy_table = page.locator(".proxy-modal .proxy-table")
    proxy_headers = [
        text.strip() for text in proxy_table.locator("thead th").all_inner_texts()
    ]
    if proxy_headers != ["", "代理", "启用", "可用性", "操作"]:
        raise AssertionError(f"出口代理表头异常: {proxy_headers}")
    if "未选择代理" not in page.locator("[data-proxy-batch-bar]").inner_text():
        raise AssertionError("出口代理批量条默认状态异常")

    timer.mark("出口代理可用性：逐条加载动画、非阻塞与批量操作。")
    # 逐条检查：只锁当前条目，显示加载动画，其他操作保持可用。
    hold_paths.add("/api/v1/proxy/test")
    proxy_rows = page.locator(".proxy-modal .proxy-table tbody tr")
    proxy_rows.nth(0).locator("[data-proxy-test]").click()
    page.wait_for_selector(
        ".proxy-modal .proxy-availability.is-testing .spin", timeout=5_000
    )
    if proxy_rows.nth(1).locator("[data-proxy-test]").is_disabled():
        raise AssertionError("代理检查中不应锁定其他条目的检查按钮")
    if proxy_rows.nth(1).locator(".switch input").is_disabled():
        raise AssertionError("代理检查中不应锁定其他条目的开关")
    if page.locator("#proxy-add-url").is_disabled():
        raise AssertionError("代理检查中不应锁定新增输入框")
    if page.locator("[data-proxy-test-all]").is_disabled():
        raise AssertionError("代理检查中不应锁定测试全部按钮")
    held_test = held_routes.get("/api/v1/proxy/test") or []
    if len(held_test) != 1:
        raise AssertionError(f"逐条检查请求数量异常: {len(held_test)}")
    held_payload = json.loads(held_test[0].request.post_data or "{}")
    if len(held_payload.get("entries") or []) != 1 or held_payload["entries"][
        0
    ].get("url") != "http://127.0.0.1:7897":
        raise AssertionError(f"逐条检查请求内容异常: {held_payload}")
    held_routes.pop("/api/v1/proxy/test", None)
    hold_paths.discard("/api/v1/proxy/test")
    held_test[0].fulfill(
        status=200,
        content_type="application/json",
        body=json.dumps(
            {
                "results": [
                    {
                        "index": 0,
                        "id": "",
                        "ok": True,
                        "elapsed_ms": 21,
                        "error": "",
                    }
                ],
                "checked_at": datetime.now(timezone.utc).isoformat(
                    timespec="milliseconds"
                ),
            }
        ),
    )
    page.wait_for_function(
        "document.querySelector('.proxy-modal .proxy-table tbody tr .proxy-availability.is-ok')?.textContent?.includes('可用 · 21ms')",
        timeout=5_000,
    )
    if "未测试" not in proxy_rows.nth(1).locator(".proxy-availability").inner_text():
        raise AssertionError("未检查的代理行不应写入测试结果")
    page.locator("#proxy-add-url").fill("http://127.0.0.1:9999")
    page.locator(".proxy-add-row").get_by_role("button", name="添加").click()
    if proxy_rows.count() != 3:
        raise AssertionError("添加临时失败代理后列表数量异常")
    proxy_rows.nth(2).locator("[data-proxy-test]").click()
    page.wait_for_function(
        "document.querySelectorAll('.proxy-modal .proxy-table tbody tr .proxy-availability.is-bad').length === 1",
        timeout=5_000,
    )
    if (
        "不可用" not in proxy_rows.nth(2).inner_text()
        or "可用" not in proxy_rows.nth(0).inner_text()
    ):
        raise AssertionError("逐条可用性结果未保留")
    page.locator("[data-proxy-select-all]").check()
    if "已选 3 项" not in page.locator("[data-proxy-batch-bar]").inner_text():
        raise AssertionError("出口代理全选计数异常")
    page.locator("[data-proxy-batch-disable]").click()
    if page.locator(".proxy-table tbody tr .switch input:checked").count() != 0:
        raise AssertionError("批量停用出口代理失败")
    page.locator("[data-proxy-batch-enable]").click()
    if page.locator(".proxy-table tbody tr .switch input:checked").count() != 3:
        raise AssertionError("批量启用出口代理失败")
    page.locator("[data-proxy-batch-test]").click()
    page.wait_for_function(
        "document.querySelectorAll('.proxy-modal .proxy-table tbody tr .proxy-availability.is-ok, .proxy-modal .proxy-table tbody tr .proxy-availability.is-bad').length === 3",
        timeout=5_000,
    )
    page.locator("[data-proxy-batch-clear]").click()
    if "未选择代理" not in page.locator("[data-proxy-batch-bar]").inner_text():
        raise AssertionError("出口代理清除选择失败")
    proxy_rows.nth(2).locator("[data-proxy-select]").check()
    if "已选 1 项" not in page.locator("[data-proxy-batch-bar]").inner_text():
        raise AssertionError("出口代理单选计数异常")
    page.locator("[data-proxy-batch-delete]").click()
    if proxy_rows.count() != 2:
        raise AssertionError("批量删除出口代理失败")

    page.locator(".proxy-table tbody tr .switch").nth(1).click()
    page.locator(".proxy-master .switch").click()
    page.locator("#proxy-mode").select_option("failover")
    page.wait_for_function(
        "() => document.querySelector('.proxy-master input[type=checkbox]')?.checked === true"
        " && document.querySelectorAll('.proxy-table tbody tr .switch input[type=checkbox]')[1]?.checked === false",
        timeout=5_000,
    )
    if not page.locator(".proxy-master input[type=checkbox]").is_checked():
        raise AssertionError("总开关未打开")
    if page.locator(".proxy-table tbody tr .switch input").nth(1).is_checked():
        raise AssertionError("第二项单项开关未关闭")
    if not page.get_by_role("button", name="保存配置").is_enabled():
        raise AssertionError("有未保存修改时保存按钮应可用")
    page.screenshot(path=os.path.join(shots, "proxy_dialog_1440.png"))
    page.get_by_role("button", name="保存配置").click()
    page.wait_for_selector(
        "text=代理已启用：1/2 个（故障切换）", timeout=10_000
    )
    page.wait_for_selector(
        "#proxy-settings-title", state="detached", timeout=5_000
    )
    if "代理 1/2" not in proxy_trigger.inner_text():
        raise AssertionError("代理保存后顶栏数量未更新")

    proxy_trigger.click()
    page.wait_for_selector("#proxy-settings-title", timeout=10_000)
    if (
        "当前启用 1/2 · 故障切换"
        not in page.locator(".proxy-state").inner_text()
    ):
        raise AssertionError("代理弹窗当前状态未显示")
    if page.locator(".proxy-table tbody tr").count() != 2:
        raise AssertionError("已保存代理未在列表中保留")
    if not page.locator(".proxy-master input[type=checkbox]").is_checked():
        raise AssertionError("总开关状态未保留")
    if page.locator(".proxy-table tbody tr .switch input").nth(1).is_checked():
        raise AssertionError("单项关闭状态未保留")
    if page.locator("#proxy-add-url").input_value() != "":
        raise AssertionError("新增输入框不应回填已保存地址")
    page.screenshot(path=os.path.join(shots, "proxy_active_1440.png"))

    timer.mark('关闭总开关：列表与单项开关保留，但当前不生效。')
    # 关闭总开关：列表与单项开关保留，但当前不生效。
    page.locator(".proxy-master .switch").click()
    page.get_by_role("button", name="保存配置").click()
    page.wait_for_selector(
        "text=代理配置已保存：2 个（未启用）", timeout=10_000
    )
    page.wait_for_selector(
        "#proxy-settings-title", state="detached", timeout=5_000
    )
    if "代理 关" not in proxy_trigger.inner_text():
        raise AssertionError("总开关关闭后顶栏未显示关闭")

    proxy_trigger.click()
    page.wait_for_selector("#proxy-settings-title", timeout=10_000)
    if (
        "当前关闭（已保存 2 个）"
        not in page.locator(".proxy-state").inner_text()
    ):
        raise AssertionError("总开关关闭后已保存代理未保留")
    if page.locator(".proxy-table tbody tr").count() != 2:
        raise AssertionError("总开关关闭后代理列表丢失")
    if page.locator(".proxy-master input[type=checkbox]").is_checked():
        raise AssertionError("总开关关闭状态未保留")
    page.screenshot(path=os.path.join(shots, "proxy_saved_off_1440.png"))

    page.locator(".proxy-master .switch").click()
    page.locator(".proxy-table tbody tr .switch").nth(1).click()
    page.get_by_role("button", name="保存配置").click()
    page.wait_for_selector(
        "text=代理已启用：2/2 个（故障切换）", timeout=10_000
    )
    page.wait_for_selector(
        "#proxy-settings-title", state="detached", timeout=5_000
    )
    if "代理 2/2" not in proxy_trigger.inner_text():
        raise AssertionError("重新启用后顶栏数量未更新")

    proxy_trigger.click()
    page.wait_for_selector("#proxy-settings-title", timeout=10_000)
    page.get_by_role("button", name="清空列表").click()
    if page.locator(".proxy-table tbody tr").count() != 0:
        raise AssertionError("清空列表未清空草稿")
    page.get_by_role("button", name="保存配置").click()
    page.wait_for_selector("text=代理配置已清空", timeout=10_000)
    page.wait_for_selector(
        "#proxy-settings-title", state="detached", timeout=5_000
    )
    if "代理 0" not in proxy_trigger.inner_text():
        raise AssertionError("清空代理后顶栏数量未更新")
    if not any(
        method == "PUT" and path.endswith("/api/v1/proxy")
        for method, path in data_requests
    ):
        raise AssertionError("代理设置未提交 PUT 请求")

    # 测试进行中删除条目：迟到结果不写回，关闭弹窗不产生页面错误。
    proxy_trigger.click()
    page.wait_for_selector("#proxy-settings-title", timeout=10_000)
    page.locator("#proxy-add-url").fill("http://127.0.0.1:7897")
    page.locator(".proxy-add-row").get_by_role(
        "button", name="添加"
    ).click()
    hold_paths.add("/api/v1/proxy/test")
    late_row = page.locator(".proxy-modal .proxy-table tbody tr").first
    late_row.locator("[data-proxy-test]").click()
    page.wait_for_selector(
        ".proxy-modal .proxy-availability.is-testing .spin", timeout=5_000
    )
    late_row.locator("[data-proxy-delete]").click()
    if page.locator(".proxy-modal .proxy-table tbody tr").count() != 0:
        raise AssertionError("测试进行中删除代理失败")
    late_held = held_routes.pop("/api/v1/proxy/test", [])
    hold_paths.discard("/api/v1/proxy/test")
    if len(late_held) != 1:
        raise AssertionError(f"测试进行中删除时挂起请求数量异常: {len(late_held)}")
    late_held[0].fulfill(
        status=200,
        content_type="application/json",
        body=json.dumps(
            {
                "results": [
                    {
                        "index": 0,
                        "id": "",
                        "ok": True,
                        "elapsed_ms": 19,
                        "error": "",
                    }
                ],
                "checked_at": datetime.now(timezone.utc).isoformat(
                    timespec="milliseconds"
                ),
            }
        ),
    )
    page.wait_for_timeout(150)
    if page.locator(".proxy-modal .proxy-table tbody tr").count() != 0:
        raise AssertionError("迟到测试结果不应恢复已删除代理")
    page.keyboard.press("Escape")
    page.wait_for_selector(
        "#proxy-settings-title", state="detached", timeout=5_000
    )

    timer.mark('从域名管理行“详情”进入二级详情页；面包屑与顶栏范围同步。')
    # 从域名管理行“详情”进入二级详情页；面包屑与顶栏范围同步。
    page.locator(".zones-search input").fill("example.com")
    page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 1", timeout=5_000
    )
    ctx.click_zone_row_action(page, "example.com", "detail")
    page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    if page.evaluate("window.location.pathname") != "/zones/t1/example.com":
        raise AssertionError(
            f"域名详情路由异常: {page.evaluate('window.location.pathname')}"
        )
    breadcrumb_text = page.locator(".zone-detail-breadcrumb").inner_text()
    if "域名管理" not in breadcrumb_text or "example.com" not in breadcrumb_text:
        raise AssertionError(f"详情页面包屑异常: {breadcrumb_text}")
    page.wait_for_function(
        "document.querySelectorAll('.zone-detail-page .records-table tbody tr').length === 3",
        timeout=10_000,
    )
    if "共 3 条" not in page.locator(".zone-detail-page .records-footer span").first.inner_text():
        raise AssertionError("记录总数未正确显示")
    if not page.evaluate(
        "document.activeElement?.id === 'zone-detail-title'"
    ):
        raise AssertionError("域名详情页初始焦点应落在页面标题")
    if page.locator(".zone-detail-page [role=tab]").count() != 0:
        raise AssertionError("域名详情页不应设置页签栏")
    if page.locator(".zone-detail-page .records-table tbody input[type=checkbox]").count() != 3:
        raise AssertionError("记录表缺少选择复选框")

    check_cell = page.locator(".zone-detail-page .records-table tbody .check-cell").first
    if check_cell.evaluate("el => getComputedStyle(el).textOverflow") != "clip":
        raise AssertionError("复选框单元格仍在用省略号，会在右侧显示小点")

    records_before_sort = sum(
        1
        for method, path in data_requests
        if method == "GET" and path.endswith("/api/v1/records")
    )
    name_header = page.locator(".zone-detail-page .records-table thead th").filter(
        has=page.get_by_role("button", name="名称", exact=True)
    ).first
    name_button = name_header.get_by_role("button", name="名称", exact=True)
    if name_header.get_attribute("aria-sort") != "none":
        raise AssertionError("初始未排序时 aria-sort 应为 none")
    if page.locator(".zone-detail-page .sort-select").is_visible():
        raise AssertionError("桌面表头存在时不应重复显示工具栏排序下拉")
    name_header_selector = (
        '.zone-detail-page .records-table thead th[data-column-key="name"]'
    )
    name_button.click()
    wait_for_attr(page, name_header_selector, "aria-sort", "ascending")
    if name_header.get_attribute("aria-sort") != "ascending":
        raise AssertionError("第一次点击排序应为升序")
    page.screenshot(path=os.path.join(shots, "records_sorted_asc_1440.png"))
    name_button.click()
    wait_for_attr(page, name_header_selector, "aria-sort", "descending")
    if name_header.get_attribute("aria-sort") != "descending":
        raise AssertionError("第二次点击排序应为降序")
    name_button.click()
    wait_for_attr(page, name_header_selector, "aria-sort", "ascending")
    if name_header.get_attribute("aria-sort") != "ascending":
        raise AssertionError("第三次点击排序应切回升序（两态，不回未排序）")
    page.get_by_role("button", name="重置排序").click()
    wait_for_attr(page, name_header_selector, "aria-sort", "none")
    if name_header.get_attribute("aria-sort") != "none":
        raise AssertionError("重置排序后 aria-sort 应回到 none")
    records_after_sort = sum(
        1
        for method, path in data_requests
        if method == "GET" and path.endswith("/api/v1/records")
    )
    if records_after_sort != records_before_sort:
        raise AssertionError(
            "排序触发了记录接口请求，未使用本地数据"
        )

    resize_handle = page.locator('.zone-detail-page .col-resizer[data-column="name"]')
    name_th = page.locator(".zone-detail-page .records-table thead th").nth(1)
    width_before = name_th.bounding_box()["width"]
    resize_handle.focus()
    page.keyboard.press("ArrowRight")
    wait_for_layout(page)
    width_after = name_th.bounding_box()["width"]
    if width_after < width_before + 7:
        raise AssertionError(
            f"方向键未增加列宽: {width_before} -> {width_after}"
        )
    saved_width = json.loads(
        page.evaluate("localStorage.getItem('cf-records-cols')")
    )["widths"]["name"]
    if saved_width != round(width_after):
        raise AssertionError(
            f"列宽未持久化: 实际 {width_after}，存储 {saved_width}"
        )
    resize_handle.focus()
    page.keyboard.press("Enter")
    wait_for_layout(page)
    if abs(name_th.bounding_box()["width"] - 220) > 1:
        raise AssertionError("Enter 未把列宽恢复默认")

    assert_table_baseline(page, ".zone-detail-page .records-table")

    timer.mark('列宽拖动按 Esc 取消并恢复拖动前宽度。')
    # 列宽拖动按 Esc 取消并恢复拖动前宽度。
    name_resizer = page.locator(
        '.zone-detail-page .records-table .col-resizer[data-column="name"]'
    )
    resizer_box = name_resizer.bounding_box()
    width_before_cancel = name_th.bounding_box()["width"]
    page.mouse.move(
        resizer_box["x"] + resizer_box["width"] / 2,
        resizer_box["y"] + resizer_box["height"] / 2,
    )
    page.mouse.down()
    page.mouse.move(resizer_box["x"] + 30, resizer_box["y"] + 10, steps=4)
    wait_for_layout(page)
    preview_width = name_th.bounding_box()["width"]
    if preview_width < width_before_cancel + 10:
        raise AssertionError(
            f"拖动列宽未即时预览: {width_before_cancel} -> {preview_width}"
        )
    preview_store = json.loads(
        page.evaluate("localStorage.getItem('cf-records-cols')")
    )
    if abs(preview_store["widths"]["name"] - width_before_cancel) > 1:
        raise AssertionError(f"拖动预览阶段不应写入列宽: {preview_store}")
    page.keyboard.press("Escape")
    page.mouse.up()
    wait_for_layout(page)
    if abs(name_th.bounding_box()["width"] - width_before_cancel) > 1:
        raise AssertionError(
            f"Esc 未取消列宽拖动: {width_before_cancel} -> {name_th.bounding_box()['width']}"
        )
    cancelled_store = json.loads(
        page.evaluate("localStorage.getItem('cf-records-cols')")
    )
    if abs(cancelled_store["widths"]["name"] - width_before_cancel) > 1:
        raise AssertionError(f"Esc 取消后存储列宽异常: {cancelled_store}")

    timer.mark('松手才提交列宽：预览阶段不写偏好，提交后界面与存储一致。')
    # 松手才提交列宽：预览阶段不写偏好，提交后界面与存储一致。
    page.mouse.move(
        resizer_box["x"] + resizer_box["width"] / 2,
        resizer_box["y"] + resizer_box["height"] / 2,
    )
    page.mouse.down()
    page.mouse.move(resizer_box["x"] + 30, resizer_box["y"] + 10, steps=4)
    wait_for_layout(page)
    dragged_width = name_th.bounding_box()["width"]
    drag_preview_store = json.loads(
        page.evaluate("localStorage.getItem('cf-records-cols')")
    )
    if abs(drag_preview_store["widths"]["name"] - width_before_cancel) > 1:
        raise AssertionError(f"列宽预览阶段不应提交存储: {drag_preview_store}")
    page.mouse.up()
    wait_for_layout(page)
    committed_store = json.loads(
        page.evaluate("localStorage.getItem('cf-records-cols')")
    )
    if round(dragged_width) != committed_store["widths"]["name"]:
        raise AssertionError(
            f"列宽松手提交值与预览不一致: {dragged_width} vs {committed_store['widths']['name']}"
        )
    name_resizer.focus()
    page.keyboard.press("Enter")
    wait_for_layout(page)
    if abs(name_th.bounding_box()["width"] - 220) > 1:
        raise AssertionError("恢复列宽后未回到默认 220")
    timer.mark('显示选项：显示列、列顺序、列宽三页签与恢复范围。')
    # 显示选项：显示列、列顺序、列宽三页签与恢复范围。
    display_trigger = page.locator(
        ".zone-detail-page .records-toolbar [data-table-display-trigger]"
    )
    display_trigger.click()
    panel = page.locator(".popover-panel.display-panel")
    panel.wait_for(state="visible", timeout=5_000)
    if panel.get_attribute("role") != "dialog":
        raise AssertionError("显示选项面板缺少 dialog 角色")
    wait_for_shot(ctx, page, 180)
    page.screenshot(path=os.path.join(shots, "records_display_panel_1440.png"))
    tab_labels = [
        text.strip()
        for text in panel.locator('[role="tab"]').all_inner_texts()
    ]
    if tab_labels != ["显示列", "列顺序", "列宽"]:
        raise AssertionError(f"显示选项页签异常: {tab_labels}")
    if (
        panel.get_by_role("tab", name="显示列", exact=True)
        .get_attribute("aria-selected")
        != "true"
    ):
        raise AssertionError("显示选项默认页签应为显示列")
    help_toggle = panel.locator(".display-help-toggle")
    if help_toggle.get_attribute("aria-expanded") != "false":
        raise AssertionError("显示选项操作说明默认应收起")
    if panel.locator(".display-guide").is_visible():
        raise AssertionError("显示选项操作说明默认不应展开")
    for label in ("恢复默认显示列", "恢复全部默认", "完成"):
        button = panel.get_by_role("button", name=label, exact=True)
        if button.locator("svg").count() != 1:
            raise AssertionError(f"显示选项按钮缺少图标: {label}")
    comment_checkbox = panel.locator(
        ".display-item", has_text="备注"
    ).locator("input[type=checkbox]")
    comment_checkbox.uncheck()
    page.wait_for_function(
        "() => !Array.from(document.querySelectorAll('.zone-detail-page .records-table thead th .th-label')).some((el) => el.textContent?.includes('备注'))",
        timeout=5_000,
    )
    if (
        page.locator(".zone-detail-page .records-table thead th .th-label")
        .filter(has_text="备注")
        .count()
        != 0
    ):
        raise AssertionError("隐藏备注列后表头仍存在")
    stored_hidden = json.loads(
        page.evaluate("localStorage.getItem('cf-records-cols')")
    )
    if stored_hidden["columns"].get("comment") is not False:
        raise AssertionError(f"列隐藏未持久化: {stored_hidden}")
    comment_checkbox.check()
    page.wait_for_function(
        "() => Array.from(document.querySelectorAll('.zone-detail-page .records-table thead th .th-label')).some((el) => el.textContent?.includes('备注'))",
        timeout=5_000,
    )
    if (
        page.locator(".zone-detail-page .records-table thead th .th-label")
        .filter(has_text="备注")
        .count()
        != 1
    ):
        raise AssertionError("重新显示备注列后表头缺失")

    panel.get_by_role("tab", name="列顺序", exact=True).click()
    order_default = page.locator(
        ".zone-detail-page .records-table thead th[data-column-key]"
    ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
    wait_for_shot(ctx, page, 160)
    page.screenshot(path=os.path.join(shots, "records_display_order_1440.png"))
    panel.get_by_role("button", name="下移名称", exact=True).click()
    order_moved = page.locator(
        ".zone-detail-page .records-table thead th[data-column-key]"
    ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
    if order_moved[:2] != ["type", "name"]:
        raise AssertionError(f"列顺序上移/下移未生效: {order_moved}")
    if "已将“名称”移动到第 2 列" not in panel.locator(
        '[role="status"]'
    ).inner_text():
        raise AssertionError("列顺序调整未播报")
    panel.get_by_role("button", name="恢复默认列顺序", exact=True).click()
    page.wait_for_function(
        "(expected) => JSON.stringify(Array.from(document.querySelectorAll('.zone-detail-page .records-table thead th[data-column-key]')).map((el) => el.dataset.columnKey)) === JSON.stringify(expected)",
        arg=order_default,
        timeout=5_000,
    )
    if (
        page.locator(".zone-detail-page .records-table thead th[data-column-key]")
        .evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
        != order_default
    ):
        raise AssertionError("恢复默认列顺序未生效")
    if not panel.get_by_role(
        "button", name="恢复默认列顺序", exact=True
    ).is_disabled():
        raise AssertionError("默认列顺序时恢复按钮应禁用")
    panel.get_by_role("tab", name="列宽", exact=True).click()
    if "方向键" in panel.inner_text():
        raise AssertionError("操作说明收起时不应显示键盘说明")
    help_toggle.click()
    if help_toggle.get_attribute("aria-expanded") != "true":
        raise AssertionError("操作说明点击后应展开")
    if "方向键" not in panel.locator(".display-guide").inner_text():
        raise AssertionError("列宽页签缺少键盘操作说明")
    help_toggle.click()
    if panel.locator(".display-guide").is_visible():
        raise AssertionError("操作说明再次点击应收起")
    if not panel.get_by_role(
        "button", name="恢复默认列宽", exact=True
    ).is_disabled():
        raise AssertionError("默认列宽时恢复按钮应禁用")

    # 列宽页签：最适合列宽、隐藏列禁用、全部自适应与双击分隔线。
    records_default_widths = json.loads(
        page.evaluate("localStorage.getItem('cf-records-cols')")
    )["widths"]
    panel.get_by_role("tab", name="显示列", exact=True).click()
    comment_checkbox.uncheck()
    page.wait_for_function(
        "() => !Array.from(document.querySelectorAll('.zone-detail-page .records-table thead th .th-label')).some((el) => el.textContent?.includes('备注'))",
        timeout=5_000,
    )
    panel.get_by_role("tab", name="列宽", exact=True).click()
    hidden_comment_row = panel.locator('[data-display-width-key="comment"]')
    hidden_comment_fit = panel.locator(
        '[data-display-fit-column="comment"]'
    )
    if (
        "（隐藏）" not in hidden_comment_row.inner_text()
        or not hidden_comment_fit.is_disabled()
        or "隐藏列不参与自适应"
        not in panel.locator(".display-fit-note").inner_text()
    ):
        raise AssertionError(
            f"隐藏列应标注并禁用最适合: {hidden_comment_row.inner_text()}"
        )
    records_fit_all = panel.locator("[data-display-fit-all]")
    records_fit_content = panel.locator(
        '[data-display-fit-column="content"]'
    )
    if records_fit_all.is_disabled() or records_fit_content.is_disabled():
        raise AssertionError("表格视图下最适合列宽入口不应禁用")
    records_fit_content.click()
    wait_for_layout(page)
    stored_after_content_fit = json.loads(
        page.evaluate("localStorage.getItem('cf-records-cols')")
    )["widths"]
    fitted_content_width = stored_after_content_fit["content"]
    records_content_header = page.locator(
        '.zone-detail-page .records-table thead th[data-column-key="content"]'
    )
    if (
        fitted_content_width != round(
            records_content_header.bounding_box()["width"]
        )
        or not (140 <= fitted_content_width < 280)
    ):
        raise AssertionError(
            f"单列最适合列宽结果异常: {fitted_content_width}, default={records_default_widths.get('content')}"
        )
    if stored_after_content_fit["comment"] != records_default_widths["comment"]:
        raise AssertionError("隐藏列宽度不应被自适应改写")
    if (
        f"{fitted_content_width}px"
        not in panel.locator('[data-display-width-key="content"]').inner_text()
        or "已按当前页内容将“内容”列宽设为"
        not in panel.locator('[role="status"]').inner_text()
    ):
        raise AssertionError("单列最适合列宽未更新面板值或未播报")
    content_cell_overflow = page.evaluate(
        """() => {
          const table = document.querySelector('.zone-detail-page .records-table');
          const headers = Array.from(table.querySelectorAll('thead th[data-column-key]'));
          const index = headers.findIndex((th) => th.dataset.columnKey === 'content');
          if (index < 0) return -1;
          let overflow = 0;
          for (const row of table.querySelectorAll('tbody tr')) {
            const cell = row.querySelectorAll(':scope > td')[index + 1];
            if (cell && cell.scrollWidth > cell.clientWidth + 1) overflow += 1;
          }
          return overflow;
        }"""
    )
    if content_cell_overflow != 0:
        raise AssertionError(
            f"最适合内容列宽后单元格内容仍被截断: {content_cell_overflow}"
        )
    panel.get_by_role("button", name="恢复默认列宽", exact=True).click()
    wait_for_layout(page)
    if (
        abs(records_content_header.bounding_box()["width"] - 280) > 1
        or not panel.get_by_role(
            "button", name="恢复默认列宽", exact=True
        ).is_disabled()
    ):
        raise AssertionError("恢复默认列宽后内容列宽未回到默认 280")
    records_fit_all.click()
    wait_for_layout(page)
    stored_after_all_fit = json.loads(
        page.evaluate("localStorage.getItem('cf-records-cols')")
    )["widths"]
    if (
        stored_after_all_fit["content"] != fitted_content_width
        or stored_after_all_fit["comment"] != records_default_widths["comment"]
    ):
        raise AssertionError(
            f"全部自适应应保持同列结果且不改隐藏列: {stored_after_all_fit}"
        )
    visible_width_issues = page.evaluate(
        """() => {
          const table = document.querySelector('.zone-detail-page .records-table');
          const headers = Array.from(table.querySelectorAll('thead th[data-column-key]'));
          const keys = headers.map((th) => th.dataset.columnKey);
          const issues = [];
          headers.forEach((th, index) => {
            const rendered = Math.round(th.getBoundingClientRect().width);
            const width = rendered;
            if (width <= 0) issues.push(`width:${keys[index]}`);
          });
          for (const row of table.querySelectorAll('tbody tr')) {
            const cells = row.querySelectorAll(':scope > td');
            for (let i = 0; i < headers.length; i += 1) {
              const cell = cells[i + 1];
              if (!cell || cell.scrollWidth > cell.clientWidth + 1) {
                issues.push(`cell:${keys[i] || i}`);
              }
            }
          }
          return issues;
        }"""
    )
    if visible_width_issues:
        raise AssertionError(
            f"全部自适应后可见列内容仍被截断: {visible_width_issues[:6]}"
        )
    if (
        "已按当前页内容自适应 5 个可见列"
        not in panel.locator('[role="status"]').inner_text()
    ):
        raise AssertionError("全部自适应未播报可见列数量")
    panel.get_by_role("tab", name="显示列", exact=True).click()
    comment_checkbox.check()
    page.wait_for_function(
        "() => Array.from(document.querySelectorAll('.zone-detail-page .records-table thead th .th-label')).some((el) => el.textContent?.includes('备注'))",
        timeout=5_000,
    )
    panel.get_by_role("tab", name="列宽", exact=True).click()
    if not panel.get_by_role(
        "button", name="恢复默认列宽", exact=True
    ).is_enabled():
        raise AssertionError("全部自适应后恢复默认列宽应可用")
    panel.get_by_role("button", name="恢复默认列宽", exact=True).click()
    wait_for_layout(page)
    if not panel.get_by_role(
        "button", name="恢复默认列宽", exact=True
    ).is_disabled():
        raise AssertionError("全部自适应后恢复默认列宽应回到禁用态")
    panel.get_by_role("button", name="完成", exact=True).click()
    panel.wait_for(state="detached", timeout=5_000)
    page.wait_for_function(
        "document.activeElement?.hasAttribute('data-table-display-trigger')",
        timeout=5_000,
    )
    if not page.evaluate(
        "document.activeElement?.hasAttribute('data-table-display-trigger')"
    ):
        raise AssertionError("完成关闭显示选项后焦点未回到触发按钮")

    timer.mark('Esc 关闭并回焦；点外部关闭不把焦点抢回触发按钮。')
    # Esc 关闭并回焦；点外部关闭不把焦点抢回触发按钮。
    display_trigger.click()
    panel.wait_for(state="visible", timeout=5_000)
    page.keyboard.press("Escape")
    panel.wait_for(state="detached", timeout=5_000)
    page.wait_for_function(
        "document.activeElement?.hasAttribute('data-table-display-trigger')",
        timeout=5_000,
    )
    if not page.evaluate(
        "document.activeElement?.hasAttribute('data-table-display-trigger')"
    ):
        raise AssertionError("Esc 关闭显示选项后焦点未回到触发按钮")
    display_trigger.click()
    panel.wait_for(state="visible", timeout=5_000)
    search_input = page.locator(".zone-detail-page .records-toolbar .search-field input")
    search_input.click()
    panel.wait_for(state="detached", timeout=5_000)
    if page.evaluate(
        "document.activeElement?.hasAttribute('data-table-display-trigger')"
    ):
        raise AssertionError("点外部关闭显示选项不应抢回焦点")

    # 双击列宽分隔线按当前页内容自适应；Enter 仍恢复默认。
    records_content_resizer = page.locator(
        '.zone-detail-page .records-table .col-resizer[data-column="content"]'
    )
    records_widths_before_dbl = json.loads(
        page.evaluate("localStorage.getItem('cf-records-cols')")
    )["widths"]
    records_order_before_dbl = page.locator(
        ".zone-detail-page .records-table thead th[data-column-key]"
    ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
    records_content_resizer.focus()
    page.keyboard.press("Enter")
    wait_for_layout(page)
    if abs(records_content_header.bounding_box()["width"] - 280) > 1:
        raise AssertionError("双击前 Enter 未把内容列宽恢复默认 280")
    records_content_resizer.dblclick()
    wait_for_layout(page)
    stored_after_dbl = json.loads(
        page.evaluate("localStorage.getItem('cf-records-cols')")
    )["widths"]
    if (
        stored_after_dbl["content"] != fitted_content_width
        or abs(records_content_header.bounding_box()["width"] - fitted_content_width)
        > 1
        or records_content_resizer.get_attribute("aria-valuenow")
        != str(fitted_content_width)
    ):
        raise AssertionError(
            f"双击分隔线未按当前页内容自适应: stored={stored_after_dbl['content']}, panel={fitted_content_width}"
        )
    if {
        key: value
        for key, value in stored_after_dbl.items()
        if key != "content"
    } != {
        key: value
        for key, value in records_widths_before_dbl.items()
        if key != "content"
    }:
        raise AssertionError("双击分隔线不应改写其他列宽")
    if (
        page.locator(
            ".zone-detail-page .records-table thead th[data-column-key]"
        ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
        != records_order_before_dbl
        or not page.evaluate(
            "document.activeElement?.classList.contains('col-resizer') && document.activeElement?.dataset.column === 'content'"
        )
    ):
        raise AssertionError("双击分隔线不应触发列序拖动或丢失焦点")
    if page.locator(
        '.zone-detail-page .records-table thead th[data-column-key="name"]'
    ).get_attribute("aria-sort") != "none":
        raise AssertionError("双击列宽分隔线不应触发排序")
    records_content_resizer.focus()
    page.keyboard.press("Enter")
    wait_for_layout(page)
    if (
        abs(records_content_header.bounding_box()["width"] - 280) > 1
        or json.loads(
            page.evaluate("localStorage.getItem('cf-records-cols')")
        )["widths"]["content"]
        != 280
    ):
        raise AssertionError("双击自适应后 Enter 未恢复内容列默认宽度")

    timer.mark('表头整格拖动调整列顺序：只改 columnOrder，不触发排序或列宽变化。')
    # 表头整格拖动调整列顺序：只改 columnOrder，不触发排序或列宽变化。
    widths_before_drag = json.loads(
        page.evaluate("localStorage.getItem('cf-records-cols')")
    )["widths"]
    name_key_th = page.locator(
        '.zone-detail-page .records-table thead th[data-column-key="name"]'
    )
    content_key_th = page.locator(
        '.zone-detail-page .records-table thead th[data-column-key="content"]'
    )
    name_box = name_key_th.bounding_box()
    content_box = content_key_th.bounding_box()
    start_x = name_box["x"] + name_box["width"] - 24
    start_y = name_box["y"] + name_box["height"] / 2
    end_x = content_box["x"] + content_box["width"] - 20
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(start_x + 12, start_y, steps=3)
    page.mouse.move(end_x, start_y, steps=8)
    page.mouse.up()
    page.wait_for_function(
        "() => Array.from(document.querySelectorAll('.zone-detail-page .records-table thead th[data-column-key]')).slice(0, 3).map((el) => el.dataset.columnKey).join(',') === 'type,content,name'",
        timeout=5_000,
    )
    dragged_order = page.locator(
        ".zone-detail-page .records-table thead th[data-column-key]"
    ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
    if dragged_order[:3] != ["type", "content", "name"]:
        raise AssertionError(f"表头拖动列顺序异常: {dragged_order}")
    stored_dragged = json.loads(
        page.evaluate("localStorage.getItem('cf-records-cols')")
    )
    if stored_dragged["columnOrder"][:3] != ["type", "content", "name"]:
        raise AssertionError("表头拖动列顺序未持久化")
    if stored_dragged["widths"] != widths_before_drag:
        raise AssertionError("表头拖动列顺序不应改变列宽")
    if name_key_th.get_attribute("aria-sort") != "none":
        raise AssertionError("表头拖动不应触发排序")
    display_trigger.click()
    panel.wait_for(state="visible", timeout=5_000)
    panel.get_by_role("tab", name="列顺序", exact=True).click()
    panel.get_by_role("button", name="恢复默认列顺序", exact=True).click()
    page.wait_for_function(
        "() => Array.from(document.querySelectorAll('.zone-detail-page .records-table thead th[data-column-key]')).map((el) => el.dataset.columnKey).join(',') === 'name,type,content,proxied,ttl,comment'",
        timeout=5_000,
    )
    if (
        page.locator(".zone-detail-page .records-table thead th[data-column-key]")
        .evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
        != ["name", "type", "content", "proxied", "ttl", "comment"]
    ):
        raise AssertionError("表头拖动后恢复默认列顺序失败")
    page.keyboard.press("Escape")
    panel.wait_for(state="detached", timeout=5_000)

    timer.mark('分页底栏：弹窗内固定在面板底部，含每页条数和页码按钮。')
    # 分页底栏：弹窗内固定在面板底部，含每页条数和页码按钮。
    records_footer = page.locator(".zone-detail-page .records-footer")
    if not records_footer.is_visible():
        raise AssertionError("DNS 记录分页底栏不可见")
    if records_footer.get_by_label("每页条数").input_value() != "50":
        raise AssertionError("DNS 记录分页底栏缺少每页条数选择")
    if records_footer.locator('.page-btn[aria-current="page"]').inner_text().strip() != "1":
        raise AssertionError("DNS 记录分页底栏缺少当前页按钮")
    wait_for_layout(page)
    panel_box = page.locator(".zone-detail-page .records-panel").bounding_box()
    footer_box = records_footer.bounding_box()
    if abs((footer_box["y"] + footer_box["height"]) - (panel_box["y"] + panel_box["height"])) > 3:
        raise AssertionError(
            f"弹窗内分页底栏未固定在面板底部: panel={panel_box} footer={footer_box}"
        )

    timer.mark('条件筛选：草稿隔离、应用、chips 移除与 Esc 丢弃草稿。')
    # 条件筛选：草稿隔离、应用、chips 移除与 Esc 丢弃草稿。
    condition_trigger = page.locator(".zone-detail-page .records-toolbar .filter-trigger")
    condition_trigger.click()
    condition_panel = page.locator(".popover-panel.filter-conditions-panel")
    condition_panel.wait_for(state="visible", timeout=5_000)
    wait_for_shot(ctx, page, 180)
    page.screenshot(path=os.path.join(shots, "records_condition_panel_1440.png"))
    if not condition_panel.get_by_role("button", name="应用筛选", exact=True).is_disabled():
        raise AssertionError("无有效条件时应用按钮应禁用")
    condition_panel.get_by_label("第 1 条筛选值").fill("www")
    condition_panel.get_by_role("button", name="应用筛选", exact=True).click()
    condition_panel.wait_for(state="detached", timeout=5_000)
    page.wait_for_function(
        "document.querySelectorAll('.zone-detail-page .records-table tbody tr').length === 1"
        " && !!document.querySelector('.zone-detail-page .records-table tbody tr')"
        " && document.querySelector('.zone-detail-page .records-table tbody tr').textContent.includes('www.example.com')",
        timeout=5_000,
    )
    if "1 项已生效" not in (condition_trigger.get_attribute("aria-label") or ""):
        raise AssertionError("条件筛选触发按钮未显示生效数量")
    chips_row = page.locator(".zone-detail-page .table-chips-row")
    if "名称 包含 www" not in chips_row.inner_text():
        raise AssertionError(f"条件 chips 文案异常: {chips_row.inner_text()}")
    chips_row.get_by_role(
        "button", name="移除筛选：名称 包含 www", exact=True
    ).click()
    page.wait_for_function(
        "document.querySelectorAll('.zone-detail-page .records-table tbody tr').length === 3",
        timeout=5_000,
    )
    if page.locator(".zone-detail-page .table-chips-row").count() != 0:
        raise AssertionError("清除条件后 chips 行未隐藏")
    condition_trigger.click()
    condition_panel = page.locator(".popover-panel.filter-conditions-panel")
    condition_panel.wait_for(state="visible", timeout=5_000)
    condition_panel.get_by_label("第 1 条筛选值").fill("api")
    page.keyboard.press("Escape")
    condition_panel.wait_for(state="detached", timeout=5_000)
    if page.locator(".zone-detail-page .records-table tbody tr").count() != 3:
        raise AssertionError("Esc 关闭条件面板不应应用草稿")
    if not page.locator("[data-zone-detail-page]").is_visible():
        raise AssertionError("Esc 关闭条件面板时不应离开域名详情页")
    page.screenshot(path=os.path.join(shots, "zone_detail_1440.png"))
    page.locator("[data-zone-detail-back]").click()
    page.wait_for_selector("[data-zone-detail-page]", state="detached", timeout=10_000)
    page.wait_for_selector("[data-zones-page]", timeout=10_000)
    page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 1", timeout=5_000
    )
    if page.locator(".zones-search input").input_value() != "example.com":
        raise AssertionError("面包屑返回域名管理后未恢复列表搜索条件")
    page.locator(".zones-search input").fill("")
    page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 2", timeout=5_000
    )
    wait_for_layout(page)

    # 直接打开详情深链：刷新可恢复，元信息从账号域名列表补全；顶栏切换域名导航到新详情。
    deep_page = browser.new_page(viewport={"width": 1440, "height": 900})
    deep_page.on("pageerror", lambda exc: errors.append(f"deep pageerror: {exc}"))
    deep_page.route("**/api/v1/**", api)
    try:
        deep_page.goto(base + "/zones/t1/example.com", wait_until="domcontentloaded")
        deep_page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
        deep_page.wait_for_selector(
            ".zone-detail-page .records-table tbody tr", timeout=10_000
        )
        if deep_page.locator("#zone-detail-title").inner_text().strip() != "example.com":
            raise AssertionError("深链打开详情页标题异常")
        detail_meta = deep_page.locator(".zone-detail-meta").inner_text()
        for expected in ("t1", "z1", "ns1.example.com", "ns2.example.com"):
            if expected not in detail_meta:
                raise AssertionError(f"深链打开详情页未补全元信息: {expected}")
        if "t1" not in deep_page.locator("[data-account-picker]").inner_text():
            raise AssertionError("深链打开详情页未同步顶栏账号")
        if "example.com" not in deep_page.locator("[data-zone-picker]").inner_text():
            raise AssertionError("深链打开详情页未同步顶栏域名")
        pick_zone(deep_page, "shop.example.net")
        deep_page.wait_for_function(
            "window.location.pathname === '/zones/t1/shop.example.net'", timeout=10_000
        )
        deep_page.wait_for_function(
            "document.querySelector('#zone-detail-title')?.textContent?.trim() === 'shop.example.net'",
            timeout=10_000,
        )
        deep_page.go_back(wait_until="domcontentloaded")
        deep_page.wait_for_function(
            "window.location.pathname === '/zones/t1/example.com'", timeout=10_000
        )
        deep_page.wait_for_function(
            "document.querySelector('#zone-detail-title')?.textContent?.trim() === 'example.com'",
            timeout=10_000,
        )
    finally:
        deep_page.close()

    page.get_by_role("button", name="切换到深色主题").click()
    wait_for_theme(page, "dark")
    wait_for_shot(ctx, page, 160)
    page.screenshot(path=os.path.join(shots, "zones_dark_1440.png"))
    page.get_by_role("button", name="切换到浅色主题").click()

    page.get_by_role("button", name="收起侧栏").click(
        position={"x": 18, "y": 19}
    )
    page.wait_for_function(
        "document.querySelector('.app.rail') !== null && document.querySelector('.sidebar')?.getAttribute('data-state') === 'rail' && Math.round(document.querySelector('.sidebar').getBoundingClientRect().width) <= 80 && Math.abs(document.querySelector('.main').getBoundingClientRect().x - 64) <= 0.5",
        timeout=5_000,
    )
    if page.locator(".app.rail").count() != 1:
        raise AssertionError("页脚收起侧栏失败")
    if page.locator(".sidebar").get_attribute("data-state") != "rail":
        raise AssertionError("手动收起后指针仍在 Rail 上，却立即弹回")
    rail_main_left = page.locator(".main").bounding_box()["x"]
    rail_width = page.locator(".sidebar").evaluate(
        "el => Math.round(el.getBoundingClientRect().width)"
    )
    if rail_width > 80:
        raise AssertionError(f"Rail 宽度异常: {rail_width}")
    page.screenshot(path=os.path.join(shots, "sidebar_rail_1440.png"))
    collapse_metrics = page.locator(".sidebar-collapse").evaluate(
        """el => ({
          h: Math.round(el.getBoundingClientRect().height),
          icon: Math.round(el.querySelector('svg').getBoundingClientRect().width),
        })"""
    )
    if collapse_metrics["h"] > 42 or collapse_metrics["icon"] < 16:
        raise AssertionError(f"Rail 页脚折叠按钮尺寸异常: {collapse_metrics}")
    rail_icon_y = page.locator(".sidebar .nav-link .nav-icon").first.evaluate(
        "el => el.getBoundingClientRect().y"
    )
    rail_top = page.locator(".sidebar").bounding_box()["y"]
    first_link_top = page.locator(".sidebar .nav-link").first.bounding_box()["y"]
    if first_link_top - rail_top > 22:
        raise AssertionError(
            f"Rail 首项顶部空白过大: {first_link_top - rail_top}px"
        )
    rail_groups = page.evaluate(
        """() => {
          const groups = Array.from(document.querySelectorAll('.sidebar .nav-group'));
          if (groups.length < 2) return null;
          const leftLinks = groups[0].querySelectorAll('.nav-link');
          const rightLink = groups[1].querySelector('.nav-link');
          if (!leftLinks.length || !rightLink) return null;
          const a = leftLinks[leftLinks.length - 1].getBoundingClientRect();
          const b = rightLink.getBoundingClientRect();
          const line = getComputedStyle(groups[1], '::before');
          return {
            gap: Math.round(b.top - a.bottom),
            lineHeight: line.height,
            lineColor: line.backgroundColor,
            lineContent: line.content,
          };
        }"""
    )
    if not rail_groups:
        raise AssertionError("Rail 分组结构缺失")
    timer.mark('焦点环需要 6px 项间距和 32px 标题槽；组间空白上限按当前结构放宽到 36px。')
    # 焦点环需要 6px 项间距和 32px 标题槽；组间空白上限按当前结构放宽到 36px。
    if rail_groups["gap"] > 36:
        raise AssertionError(f"Rail 组间空白过大: {rail_groups['gap']}px")
    if (
        rail_groups["lineContent"] == "none"
        or rail_groups["lineHeight"] != "1px"
        or rail_groups["lineColor"] == "rgba(0, 0, 0, 0)"
    ):
        raise AssertionError(f"Rail 组间缺少可见分隔线: {rail_groups}")

    page.mouse.move(900, 700)
    wait_for_layout(page)
    page.locator(".sidebar").hover()
    page.wait_for_function(
        "() => document.querySelector('.sidebar')?.getAttribute('data-state') === 'peek' && Math.round(document.querySelector('.sidebar').getBoundingClientRect().width) >= 260",
        timeout=5_000,
    )
    wait_for_layout(page)
    if page.locator(".sidebar").get_attribute("data-state") != "peek":
        raise AssertionError("Rail 悬停未进入临时展开")
    peek_width = page.locator(".sidebar").evaluate(
        "el => Math.round(el.getBoundingClientRect().width)"
    )
    if peek_width < 240:
        raise AssertionError(f"悬停展开宽度异常: {peek_width}")
    main_left = page.locator(".main").bounding_box()["x"]
    if abs(main_left - rail_main_left) > 1:
        raise AssertionError(
            f"悬停展开推挤了主内容槽宽: {rail_main_left} -> {main_left}"
        )
    peek_icon_y = page.locator(".sidebar .nav-link .nav-icon").first.evaluate(
        "el => el.getBoundingClientRect().y"
    )
    if abs(peek_icon_y - rail_icon_y) > 1:
        raise AssertionError(
            f"悬停展开使导航图标位移: {rail_icon_y} -> {peek_icon_y}"
        )
    page.screenshot(path=os.path.join(shots, "sidebar_peek_1440.png"))
    page.get_by_role("link", name="运行参数", exact=True).click()
    page.wait_for_function(
        "window.location.pathname === '/advanced/runtime'", timeout=10_000
    )
    page.wait_for_selector("text=速度档位", timeout=10_000)
    if page.locator(".sidebar").get_attribute("data-state") != "peek":
        raise AssertionError("点击导航后不应立即收起，应在鼠标离开后再收起")
    page.locator(".sidebar [data-domain-nav]").click()
    page.wait_for_selector("[data-zones-page]", timeout=10_000)
    if page.locator(".sidebar [data-domain-nav]").get_attribute(
        "aria-current"
    ) != "page":
        raise AssertionError("点击侧栏域名入口后未激活")
    page.locator("#main").focus()

    page.mouse.move(900, 700)
    page.wait_for_function(
        "document.querySelector('.sidebar')?.getAttribute('data-state') === 'rail'",
        timeout=5_000,
    )
    if page.locator(".sidebar").get_attribute("data-state") != "rail":
        raise AssertionError("指针离开后侧栏未回到 Rail")

    page.get_by_role("button", name="保持展开").click()
    page.wait_for_function(
        "document.querySelector('.app.rail') === null", timeout=5_000
    )
    if page.locator(".app.rail").count() != 0:
        raise AssertionError("页脚保持展开失败")
    page.get_by_role("link", name="运行参数", exact=True).click()
    page.wait_for_function(
        "window.location.pathname === '/advanced/runtime'", timeout=10_000
    )
    page.wait_for_selector("text=速度档位", timeout=10_000)
    if page.locator(".sidebar").get_attribute("data-state") != "pinned":
        raise AssertionError("固定展开时点击导航不应收起侧栏")
    page.locator(".sidebar [data-domain-nav]").click()
    page.wait_for_selector("[data-zones-page]", timeout=10_000)
    if page.locator(".sidebar").get_attribute("data-state") != "pinned":
        raise AssertionError("固定展开时点击导航不应收起侧栏")

    page.keyboard.press("[")
    page.wait_for_function(
        "document.querySelector('.app.rail') !== null", timeout=5_000
    )
    if page.locator(".app.rail").count() != 1:
        raise AssertionError("快捷键 [ 未收起侧栏")

    page.evaluate("document.activeElement?.blur()")
    page.locator(".sidebar-collapse").focus()
    page.wait_for_function(
        "document.querySelector('.sidebar')?.getAttribute('data-state') === 'peek'",
        timeout=5_000,
    )
    if page.locator(".sidebar").get_attribute("data-state") != "peek":
        raise AssertionError("键盘进入 Rail 未临时展开")

    page.keyboard.press("Escape")
    page.wait_for_function(
        "document.querySelector('.sidebar')?.getAttribute('data-state') === 'rail'",
        timeout=5_000,
    )
    if page.locator(".sidebar").get_attribute("data-state") != "rail":
        raise AssertionError("Esc 未收起临时展开")
    if not page.evaluate(
        "document.activeElement?.classList.contains('sidebar-collapse')"
    ):
        raise AssertionError("Esc 收起后焦点未回到侧栏折叠按钮")

    page.get_by_role("button", name="保持展开").click()
    page.wait_for_function(
        "document.querySelector('.app.rail') === null", timeout=5_000
    )
    if page.locator(".app.rail").count() != 0:
        raise AssertionError("恢复展开侧栏失败")

    ctx.click_zone_row_action(page, "example.com", "detail")
    page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    if page.locator(".sidebar [data-domain-nav]").get_attribute(
        "aria-current"
    ) != "page":
        raise AssertionError("域名详情页侧栏域名入口未保持激活")
    page.wait_for_function(
        "document.querySelectorAll('.zone-detail-page .records-table tbody tr').length === 3",
        timeout=10_000,
    )
    page.get_by_role("button", name="新增记录").click()
    page.wait_for_selector("#add-record-title", timeout=10_000)
    page.wait_for_function(
        'document.activeElement?.id === "add-record-name"', timeout=5_000
    )
    if not page.evaluate(
        'document.activeElement?.id === "add-record-name"'
    ):
        raise AssertionError("新增记录弹窗首焦不在名称输入框")
    page.keyboard.press("Escape")
    page.wait_for_selector("#add-record-title", state="detached", timeout=5_000)
    page.wait_for_function(
        'document.activeElement?.hasAttribute("data-add-record")', timeout=5_000
    )
    if not page.evaluate(
        'document.activeElement?.hasAttribute("data-add-record")'
    ):
        raise AssertionError("新增记录弹窗关闭后焦点未回到触发器")

    boxes = page.locator(".zone-detail-page .records-table tbody input[type=checkbox]")
    boxes.nth(0).check()
    boxes.nth(1).check()
    page.locator("[data-bulk-zone]").get_by_role(
        "button", name="改选中内容"
    ).click()
    page.locator("#bulk-content-input").fill("198.51.100.88")
    page.get_by_role("button", name="确认写入").click()
    page.wait_for_selector("text=已更新 2 条记录内容", timeout=10_000)
    page.screenshot(path=os.path.join(shots, "bulk_content_1440.png"))

    boxes.nth(0).check()
    page.locator("[data-bulk-zone]").get_by_role(
        "button", name="删除所选", exact=True
    ).click()
    page.get_by_text("我已核对范围，确认删除").click()
    page.get_by_role("button", name="删除 1 条").click()
    page.wait_for_selector("text=已删除 1 条记录", timeout=10_000)

    timer.mark('快捷批量条“设为已代理”直接写入已选可代理记录，并显式带 TTL 自动。')
    # 快捷批量条“设为已代理”直接写入已选可代理记录，并显式带 TTL 自动。
    boxes.nth(0).check()
    boxes.nth(1).check()
    page.locator('[data-quick-bulk="proxied"]').click()
    page.wait_for_selector(
        "text=已设置 2 条记录为已代理（TTL 自动）", timeout=10_000
    )
    if page.locator("[data-bulk-zone]").count() != 0:
        raise AssertionError("快捷设为已代理成功后应清空已选并退出批量模式")
    if not bulk_update_posts:
        raise AssertionError("快捷设为已代理未调用批量更新接口")
    quick_proxy_payload = bulk_update_posts[-1]
    if (
        quick_proxy_payload.get("proxied") is not True
        or quick_proxy_payload.get("ttl") != 1
        or len(quick_proxy_payload.get("ids") or []) != 2
    ):
        raise AssertionError(
            f"快捷设为已代理参数异常: {quick_proxy_payload}"
        )

    timer.mark('批量工具常驻菜单：未勾选也可直接打开 4 个动作；批量模式只保留快捷条。')
    # 未勾选记录时“批量工具”菜单常驻可见，4 个动作无需勾选即可打开。
    trigger = page.locator("[data-bulk-tools-trigger]")
    if not trigger.is_visible():
        raise AssertionError("未勾选记录时批量工具入口应常驻可见")
    trigger.click()
    page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    menu_titles = page.locator(".bulk-tools-item strong").all_inner_texts()
    if menu_titles != [
        "更新记录内容",
        "设置代理 / TTL",
        "删除通配符记录",
        "删除指向指定 IP",
    ]:
        raise AssertionError(f"批量工具菜单动作异常: {menu_titles}")
    page.keyboard.press("Escape")
    page.wait_for_selector(".bulk-tools-menu", state="detached", timeout=5_000)
    if not page.evaluate(
        "document.activeElement?.hasAttribute('data-bulk-tools-trigger')"
    ):
        raise AssertionError("Esc 关闭批量工具菜单后焦点未回到触发按钮")
    trigger.focus()
    page.keyboard.press("ArrowDown")
    page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    try:
        page.wait_for_function(
            "document.activeElement?.getAttribute('data-bulk-action') === 'update'",
            timeout=2_000,
        )
    except Exception as exc:
        raise AssertionError("批量工具菜单 ArrowDown 未聚焦首项") from exc
    page.keyboard.press("End")
    try:
        page.wait_for_function(
            "document.activeElement?.getAttribute('data-bulk-action') === 'delete_ip'",
            timeout=2_000,
        )
    except Exception as exc:
        raise AssertionError("批量工具菜单 End 未聚焦末项") from exc
    page.keyboard.press("Escape")
    page.wait_for_selector(".bulk-tools-menu", state="detached", timeout=5_000)
    trigger.focus()
    page.keyboard.press("ArrowUp")
    page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    try:
        page.wait_for_function(
            "document.activeElement?.getAttribute('data-bulk-action') === 'delete_ip'",
            timeout=2_000,
        )
    except Exception as exc:
        raise AssertionError("批量工具菜单 ArrowUp 未聚焦末项") from exc
    page.keyboard.press("Escape")
    page.wait_for_selector(".bulk-tools-menu", state="detached", timeout=5_000)
    # 未勾选直接打开删除通配符：仅当前域名全部作用域可用。
    trigger.click()
    page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    page.locator('[data-bulk-action="delete_wildcard"]').click()
    page.wait_for_selector(
        "#zone-detail-action-drawer .zd-drawer-shell", timeout=10_000
    )
    wait_for_layout(page)
    if "不限于已选记录" not in page.locator(
        "#zone-detail-action-drawer"
    ).inner_text():
        raise AssertionError("未勾选时删除通配符应提示按当前域名全部记录匹配")
    if not page.locator(".zd-scope-option").first.is_disabled():
        raise AssertionError("未勾选记录时已选作用域选项应禁用")
    if (
        page.locator(".zd-scope-option.active").inner_text().strip()
        != "当前域名全部记录"
    ):
        raise AssertionError("未勾选记录时默认作用域应为当前域名全部记录")
    page.locator("[data-action-drawer-close]").click()
    page.wait_for_function(
        "document.activeElement?.hasAttribute('data-bulk-tools-trigger')",
        timeout=5_000,
    )
    if not page.evaluate(
        "document.activeElement?.hasAttribute('data-bulk-tools-trigger')"
    ):
        raise AssertionError("关闭动作面板后焦点未回到批量工具触发按钮")

    # 勾选两条记录：批量模式只保留快捷条，不再包含动作卡片。
    boxes.nth(0).check()
    boxes.nth(1).check()
    page.wait_for_selector("[data-bulk-zone]", timeout=5_000)
    if page.locator(".zd-bulk-action-card").count() != 0:
        raise AssertionError("批量模式不应再包含动作卡片")
    if page.locator(".zd-bulk-actions").count() != 0:
        raise AssertionError("批量模式不应再包含动作卡片区")
    if page.locator(".zone-detail-page").get_by_role(
        "button", name="批量操作", exact=True
    ).count():
        raise AssertionError("详情页不应保留独立批量操作按钮")
    if page.locator(".sidebar").get_by_role(
        "button", name="批量操作", exact=True
    ).count():
        raise AssertionError("侧栏不应新增批量操作入口")
    page.screenshot(path=os.path.join(shots, "bulk_mode_1440.png"))

    timer.mark('批量工具菜单打开动作面板：已选作用域默认精确按 record_ids，可切换当前域名全部。')
    dialog_box_before = page.locator("[data-zone-detail-page]").bounding_box()
    trigger.click()
    page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    wait_for_shot(ctx, page, 180)
    page.screenshot(path=os.path.join(shots, "bulk_tools_menu_1440.png"))
    page.locator('[data-bulk-action="update"]').click()
    page.wait_for_selector("#zone-detail-action-drawer .zd-drawer-shell", timeout=10_000)
    page.wait_for_function(
        "() => Math.abs(document.querySelector('#zone-detail-action-drawer').getBoundingClientRect().width - 400) <= 1",
        timeout=5_000,
    )
    if not page.locator(".zone-detail-dns").is_visible():
        raise AssertionError("动作面板打开时 DNS 记录表应保持可见")
    if page.locator("[data-bulk-zone]").count() != 0:
        raise AssertionError("动作面板打开时批量区应收起")
    if page.locator(".records-panel").get_attribute("data-locked") != "true":
        raise AssertionError("动作面板打开时记录表应锁定交互")
    dialog_box_after = page.locator("[data-zone-detail-page]").bounding_box()
    if abs(dialog_box_after["width"] - dialog_box_before["width"]) > 1:
        raise AssertionError("动作面板不应改变详情页宽度")
    drawer_box = page.locator("#zone-detail-action-drawer").bounding_box()
    if abs(drawer_box["width"] - 400) > 1:
        raise AssertionError(f"动作面板宽度异常: {drawer_box}")
    if page.evaluate("document.activeElement?.id") != "action-update-content":
        raise AssertionError("动作面板首焦不在首个表单字段")
    if (
        page.locator(".zd-scope-option.active").inner_text().strip()
        != "已选记录（2 条）"
    ):
        raise AssertionError("已勾选记录时默认作用域应为已选记录")
    if "仅处理已选 2 条记录" not in page.locator(
        "#zone-detail-action-drawer"
    ).inner_text():
        raise AssertionError("已选作用域缺少精确范围说明")
    job_posts_before = len(job_posts)
    page.locator("#action-update-content").fill("198.51.100.77")
    page.get_by_role("button", name="预览变更").click()
    page.wait_for_selector("text=预览 · 尚未执行", timeout=10_000)
    page.wait_for_selector("text=预览任务返回 3 条变更", timeout=10_000)
    if "job-9002" not in page.locator(".preview-job").inner_text():
        raise AssertionError("预览任务 ID 未显示")
    if len(job_posts) <= job_posts_before:
        raise AssertionError("已选作用域预览未提交任务")
    selected_preview_payload = job_posts[-1]
    if selected_preview_payload.get("record_ids") != ["r2", "r3"]:
        raise AssertionError(
            f"已选作用域预览未携带 record_ids: {selected_preview_payload}"
        )
    if not page.locator(".zd-scope-option").nth(1).is_disabled():
        raise AssertionError("预览中作用域切换应禁用")
    page.screenshot(path=os.path.join(shots, "preview_1440.png"))
    page.get_by_role("button", name="返回修改").first.click()
    page.wait_for_function(
        "document.querySelector('#action-update-content')?.value === '198.51.100.77'",
        timeout=5_000,
    )
    if page.locator("#action-update-content").input_value() != "198.51.100.77":
        raise AssertionError("预览返回修改后未保留表单草稿")
    page.locator(".zd-scope-option").nth(1).click()
    page.wait_for_function(
        "document.querySelector('.zd-scope-option.active')?.textContent?.includes('当前域名全部记录')",
        timeout=5_000,
    )
    if (
        page.locator(".zd-scope-option.active").inner_text().strip()
        != "当前域名全部记录"
    ):
        raise AssertionError("切换当前域名全部作用域失败")
    if "不限制执行范围" not in page.locator(
        "#zone-detail-action-drawer"
    ).inner_text():
        raise AssertionError("当前域名全部作用域缺少范围说明")
    job_posts_before = len(job_posts)
    page.get_by_role("button", name="预览变更").click()
    page.wait_for_selector("text=预览 · 尚未执行", timeout=10_000)
    if len(job_posts) <= job_posts_before:
        raise AssertionError("当前域名全部作用域预览未提交任务")
    zone_preview_payload = job_posts[-1]
    if "record_ids" in zone_preview_payload:
        raise AssertionError(
            f"当前域名全部作用域不应携带 record_ids: {zone_preview_payload}"
        )
    page.get_by_role("button", name="返回修改").first.click()
    wait_for_layout(page)
    page.locator("[data-action-drawer-close]").click()
    page.locator("#zone-detail-action-drawer").wait_for(state="hidden", timeout=5_000)
    if page.locator("#zone-detail-action-drawer").is_visible():
        raise AssertionError("动作面板未关闭")
    if not page.locator("[data-bulk-zone]").is_visible():
        raise AssertionError("关闭动作面板后批量区未恢复")
    if page.locator(".zone-detail-page .records-table tbody input[type=checkbox]:checked").count() != 2:
        raise AssertionError("关闭动作面板应保留已选记录")
    if not page.evaluate(
        "document.activeElement?.hasAttribute('data-bulk-tools-trigger')"
    ):
        raise AssertionError("关闭动作面板后焦点未回到批量工具触发按钮")
    trigger.click()
    page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    page.locator('[data-bulk-action="update"]').click()
    page.wait_for_selector("#zone-detail-action-drawer .zd-drawer-shell", timeout=10_000)
    page.wait_for_function(
        "document.querySelector('#action-update-content')?.value === ''",
        timeout=5_000,
    )
    if page.locator("#action-update-content").input_value() != "":
        raise AssertionError("重新打开动作面板应重置未提交草稿")
    if (
        page.locator(".zd-scope-option.active").inner_text().strip()
        != "已选记录（2 条）"
    ):
        raise AssertionError("重新打开动作面板应重置默认作用域为已选记录")
    page.locator("[data-action-drawer-close]").click()
    page.locator("#zone-detail-action-drawer").wait_for(state="hidden", timeout=5_000)

    timer.mark('删除通配符记录：已选作用域提示与切换当前域名全部；删除指定 IP：必填/IP 校验与已选快速填。')
    trigger.click()
    page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    page.locator('[data-bulk-action="delete_wildcard"]').click()
    page.wait_for_selector(
        "#zone-detail-action-drawer .zd-drawer-shell", timeout=10_000
    )
    wait_for_layout(page)
    if "仅删除已选记录中名称以 * 开头" not in page.locator(
        "#zone-detail-action-drawer"
    ).inner_text():
        raise AssertionError("已选作用域删除通配符缺少精确范围提示")
    page.locator(".zd-scope-option").nth(1).click()
    page.wait_for_function(
        "document.querySelector('#zone-detail-action-drawer')?.textContent?.includes('不限于已选记录')",
        timeout=5_000,
    )
    if "不限于已选记录" not in page.locator(
        "#zone-detail-action-drawer"
    ).inner_text():
        raise AssertionError("当前域名全部作用域删除通配符缺少范围提示")
    page.locator("[data-action-drawer-close]").click()
    page.locator("#zone-detail-action-drawer").wait_for(state="hidden", timeout=5_000)

    trigger.click()
    page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    page.locator('[data-bulk-action="delete_ip"]').click()
    page.wait_for_selector(
        "#zone-detail-action-drawer .zd-drawer-shell", timeout=10_000
    )
    wait_for_layout(page)
    page.get_by_role("button", name="预览变更").click()
    if "请填写要删除的 IP" not in page.locator(
        ".action-form .inline-warning"
    ).inner_text():
        raise AssertionError("删除指定 IP 缺少必填校验")
    page.locator("#action-delete-ip").fill("not-an-ip")
    page.get_by_role("button", name="预览变更").click()
    if "请填写有效的 IPv4 或 IPv6 地址" not in page.locator(
        ".action-form .inline-warning"
    ).inner_text():
        raise AssertionError("删除指定 IP 缺少格式校验")
    ip_chip = page.locator("#zone-detail-action-drawer .chip-button").first
    ip_chip_text = ip_chip.inner_text().strip()
    ip_chip.click()
    try:
        page.wait_for_function(
            "(expected) => document.querySelector('#action-delete-ip')?.value === expected",
            arg=ip_chip_text,
            timeout=3_000,
        )
    except Exception as exc:
        raise AssertionError(
            "删除指定 IP 未从已选记录填入内容: "
            + str(page.locator("#action-delete-ip").input_value())
        ) from exc
    # Esc 只关闭动作面板并回焦批量工具触发按钮，详情页与已选保留。
    page.keyboard.press("Escape")
    page.locator("#zone-detail-action-drawer").wait_for(state="hidden", timeout=5_000)
    if page.locator("#zone-detail-action-drawer").is_visible():
        raise AssertionError("Esc 未关闭动作面板")
    if page.locator("[data-zone-detail-page]").count() != 1:
        raise AssertionError("动作面板打开时 Esc 不应关闭域名详情页")
    if not page.evaluate(
        "document.activeElement?.hasAttribute('data-bulk-tools-trigger')"
    ):
        raise AssertionError("Esc 关闭动作面板后焦点未回到批量工具触发按钮")
    if page.locator(".zone-detail-page .records-table tbody input[type=checkbox]:checked").count() != 2:
        raise AssertionError("Esc 关闭动作面板后应保留已选记录")

    timer.mark('设置代理 / TTL：至少改一项校验、启用代理锁定 TTL、已选作用域预览执行。')
    trigger.click()
    page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    page.locator('[data-bulk-action="set_attrs"]').click()
    page.wait_for_selector("#zone-detail-action-drawer .zd-drawer-shell", timeout=10_000)
    wait_for_layout(page)
    page.get_by_role("button", name="预览变更").click()
    if "至少修改代理状态或 TTL 中的一项" not in page.locator(
        ".action-form .inline-warning"
    ).inner_text():
        raise AssertionError("设置代理 / TTL 缺少至少改一项校验")
    page.locator("#action-attrs-proxy").select_option("on")
    if not page.locator(".action-form select").nth(2).is_disabled():
        raise AssertionError("启用代理时 TTL 控件应禁用并固定自动")
    job_posts_before = len(job_posts)
    page.get_by_role("button", name="预览变更").click()
    page.wait_for_selector("text=预览 · 尚未执行", timeout=10_000)
    if len(job_posts) <= job_posts_before:
        raise AssertionError("设置代理 / TTL 预览未提交任务")
    if job_posts[-1].get("record_ids") != ["r2", "r3"]:
        raise AssertionError(
            f"设置代理 / TTL 已选作用域未携带 record_ids: {job_posts[-1]}"
        )
    page.get_by_role("button", name="执行变更").click()
    page.wait_for_selector("text=已提交执行任务：job-9003", timeout=10_000)
    page.locator("#zone-detail-action-drawer").wait_for(state="hidden", timeout=5_000)
    if page.locator("#zone-detail-action-drawer").is_visible():
        raise AssertionError("执行成功后动作面板应关闭")
    if page.locator("[data-bulk-zone]").count() != 0:
        raise AssertionError("执行成功后应清空已选并退出批量模式")
    if page.locator(".zone-detail-page .records-table tbody input[type=checkbox]:checked").count() != 0:
        raise AssertionError("执行成功后已选记录未清空")
    if not page.evaluate(
        "document.activeElement?.hasAttribute('data-zone-detail-refresh')"
    ):
        raise AssertionError("执行成功后焦点应回到刷新按钮")
    page.screenshot(path=os.path.join(shots, "after_action_execute_1440.png"))

    timer.mark('全局任务抽屉：任意页面可开，与详情页共存，任务详情与日志保留。')
    page.locator(
        ".zone-detail-page .records-table tbody input[type=checkbox]"
    ).first.check()
    page.wait_for_selector("[data-bulk-zone]", timeout=5_000)
    trigger.click()
    page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    page.locator('[data-bulk-action="update"]').click()
    page.wait_for_selector(
        "#zone-detail-action-drawer .zd-drawer-shell", timeout=10_000
    )
    page.locator(".sidebar [aria-label='任务与日志']").click()
    page.wait_for_selector("[data-task-drawer].open", timeout=10_000)
    wait_for_layout(page)
    if not page.locator("[data-task-drawer]").is_visible():
        raise AssertionError("全局任务抽屉未打开")
    if page.locator("#zone-detail-action-drawer").is_visible():
        raise AssertionError("打开任务抽屉应收起页面内动作面板")
    if not page.locator("[data-zone-detail-page]").is_visible():
        raise AssertionError("打开任务抽屉不应离开域名详情页")
    if page.evaluate("window.location.pathname") != "/zones/t1/example.com":
        raise AssertionError("打开任务抽屉不应改变域名详情路由")
    if page.locator(".task-row", has_text="job-9002").count() < 1:
        raise AssertionError("任务抽屉缺少预览任务 job-9002")
    page.locator(".task-row", has_text="job-9002").click()
    page.wait_for_selector("text=TASK DETAIL", timeout=10_000)
    page.wait_for_selector("text=执行时间线", timeout=10_000)
    page.wait_for_selector("text=任务开始", timeout=10_000)
    page.wait_for_selector("text=账号完成", timeout=10_000)
    page.wait_for_selector("text=原始日志", timeout=10_000)
    page.screenshot(path=os.path.join(shots, "task_1440.png"))
    page.locator("[data-task-drawer-close]").click()
    page.locator("[data-task-drawer]").wait_for(state="hidden", timeout=5_000)

    # 面包屑返回域名管理，再重新进入详情继续单条编辑。
    page.locator("[data-zone-detail-back]").click()
    page.wait_for_selector("[data-zone-detail-page]", state="detached", timeout=10_000)
    page.wait_for_selector("[data-zones-page]", timeout=10_000)
    if page.evaluate("window.location.pathname") != "/zones":
        raise AssertionError("面包屑返回域名管理路由异常")
    ctx.click_zone_row_action(page, "example.com", "detail")
    page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    page.wait_for_selector(
        ".zone-detail-page .records-table tbody tr:not(.skeleton-row)",
        timeout=10_000,
    )
    records_before_edit = sum(
        1
        for method, path in data_requests
        if method == "GET" and path.endswith("/api/v1/records")
    )
    page.locator(".zone-detail-page .records-table tbody .row-action").first.click()
    page.wait_for_selector("#edit-record-title", timeout=10_000)
    page.wait_for_function(
        'document.activeElement?.id === "edit-record-name"', timeout=5_000
    )
    if not page.evaluate(
        'document.activeElement?.id === "edit-record-name"'
    ):
        raise AssertionError("编辑记录弹窗首焦不在名称输入框")
    page.get_by_role("button", name="保存记录").click()
    page.wait_for_selector("text=记录已保存", timeout=10_000)
    page.wait_for_selector("#edit-record-title", state="detached", timeout=5_000)
    wait_for_layout(page)
    records_after_edit = sum(
        1
        for method, path in data_requests
        if method == "GET" and path.endswith("/api/v1/records")
    )
    if records_after_edit != records_before_edit:
        raise AssertionError("编辑保存后重新拉取了整表记录")
    active_class = page.evaluate(
        "document.activeElement?.className || ''"
    )
    if "row-action" not in active_class and "records-panel" not in active_class:
        raise AssertionError("编辑记录弹窗关闭后焦点未回到行操作或记录区")

    row = page.locator(".zone-detail-page .records-table tbody tr").first
    row.locator(".row-action", has_text="删除").click()
    page.wait_for_selector("#bulk-delete-title", timeout=10_000)
    if page.locator("#bulk-delete-title").inner_text() != "删除记录":
        raise AssertionError("单条删除确认标题不正确")
    page.get_by_text("我已核对范围，确认删除").click()
    page.get_by_role("button", name="删除 1 条").click()
    page.wait_for_selector("text=已删除 1 条记录", timeout=10_000)
    page.wait_for_selector("#bulk-delete-title", state="detached", timeout=5_000)

    page.get_by_role("button", name="新增记录").click()
    page.wait_for_selector("#add-record-title", timeout=10_000)
    page.locator("#add-record-name").fill("_webui-accept-add")
    page.locator("#add-record-content").fill("198.51.100.99")
    jobs_before_add = len(job_posts)
    page.get_by_role("button", name="保存记录").click()
    page.wait_for_selector("text=记录已创建", timeout=10_000)
    page.wait_for_selector("#add-record-title", state="detached", timeout=5_000)
    if len(job_posts) != jobs_before_add:
        raise AssertionError("新增记录仍然提交了预览任务")
    if not record_posts:
        raise AssertionError("新增记录未直接写入 /api/v1/records")
    add_payload = record_posts[-1]
    if add_payload.get("zone") != "example.com":
        raise AssertionError("新增记录写入范围不是当前域名")
    if add_payload.get("name") != "_webui-accept-add":
        raise AssertionError("新增记录名称未提交")
    if add_payload.get("type") != "A":
        raise AssertionError("新增记录类型未提交")
    if add_payload.get("content") != "198.51.100.99":
        raise AssertionError("新增记录内容未提交")
    if add_payload.get("proxied") is not True:
        raise AssertionError("新增记录未提交代理状态")
    page.screenshot(path=os.path.join(shots, "add_record_1440.png"))

    page.screenshot(path=os.path.join(shots, "zone_detail_after_add_1440.png"))
    page.locator("[data-zone-detail-back]").click()
    page.wait_for_selector("[data-zone-detail-page]", state="detached", timeout=10_000)
    page.wait_for_selector("[data-zones-page]", timeout=10_000)
    page.get_by_role("link", name="配置向导", exact=True).click()
    page.wait_for_function(
        "window.location.pathname === '/advanced/provision'", timeout=10_000
    )
    page.wait_for_function(
        "document.querySelector('.sidebar .nav-link[aria-current=\"page\"]')?.textContent?.includes('配置向导')",
        timeout=10_000,
    )
    if (
        page.get_by_role("link", name="配置向导", exact=True).get_attribute(
            "aria-current"
        )
        != "page"
    ):
        raise AssertionError("侧栏高级工具默认项不是配置向导")
    page.screenshot(path=os.path.join(shots, "advanced_1440.png"), full_page=True)

    page.get_by_role("link", name="历史与审计", exact=True).click()
    page.wait_for_function(
        "window.location.pathname === '/advanced/history'", timeout=10_000
    )
    page.wait_for_selector("text=job-9002", timeout=10_000)
    page.get_by_role("button", name="审计日志").click()
    page.wait_for_selector("text=bulk_update", timeout=10_000)
    page.screenshot(
        path=os.path.join(shots, "advanced_history_1440.png"), full_page=True
    )

    timer.mark('旧 /advanced/find 重定向到域名管理页；跨账号查找移入页头弹窗。')
    # 旧 /advanced/find 重定向到域名管理页；跨账号查找移入页头弹窗。
    page.goto(base + "/advanced/find", wait_until="domcontentloaded")
    page.wait_for_function(
        "window.location.pathname === '/zones'", timeout=10_000
    )
    page.wait_for_selector("[data-zones-page]", timeout=10_000)
    if page.get_by_role("link", name="跨账号查找", exact=True).count() != 0:
        raise AssertionError("高级工具仍保留旧跨账号查找入口")
    open_zones_tool(page, "[data-find-trigger]")
    page.wait_for_selector("[data-find-dialog]", timeout=10_000)
    find_input = page.locator("[data-find-input]")
    find_input.wait_for(timeout=10_000)
    if not find_input.evaluate(
        "el => document.activeElement === el"
    ):
        raise AssertionError("跨账号查找弹窗首焦不在域名清单输入框")
    find_input.fill(
        "example.com\nshop.example.net\nnot valid !!!\nexample.com"
    )
    page.locator("[data-find-parse]").click()
    page.wait_for_selector("[data-find-preview]", timeout=10_000)
    preview_text = page.locator("[data-find-preview]").inner_text()
    for expected in ["有效 2 个域名", "忽略重复 1 条", "无效 1 条"]:
        if expected not in preview_text:
            raise AssertionError(f"清单解析预览缺少内容: {expected}")
    page.locator("[data-find-invalid] summary").click()
    if "not valid !!!" not in page.locator("[data-find-invalid]").inner_text():
        raise AssertionError("无效行明细未展示原始行")
    page.screenshot(
        path=os.path.join(shots, "find_batch_setup_1440.png"),
        full_page=True,
    )

    find_batch_state["next_scenario"] = "normal"
    page.locator("[data-find-start]").click()
    page.wait_for_selector("[data-find-summary]", timeout=10_000)
    page.wait_for_selector(
        '[data-find-summary][data-find-status="running"]',
        timeout=10_000,
    )
    if page.locator('[data-find-slot="active"]').count() < 1:
        raise AssertionError("运行中未展示活跃并发槽位")
    page.screenshot(
        path=os.path.join(shots, "find_batch_running_1440.png"),
        full_page=True,
    )
    page.wait_for_selector(
        '[data-find-domain-state="done"][data-find-domain="example.com"]',
        timeout=15_000,
    )
    if (
        not find_batch_posts
        or find_batch_posts[-1].get("stop_on_first") is not True
        or "shop.example.net" not in find_batch_posts[-1].get("text", "")
    ):
        raise AssertionError("跨账号查找未提交域名清单或默认未启用命中即停")
    if not find_batch_preview_posts:
        raise AssertionError("清单解析未调用后端预览接口")
    if page.locator("[data-find-summary]").get_attribute("data-find-status") != "done":
        raise AssertionError("批量查找未收敛为完成态")
    if "命中 1 个账号" not in page.locator("[data-find-stats]").inner_text():
        raise AssertionError("批量查找统计缺少命中计数")
    summary_rows = page.locator("[data-find-domain-table] tbody tr")
    if summary_rows.count() != 2:
        raise AssertionError("按域名汇总表行数异常")
    if (
        page.locator(
            '[data-find-domain="example.com"]'
        ).get_attribute("data-find-domain-stopped")
        != "1"
    ):
        raise AssertionError("命中即停域名未标记提前停止")
    page.wait_for_selector('[data-find-outcome="done"]', timeout=10_000)

    timer.mark('命中结果：继续查询剩余，再打开统一域名详情弹窗（关闭查找弹窗）。')
    # 命中结果：继续查询剩余，再打开统一域名详情弹窗（关闭查找弹窗）。
    find_rows = page.locator(
        '[aria-label="跨账号查找命中结果"] tbody tr.find-result-row'
    )
    if find_rows.count() != 1:
        raise AssertionError("跨账号查找命中结果行数量异常")
    if find_rows.first.locator(".table-action", has_text="管理 DNS").count() != 1:
        raise AssertionError("命中结果缺少“管理 DNS”操作")
    continue_button = page.locator('[data-find-primary-action="continue"]')
    if continue_button.count() != 1:
        raise AssertionError("命中即停终态缺少“继续查询剩余”主操作")
    continue_button.click()
    page.wait_for_selector('[data-find-outcome="done"]', timeout=10_000)
    page.wait_for_function(
        "document.querySelector('[data-find-stats]')?.innerText?.includes('4/4')",
        timeout=10_000,
    )
    if not find_batch_continue_posts:
        raise AssertionError("继续查询未调用后端")
    page.wait_for_selector(
        '[data-find-domain="example.com"][data-find-domain-stopped="0"]',
        timeout=10_000,
    )

    find_rows.first.locator("td").nth(1).click()
    page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    if page.locator("[data-find-dialog]").count() != 0:
        raise AssertionError("打开域名详情后应关闭跨账号查找弹窗")
    if page.locator("#zone-detail-title").inner_text().strip() != "example.com":
        raise AssertionError("详情弹窗标题不是命中域名")
    page.wait_for_function(
        "document.querySelectorAll('.zone-detail-page .records-table tbody tr').length === 3",
        timeout=10_000,
    )
    detail_text = page.locator("[data-zone-detail-page]").inner_text()
    for expected in [
        "账号",
        "t1",
        "Zone ID",
        "z1",
        "已激活",
        "Nameservers",
        "ns1.example.com",
        "ns2.example.com",
        "共 3 条",
        "203.0.113.10",
        "origin.example.net",
    ]:
        if expected not in detail_text:
            raise AssertionError(f"详情弹窗缺少内容: {expected}")
    if page.evaluate("window.location.pathname") != "/zones/t1/example.com":
        raise AssertionError("命中打开详情页路由异常")
    if page.evaluate("sessionStorage.getItem('cf-find-batch-scan')") is not None:
        raise AssertionError("终态查找打开详情后未清理查找任务标识")
    page.screenshot(path=os.path.join(shots, "find_detail_1440.png"))
    page.locator("[data-zone-detail-back]").click()
    page.wait_for_selector("[data-zone-detail-page]", state="detached", timeout=5_000)
    page.wait_for_selector("[data-zones-page]", timeout=10_000)
    if page.locator("[data-find-dialog]").count() != 0:
        raise AssertionError("终态查找返回域名管理后不应自动重开查找弹窗")

    timer.mark('重新打开查找弹窗（终态标识已清理，回到设置表单）测试取消。')
    # 重新打开查找弹窗（终态标识已清理，回到设置表单）测试取消。
    open_zones_tool(page, "[data-find-trigger]")
    page.wait_for_selector("[data-find-dialog]", timeout=10_000)
    if page.locator("[data-find-setup]").count() == 0:
        page.locator("[data-find-reset]").click()
        page.wait_for_selector("[data-find-setup]", timeout=10_000)
    find_batch_state["next_scenario"] = "cancel"
    find_input = page.locator("[data-find-input]")
    find_input.fill("example.com\nshop.example.net")
    page.locator("[data-find-start]").click()
    page.wait_for_selector("[data-find-summary]", timeout=10_000)
    page.wait_for_selector('[data-find-cancel]', timeout=10_000)
    if page.locator("[data-find-dialog] .icon-button").is_enabled():
        raise AssertionError("查找进行中关闭按钮不应可用")
    page.keyboard.press("Escape")
    if "暂不能关闭弹窗" not in page.locator("[data-find-close-hint]").inner_text():
        raise AssertionError("查找进行中按 Esc 未提示禁止关闭")
    page.locator("[data-find-cancel]").click()
    page.wait_for_selector('[data-find-outcome="cancelled"]', timeout=10_000)
    if not find_batch_cancel_posts:
        raise AssertionError("取消查找未调用后端")
    page.locator(".find-actions button", has_text="关闭").click()
    page.wait_for_selector("[data-find-dialog]", state="detached", timeout=5_000)
    if page.evaluate("sessionStorage.getItem('cf-find-batch-scan')") is not None:
        raise AssertionError("关闭弹窗后未清理查找任务标识")

    timer.mark('服务重启后旧查找记录失效：自动清理并提示重新查找。')
    # 服务重启后旧查找记录失效：自动清理并提示重新查找。
    expected_resource_errors["remaining"] = 1
    page.evaluate(
        "sessionStorage.setItem('cf-find-batch-scan', 'fb-expired')"
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("[data-find-dialog]", timeout=10_000)
    page.wait_for_selector("text=上次查找记录已失效", timeout=10_000)
    if page.evaluate("sessionStorage.getItem('cf-find-batch-scan')") is not None:
        raise AssertionError("失效查找 ID 未从 sessionStorage 清理")
    if page.locator("[data-find-error]").count():
        raise AssertionError("失效查找仍显示红色错误")
    if not page.locator("[data-find-input]").is_visible():
        raise AssertionError("失效查找后清单输入表单不可用")
    page.screenshot(
        path=os.path.join(shots, "find_expired_1440.png"),
        full_page=True,
    )
    expected_resource_errors["remaining"] = 0

    timer.mark('后端离线：显示中文连接提示，而不是原始 Failed to fetch。')
    # 后端离线：显示中文连接提示，而不是原始 Failed to fetch。
    expected_resource_errors["remaining"] = 2
    page.evaluate(
        "sessionStorage.setItem('cf-find-batch-scan', 'fb-offline')"
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("[data-find-dialog]", timeout=10_000)
    page.wait_for_selector("text=无法连接服务", timeout=10_000)
    if page.get_by_text("Failed to fetch").count():
        raise AssertionError("仍显示原始 Failed to fetch")
    if not page.locator("[data-find-load-error]").is_visible():
        raise AssertionError("离线时未显示查找状态读取失败块")
    page.screenshot(
        path=os.path.join(shots, "find_offline_1440.png"),
        full_page=True,
    )
    expected_resource_errors["remaining"] = 0
    page.locator("[data-find-dialog] .icon-button").click()
    page.wait_for_selector("[data-find-dialog]", state="detached", timeout=5_000)
    pick_account(page)
    pick_zone(page)

    timer.mark('邮箱转发面板：目标验证、完成配置与深色主题。')
    page.get_by_role("link", name="邮箱转发", exact=True).click()
    page.wait_for_selector("text=邮箱转发（Email Routing）", timeout=10_000)
    email_panel = page.locator("section.panel").filter(
        has_text="邮箱转发（Email Routing）"
    )
    email_panel.get_by_text("邮箱转发注意事项（首次配置必看）").click()
    if not email_panel.get_by_text("目标邮箱必须先验证").is_visible():
        raise AssertionError("邮箱转发注意事项未展开")
    if not email_panel.get_by_text(
        "owner@example.com", exact=True
    ).first.is_visible():
        raise AssertionError("账号级目标地址未显示")
    if not email_panel.get_by_text(
        "已验证 · 本账号域名可直接复用", exact=True
    ).first.is_visible():
        raise AssertionError("已验证目标地址未标记可复用")
    email_panel.get_by_role("button", name="添加新目标邮箱").click()
    email_panel.get_by_placeholder("you@example.com").fill("new@example.com")
    email_panel.get_by_role("button", name="添加并发送验证").click()
    page.wait_for_selector("text=已添加目标邮箱，Cloudflare 已发送验证邮件", timeout=10_000)
    email_panel.get_by_text("new@example.com", exact=True).first.wait_for(
        timeout=10_000
    )
    if not email_panel.get_by_text(
        "待验证 · 请检查收件箱和垃圾箱", exact=True
    ).first.is_visible():
        raise AssertionError("新目标邮箱未显示待验证状态")
    if not email_panel.get_by_text(
        "验证完成前不能完成 catch-all 配置；请不要先切换 MX。"
    ).is_visible():
        raise AssertionError("未启用的域名未阻止待验证目标")
    email_panel.get_by_text("owner@example.com", exact=True).first.click()
    page.wait_for_function(
        "() => document.querySelector('input[type=radio][aria-label=\"选择 owner@example.com\"]')?.checked === true",
        timeout=5_000,
    )
    if not email_panel.get_by_role(
        "radio", name="选择 owner@example.com"
    ).is_checked():
        raise AssertionError("点击目标地址条目未选中对应单选")
    if not email_panel.get_by_role(
        "button", name="启用并转发到 owner@example.com"
    ).is_visible():
        raise AssertionError("切回已验证地址后未恢复完成入口")
    email_panel.get_by_role(
        "button", name="启用并转发到 owner@example.com"
    ).click()
    page.wait_for_selector("text=邮箱转发已配置到 owner@example.com", timeout=10_000)
    if not email_panel.get_by_text(
        "已启用", exact=True
    ).first.is_visible():
        raise AssertionError("完成配置后未显示已启用状态")
    pending_details = email_panel.locator("details.email-routing-more")
    if not pending_details.evaluate("el => el.open"):
        email_panel.get_by_text("账号内待验证地址（2）").click()
        page.wait_for_function(
            "document.querySelector('details.email-routing-more')?.open === true",
            timeout=5_000,
        )
    email_panel.get_by_role(
        "radio", name="选择 new@example.com"
    ).check()
    email_panel.get_by_text(
        "尚未验证；验证完成前不会改动当前 catch-all。"
    ).wait_for(state="visible", timeout=5_000)
    if not email_panel.get_by_text(
        "尚未验证；验证完成前不会改动当前 catch-all。"
    ).is_visible():
        raise AssertionError("待验证目标邮箱未说明当前路由保持不变")
    if not email_panel.get_by_text(
        "catch-all → owner@example.com", exact=True
    ).is_visible():
        raise AssertionError("待验证目标邮箱未保留当前 catch-all 状态")
    for width in (1024, 768):
        page.set_viewport_size({"width": width, "height": 900})
        wait_for_layout(page)
        panel_overflow = page.evaluate(
            "document.documentElement.scrollWidth - window.innerWidth"
        )
        if panel_overflow > 1:
            raise AssertionError(
                f"{width} 邮箱转发面板横滚 {panel_overflow}px"
            )
        account_scope = email_panel.locator(
            ".email-routing-scope"
        ).first.bounding_box()
        domain_scope = email_panel.locator(
            ".email-routing-scope"
        ).nth(1).bounding_box()
        if (
            not account_scope
            or not domain_scope
            or domain_scope["y"] < account_scope["y"] + account_scope["height"]
        ):
            raise AssertionError(f"{width} 邮箱转发面板未按单列堆叠")
        page.screenshot(
            path=os.path.join(shots, f"email_routing_{width}.png"),
            full_page=True,
        )
    page.set_viewport_size({"width": 1440, "height": 900})
    wait_for_layout(page)
    email_panel.scroll_into_view_if_needed()
    wait_for_shot(ctx, page, 120)
    page.screenshot(path=os.path.join(shots, "email_routing_view_1440.png"))
    page.screenshot(
        path=os.path.join(shots, "email_routing_1440.png"), full_page=True
    )
    page.get_by_role("button", name="切换到深色主题").click()
    wait_for_theme(page, "dark")
    if page.locator("html").get_attribute("data-theme") != "dark":
        raise AssertionError("邮箱转发面板深色主题未生效")
    page.screenshot(
        path=os.path.join(shots, "email_routing_dark_1440.png"),
        full_page=True,
    )
    page.get_by_role("button", name="切换到浅色主题").click()
    wait_for_theme(page, "light")
    if page.locator("html").get_attribute("data-theme") != "light":
        raise AssertionError("邮箱转发面板浅色主题未恢复")

    timer.mark('配置向导：邮箱已验证目标阻断与预览提交。')
    page.get_by_role("link", name="配置向导", exact=True).click()
    page.wait_for_selector("text=域名配置向导", timeout=10_000)
    provision_panel = page.locator("section.panel").filter(
        has_text="域名配置向导"
    )
    provision_target = provision_panel.get_by_label("邮箱转发目标")
    provision_target.wait_for(timeout=10_000)
    provision_target.locator(
        'option[value="owner@example.com"]'
    ).wait_for(state="attached", timeout=10_000)
    option_texts = provision_target.locator("option").all_inner_texts()
    if "owner@example.com" not in option_texts:
        raise AssertionError("provision 未列出已验证目标地址")
    if "new@example.com" in option_texts:
        raise AssertionError("provision 列出了待验证目标地址")
    preview_button = provision_panel.get_by_role(
        "button", name="预览配置"
    )
    if not preview_button.is_disabled():
        raise AssertionError("provision 缺少已验证目标时仍可预览")
    if not provision_panel.get_by_text(
        "邮箱步骤已开启，请选择一个已验证目标地址"
    ).is_visible():
        raise AssertionError("provision 未说明需要选择已验证目标")
    if not provision_panel.get_by_role(
        "button", name="使用 owner@example.com"
    ).is_visible():
        raise AssertionError("provision 未提供使用已验证目标的快捷操作")
    page.screenshot(
        path=os.path.join(shots, "provision_email_blocked_1440.png")
    )
    provision_panel.get_by_role(
        "button", name="使用 owner@example.com"
    ).click()
    if provision_target.input_value() != "owner@example.com":
        raise AssertionError("provision 快捷选择未写入目标地址")
    if preview_button.is_disabled():
        raise AssertionError("provision 选择已验证目标后仍不可预览")
    provision_target.select_option("")
    provision_panel.get_by_role(
        "checkbox", name="邮箱", exact=True
    ).uncheck()
    if preview_button.is_disabled():
        raise AssertionError("provision 关闭邮箱步骤后仍不可预览")
    provision_panel.get_by_role(
        "checkbox", name="邮箱", exact=True
    ).check()
    if not preview_button.is_disabled():
        raise AssertionError("provision 重新开启邮箱步骤后未阻断")
    provision_target.select_option("owner@example.com")
    page.screenshot(
        path=os.path.join(shots, "provision_email_target_1440.png")
    )
    preview_button.click()
    page.wait_for_selector("text=provision 预览已提交", timeout=10_000)
    if not job_posts or job_posts[-1].get("forward_email") != "owner@example.com":
        raise AssertionError("provision 预览未携带已验证目标地址")
    if not job_posts[-1].get("do_email"):
        raise AssertionError("provision 预览未标记邮箱步骤")
    if not any(
        path.endswith("/api/v1/email-routing/complete")
        for _method, path in data_requests
    ):
        raise AssertionError("未提交邮箱转发完成请求")

    timer.mark('高级页域名详情、附件快捷动作与记录表列宽。')
    page.get_by_role("button", name="打开域名详情").click()
    page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    if page.evaluate("window.location.pathname") != "/zones/t1/example.com":
        raise AssertionError("高级页打开域名详情应导航到详情页路由")
    if page.locator("#zone-detail-title").inner_text().strip() != "example.com":
        raise AssertionError("高级页打开的域名详情标题异常")
    page.go_back(wait_until="domcontentloaded")
    page.wait_for_function(
        "window.location.pathname === '/advanced/provision'", timeout=10_000
    )
    page.wait_for_selector("[data-zone-detail-page]", state="detached", timeout=10_000)

    page.get_by_role("link", name="范围附件", exact=True).click()
    page.wait_for_selector("text=白名单 / 重跑清单", timeout=10_000)
    file_input = page.locator(".drop-zone input[type=file]").first
    with tempfile.NamedTemporaryFile(
        "w", suffix=".txt", delete=False, encoding="utf-8"
    ) as handle:
        handle.write("example.com\nshop.example.net\n")
        whitelist_file = handle.name
    file_input.set_input_files(whitelist_file)
    page.wait_for_selector("text=已附加 2 个域名", timeout=10_000)
    os.unlink(whitelist_file)

    page.get_by_role("button", name="打开域名详情").click()
    page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    page.wait_for_selector(
        ".zone-detail-page .records-table tbody tr:not(.skeleton-row)",
        timeout=10_000,
    )
    page.locator(
        ".zone-detail-page .records-table tbody input[type=checkbox]"
    ).first.check()
    page.wait_for_selector("[data-bulk-zone]", timeout=5_000)
    page.locator("[data-bulk-tools-trigger]").click()
    page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
    page.locator('[data-bulk-action="update"]').click()
    page.wait_for_selector(
        "#zone-detail-action-drawer .zd-drawer-shell", timeout=10_000
    )
    page.wait_for_selector("text=白名单 2 域", timeout=10_000)
    page.screenshot(path=os.path.join(shots, "attachment_1440.png"))
    page.locator("#zone-detail-action-drawer").get_by_role(
        "button", name="移除白名单附件"
    ).click()
    page.wait_for_function(
        "!document.querySelector('#zone-detail-action-drawer')?.textContent?.includes('白名单 2 域')",
        timeout=5_000,
    )
    if "白名单 2 域" in page.locator("#zone-detail-action-drawer").inner_text():
        raise AssertionError("移除白名单附件后仍显示附件")
    page.locator("[data-action-drawer-close]").click()
    page.locator("#zone-detail-action-drawer").wait_for(state="hidden", timeout=5_000)

    resize_handle = page.locator('.zone-detail-page .col-resizer[data-column="name"]')
    resize_handle.focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    wait_for_layout(page)
    resized_width = round(
        page.locator(".zone-detail-page .records-table thead th").nth(1).bounding_box()["width"]
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
    page.wait_for_selector(
        ".zone-detail-page .records-table tbody tr:not(.skeleton-row)",
        timeout=10_000,
    )
    wait_for_layout(page)
    reloaded_width = round(
        page.locator(".zone-detail-page .records-table thead th").nth(1).bounding_box()["width"]
    )
    if reloaded_width != resized_width:
        raise AssertionError(
            f"刷新后列宽未保持: {resized_width} -> {reloaded_width}"
        )
    page.locator('.zone-detail-page .col-resizer[data-column="name"]').focus()
    page.keyboard.press("Enter")
    wait_for_layout(page)
    page.locator("[data-zone-detail-back]").click()
    page.wait_for_selector("[data-zone-detail-page]", state="detached", timeout=10_000)
    page.wait_for_selector("[data-zones-page]", timeout=10_000)

    timer.mark('域名管理页批量建域与账号范围计数刷新。')
    page.locator(".sidebar [data-domain-nav]").click()
    page.wait_for_function(
        "window.location.pathname === '/zones'", timeout=10_000
    )
    page.wait_for_selector("[data-zones-page]", timeout=10_000)
    page.wait_for_selector("[data-zone-row]", timeout=10_000)
    if page.locator("[data-zone-row]").count() != 2:
        raise AssertionError("域名管理页未显示账号域名")
    if "ns1.example.com" not in page.locator(
        '[data-zone-row="example.com"]'
    ).inner_text():
        raise AssertionError("域名管理页未显示 nameservers")
    page.locator("[data-add-zone]").click()
    page.wait_for_selector(".zone-add-modal", timeout=10_000)
    param_inputs = page.locator(".zone-params-grid input")
    if (
        param_inputs.nth(0).input_value() != "2"
        or param_inputs.nth(1).input_value() != "0.5"
        or param_inputs.nth(2).input_value() != "5"
    ):
        raise AssertionError("批量建域默认执行参数不符合保守档位")
    page.locator(".zone-add-modal textarea").fill(
        "new.example.org\nexample.com"
    )
    zone_batch_state["scenario"] = "normal"
    page.locator('.zone-add-modal button[type="submit"]').click()
    page.wait_for_selector(".zone-batch-body.is-result", timeout=10_000)
    result_text = page.locator(".zone-add-modal").inner_text()
    if "创建 1" not in result_text or "跳过 1" not in result_text:
        raise AssertionError(f"建域结果汇总异常: {result_text[:300]}")
    if "ns1.new.example.org" not in result_text:
        raise AssertionError("建域结果未显示新 nameservers")
    if "并发 2" not in result_text or "请求间隔 0.5 秒" not in result_text:
        raise AssertionError("建域结果未保留执行参数展示")
    page.screenshot(path=os.path.join(shots, "zones_add_1440.png"))
    page.locator(".zone-add-modal").get_by_role(
        "button", name="完成", exact=True
    ).click()
    page.wait_for_selector(".zone-add-modal", state="detached", timeout=5_000)
    page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 3",
        timeout=10_000,
    )
    page.wait_for_function(
        "document.querySelector('[data-account-scope-trigger] .zones-account-trigger-count')?.textContent?.trim() === '3'",
        timeout=10_000,
    )
    created_scope_options = account_scope_options(page)
    if created_scope_options != [
        {"value": "__all__", "label": "全部账号", "count": "3"},
        {"value": "t1", "label": "t1", "count": "3"},
    ]:
        raise AssertionError(f"建域后账号范围计数未更新: {created_scope_options}")
    if account_scope_display(page)["count"] != "3":
        raise AssertionError("建域后账号范围触发按钮计数未更新")
    timer.mark('域名表排序、粘性列、列宽与显示选项。')
    zone_name_header = page.locator(".zones-table thead th").filter(
        has=page.get_by_role("button", name="域名", exact=True)
    ).first
    zone_name_button = zone_name_header.get_by_role(
        "button", name="域名", exact=True
    )
    if zone_name_header.get_attribute("aria-sort") != "none":
        raise AssertionError("域名表初始 aria-sort 应为 none")
    if page.locator(".zones-sort").is_visible():
        raise AssertionError("桌面域名表头存在时不应显示工具栏排序下拉")
    zone_name_selector = '.zones-table thead th[data-column-key="name"]'

    def reset_zone_sort() -> None:
        width = (page.viewport_size or {}).get("width", 1440)
        selector = (
            "dialog.table-sheet.toolbar-sheet"
            if width <= 800
            else ".popover-panel.toolbar-more-popover"
        )
        more_panel = page.locator(selector)
        page.locator(".zones-toolbar [data-toolbar-more-trigger]").click()
        more_panel.wait_for(state="visible", timeout=5_000)
        more_panel.get_by_role("button", name="重置排序", exact=True).click()
        more_panel.wait_for(state="detached", timeout=5_000)

    zone_name_button.click()
    wait_for_attr(page, zone_name_selector, "aria-sort", "ascending")
    if zone_name_header.get_attribute("aria-sort") != "ascending":
        raise AssertionError("域名表首次点击排序应为升序")
    zone_order = page.locator("[data-zone-row]").evaluate_all(
        "(els) => els.map((el) => el.getAttribute('data-zone-row'))"
    )
    if zone_order != ["example.com", "new.example.org", "shop.example.net"]:
        raise AssertionError(f"域名按名称升序结果异常: {zone_order}")
    zone_name_button.click()
    wait_for_attr(page, zone_name_selector, "aria-sort", "descending")
    if zone_name_header.get_attribute("aria-sort") != "descending":
        raise AssertionError("域名表第二次点击排序应为降序")
    zone_order = page.locator("[data-zone-row]").evaluate_all(
        "(els) => els.map((el) => el.getAttribute('data-zone-row'))"
    )
    if zone_order != ["shop.example.net", "new.example.org", "example.com"]:
        raise AssertionError(f"域名按名称降序结果异常: {zone_order}")
    zone_name_button.click()
    wait_for_attr(page, zone_name_selector, "aria-sort", "ascending")
    if zone_name_header.get_attribute("aria-sort") != "ascending":
        raise AssertionError("域名表第三次点击应切回升序（两态）")
    reset_zone_sort()
    wait_for_attr(page, zone_name_selector, "aria-sort", "none")
    if zone_name_header.get_attribute("aria-sort") != "none":
        raise AssertionError("域名表重置排序后 aria-sort 应回到 none")
    zone_order = page.locator("[data-zone-row]").evaluate_all(
        "(els) => els.map((el) => el.getAttribute('data-zone-row'))"
    )
    if zone_order != ["example.com", "new.example.org", "shop.example.net"]:
        raise AssertionError(f"域名重置排序后未回到默认顺序: {zone_order}")
    zone_status_button = (
        page.locator(".zones-table thead th")
        .filter(has=page.get_by_role("button", name="状态", exact=True))
        .first.get_by_role("button", name="状态", exact=True)
    )
    zone_status_button.click()
    wait_for_attr(
        page, '.zones-table thead th[data-column-key="status"]', "aria-sort", "ascending"
    )
    zone_order = page.locator("[data-zone-row]").evaluate_all(
        "(els) => els.map((el) => el.getAttribute('data-zone-row'))"
    )
    if zone_order != ["example.com", "shop.example.net", "new.example.org"]:
        raise AssertionError(f"域名按状态升序结果异常: {zone_order}")
    reset_zone_sort()
    wait_for_attr(page, zone_name_selector, "aria-sort", "none")
    if (
        page.locator(".zones-table thead .check-cell").evaluate(
            "el => getComputedStyle(el).position"
        )
        != "sticky"
    ):
        raise AssertionError("域名表勾选列未粘左")
    if (
        page.locator(".zones-table thead .sticky-action").evaluate(
            "el => getComputedStyle(el).position"
        )
        != "sticky"
    ):
        raise AssertionError("域名表操作列未粘右")
    resize_handle = page.locator(
        '.zones-table .col-resizer[data-column="name"]'
    )
    width_before = zone_name_header.bounding_box()["width"]
    resize_handle.focus()
    page.keyboard.press("ArrowRight")
    wait_for_layout(page)
    width_after = zone_name_header.bounding_box()["width"]
    if width_after < width_before + 7:
        raise AssertionError(
            f"域名表方向键未增加列宽: {width_before} -> {width_after}"
        )
    saved_width = json.loads(
        page.evaluate("localStorage.getItem('cf-zones-cols')")
    )["widths"]["name"]
    if saved_width != round(width_after):
        raise AssertionError(
            f"域名表列宽未持久化: 实际 {width_after}，存储 {saved_width}"
        )
    resized_width = round(width_after)
    assert_table_baseline(page, ".zones-table")

    zone_display_trigger = page.locator(
        ".zones-toolbar [data-table-display-trigger]"
    )
    zone_display_trigger.click()
    zone_panel = page.locator(".popover-panel.display-panel")
    zone_panel.wait_for(state="visible", timeout=5_000)
    if [
        text.strip()
        for text in zone_panel.locator('[role="tab"]').all_inner_texts()
    ] != ["显示列", "列顺序", "列宽"]:
        raise AssertionError("域名表显示选项页签异常")
    nameservers_checkbox = zone_panel.locator(
        ".display-item", has_text="Nameservers"
    ).locator("input[type=checkbox]")
    nameservers_checkbox.uncheck()
    page.wait_for_function(
        "() => !Array.from(document.querySelectorAll('.zones-table thead th .th-label')).some((el) => el.textContent?.includes('Nameservers'))",
        timeout=5_000,
    )
    if (
        page.locator(".zones-table thead th").filter(
            has=page.get_by_role("button", name="Nameservers", exact=True)
        ).count()
        != 0
    ):
        raise AssertionError("域名表隐藏 Nameservers 后表头仍存在")
    if json.loads(
        page.evaluate("localStorage.getItem('cf-zones-cols')")
    )["columns"].get("nameservers") is not False:
        raise AssertionError("域名表列隐藏未持久化")
    nameservers_checkbox.check()
    page.wait_for_function(
        "() => Array.from(document.querySelectorAll('.zones-table thead th .th-label')).some((el) => el.textContent?.includes('Nameservers'))",
        timeout=5_000,
    )
    zone_panel.get_by_role("tab", name="列顺序", exact=True).click()
    zone_panel.get_by_role("button", name="下移域名", exact=True).click()
    zone_order_keys = page.locator(
        ".zones-table thead th[data-column-key]"
    ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
    if zone_order_keys[:2] != ["status", "name"]:
        raise AssertionError(f"域名表列顺序调整异常: {zone_order_keys}")
    zone_panel.get_by_role(
        "button", name="恢复默认列顺序", exact=True
    ).click()
    wait_for_layout(page)
    zone_panel.get_by_role("button", name="完成", exact=True).click()
    zone_panel.wait_for(state="detached", timeout=5_000)

    timer.mark('域名表条件筛选：按域名过滤、chips 移除恢复。')
    # 域名表条件筛选：按域名过滤、chips 移除恢复。
    zone_condition_trigger = page.locator(".zones-toolbar .filter-trigger")
    zone_condition_trigger.click()
    zone_condition_panel = page.locator(
        ".popover-panel.filter-conditions-panel"
    )
    zone_condition_panel.wait_for(state="visible", timeout=5_000)
    zone_condition_panel.locator(".filter-condition-field").select_option("account")
    account_value_select = zone_condition_panel.get_by_label("第 1 条筛选值")
    account_filter_options = account_value_select.locator("option").evaluate_all(
        "(els) => els.map((el) => ({ value: el.value, text: (el.textContent || '').trim() }))"
    )
    if {"value": "t1", "text": "t1（3）"} not in account_filter_options:
        raise AssertionError(f"条件筛选账号选项缺少缓存计数: {account_filter_options}")
    account_value_select.select_option("t1")
    zone_condition_panel.get_by_role("button", name="应用筛选", exact=True).click()
    zone_condition_panel.wait_for(state="detached", timeout=5_000)
    zone_chips = page.locator(".zones-panel .table-chips-row")
    if "账号 等于 t1" not in zone_chips.inner_text() or "（3）" in zone_chips.inner_text():
        raise AssertionError(f"账号条件 chips 不应包含计数: {zone_chips.inner_text()}")
    zone_chips.get_by_role(
        "button", name="移除筛选：账号 等于 t1", exact=True
    ).click()
    page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 3",
        timeout=5_000,
    )
    zone_condition_trigger.click()
    zone_condition_panel = page.locator(
        ".popover-panel.filter-conditions-panel"
    )
    zone_condition_panel.wait_for(state="visible", timeout=5_000)
    zone_condition_panel.get_by_label("第 1 条筛选值").fill("shop")
    zone_condition_panel.get_by_role(
        "button", name="应用筛选", exact=True
    ).click()
    zone_condition_panel.wait_for(state="detached", timeout=5_000)
    page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 1"
        " && !!document.querySelector('[data-zone-row=\"shop.example.net\"]')",
        timeout=5_000,
    )
    zone_chips = page.locator(".zones-panel .table-chips-row")
    if "域名 包含 shop" not in zone_chips.inner_text():
        raise AssertionError(f"域名条件 chips 异常: {zone_chips.inner_text()}")
    zone_chips.get_by_role(
        "button", name="移除筛选：域名 包含 shop", exact=True
    ).click()
    page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 3",
        timeout=5_000,
    )

    timer.mark('写入旧版平铺列宽，验证刷新后迁移为新偏好结构并保持宽度。')
    # 写入旧版平铺列宽，验证刷新后迁移为新偏好结构并保持宽度。
    page.evaluate(
        "(width) => localStorage.setItem('cf-zones-cols', JSON.stringify({ name: width }))",
        resized_width,
    )
    page.screenshot(path=os.path.join(shots, "zones_table_1440.png"))
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("[data-zones-page]", timeout=10_000)
    select_account_scope(page, "t1")
    page.wait_for_selector("[data-zone-row]", timeout=10_000)
    zone_name_header = page.locator(".zones-table thead th").filter(
        has=page.get_by_role("button", name="域名", exact=True)
    ).first
    if round(zone_name_header.bounding_box()["width"]) != resized_width:
        raise AssertionError(
            f"刷新后域名表列宽未保持: {resized_width} -> {round(zone_name_header.bounding_box()['width'])}"
        )
    migrated_zone_store = json.loads(
        page.evaluate("localStorage.getItem('cf-zones-cols')")
    )
    if migrated_zone_store.get("widths", {}).get("name") != resized_width:
        raise AssertionError(
            f"旧版平铺列宽未迁移: {migrated_zone_store}"
        )
    if not isinstance(migrated_zone_store.get("columnOrder"), list) or not isinstance(
        migrated_zone_store.get("columns"), dict
    ):
        raise AssertionError(
            f"旧版列宽迁移后缺少完整偏好结构: {migrated_zone_store}"
        )
    if migrated_zone_store.get("columnOrder") != [
        "name",
        "status",
        "syncedAt",
        "id",
        "nameservers",
    ] or migrated_zone_store.get("columns", {}).get("syncedAt") is not True:
        raise AssertionError(
            f"旧偏好缺少新增同步时间列时未插入到状态后: {migrated_zone_store}"
        )
    page.evaluate(
        """(width) => localStorage.setItem('cf-zones-cols', JSON.stringify({
          columns: { status: true, id: true, nameservers: true },
          columnOrder: ['name', 'status', 'id', 'nameservers'],
          widths: { name: width, status: 96, id: 200, nameservers: 220 },
        }))""",
        resized_width,
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("[data-zones-page]", timeout=10_000)
    select_account_scope(page, "t1")
    page.wait_for_selector("[data-zone-row]", timeout=10_000)
    inserted_order = page.locator(
        ".zones-table thead th[data-column-key]"
    ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
    if inserted_order != ["name", "status", "syncedAt", "id", "nameservers"]:
        raise AssertionError(
            f"已有列顺序缺少同步时间列时未插入到状态后: {inserted_order}"
        )
    page.locator('.zones-table .col-resizer[data-column="name"]').focus()
    page.keyboard.press("Enter")
    wait_for_layout(page)
    if abs(zone_name_header.bounding_box()["width"] - 210) > 1:
        raise AssertionError("域名表 Enter 未把列宽恢复默认")

    def zone_table_layout_issues() -> list[str]:
        return page.evaluate(
            """() => {
              const table = document.querySelector('.zones-table');
              if (!table) return ['missing-table'];
              const issues = [];
              for (const th of table.querySelectorAll('thead th')) {
                const btn = th.querySelector('button');
                const handle = th.querySelector('.col-resizer');
                if (!btn || !handle) continue;
                const b = btn.getBoundingClientRect();
                const h = handle.getBoundingClientRect();
                if (b.right > h.left + 0.5) {
                  issues.push('表头文字与把手重叠:' + (btn.textContent || '').trim());
                }
              }
              for (const td of table.querySelectorAll('tbody td')) {
                const box = td.getBoundingClientRect();
                for (const el of td.querySelectorAll('button, input, code, time')) {
                  const r = el.getBoundingClientRect();
                  if (r.left < box.left - 0.5 || r.right > box.right + 0.5) {
                    issues.push('单元格内容越界:' + el.tagName + ':' + (el.textContent || '').trim().slice(0, 24));
                  }
                }
              }
              return issues;
            }"""
        )

    default_issues = zone_table_layout_issues()
    if default_issues:
        raise AssertionError(f"域名表默认列宽布局异常: {default_issues}")
    for column_id in ["name", "status", "syncedAt", "id", "nameservers"]:
        column_handle = page.locator(
            f'.zones-table .col-resizer[data-column="{column_id}"]'
        )
        column_handle.focus()
        page.keyboard.press("Home")
        wait_for_layout(page)
        min_issues = zone_table_layout_issues()
        if min_issues:
            raise AssertionError(
                f"域名表 {column_id} 最小列宽布局异常: {min_issues}"
            )
        column_handle.focus()
        page.keyboard.press("Enter")
        wait_for_layout(page)
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.locator('[data-zone-row="new.example.org"] .check-cell input').check()
    page.wait_for_selector(".zones-bulk-bar", timeout=5_000)
    zone_bulk = page.locator(".zones-bulk-bar")
    if "已选 1 个域名" not in zone_bulk.inner_text():
        raise AssertionError(f"域名批量条计数异常: {zone_bulk.inner_text()}")
    zone_header_check = page.locator(
        ".zones-table thead .check-cell input"
    )
    if not page.evaluate(
        "(el) => el.indeterminate", zone_header_check.element_handle()
    ):
        raise AssertionError("域名表头全选未显示半选状态")
    activate_button = zone_bulk.get_by_role(
        "button", name="批量催激活（1）", exact=True
    )
    activation_requests.clear()
    activate_button.click()
    page.wait_for_function(
        "document.querySelector('.toast')?.textContent.includes('已催激活 1 个域名')",
        timeout=10_000,
    )
    if activation_requests != [{"account": "t1", "zone": "new.example.org"}]:
        raise AssertionError(f"批量催激活请求异常: {activation_requests}")
    expected_resource_errors["remaining"] += 1
    activation_failures["remaining"] = 1
    zone_bulk.get_by_role(
        "button", name="批量催激活（1）", exact=True
    ).click()
    page.wait_for_function(
        "document.querySelector('.toast')?.textContent.includes('失败 1 个')",
        timeout=10_000,
    )
    if "已催激活 0 个" not in page.locator(".toast").inner_text():
        raise AssertionError("批量催激活失败汇总异常")
    zone_bulk.get_by_role("button", name="复制 NS", exact=True).click()
    page.wait_for_function(
        "document.querySelector('.toast')?.textContent.includes('已复制 1 个域名的 NS')",
        timeout=10_000,
    )
    copied_ns = page.evaluate("navigator.clipboard.readText()")
    if copied_ns != "new.example.org: ns1.new.example.org ns2.new.example.org":
        raise AssertionError(f"批量复制 NS 内容异常: {copied_ns!r}")
    selected_split = zone_bulk.locator(
        '[data-split-button="zones-export-selected"]'
    )
    selected_split.locator(".split-button-toggle").click()
    selected_split.locator(
        '[data-split-item="offline-selected"]'
    ).wait_for(timeout=5_000)
    if (
        selected_split.locator(".split-button-toggle").get_attribute(
            "aria-expanded"
        )
        != "true"
    ):
        raise AssertionError("导出所选 split button 菜单未展开")
    with page.expect_download() as download_info:
        selected_split.locator(
            '[data-split-item="offline-selected"]'
        ).click()
    download = download_info.value
    export_name = download.suggested_filename
    if not export_name.startswith(
        "zones_detail_offline_selected_"
    ) or not export_name.endswith(".csv"):
        raise AssertionError(f"离线导出所选文件名异常: {export_name}")
    with open(download.path(), "r", encoding="utf-8-sig") as export_file:
        exported = export_file.read()
    exported_rows = list(csv.DictReader(io.StringIO(exported)))
    if (
        list(exported_rows[0].keys()) != DETAIL_CSV_FIELDNAMES
        if exported_rows
        else True
    ):
        raise AssertionError(f"离线导出所选表头异常: {exported[:200]}")
    if (
        len(exported_rows) != 1
        or exported_rows[0]["account"] != "t1"
        or exported_rows[0]["name"] != "new.example.org"
        or exported_rows[0]["source"] != "offline_cache"
        or exported_rows[0]["email_routing_error"] != OFFLINE_EMAIL_NOTE
        or not exported_rows[0]["synced_at"]
        or not exported_rows[0]["exported_at"]
        or exported_rows[0]["error"] != ""
    ):
        raise AssertionError(f"离线导出所选 CSV 内容异常: {exported}")
    page.wait_for_function(
        "document.querySelector('.toast')?.textContent.includes('已离线导出所选缓存 1 行')",
        timeout=10_000,
    )
    zone_header_check.check()
    page.wait_for_function(
        "document.querySelector('.zones-bulk-bar .bulk-count')?.textContent.includes('3')",
        timeout=5_000,
    )
    if not zone_header_check.is_checked():
        raise AssertionError("域名表头全选未选中筛选内全部域名")

    def choose_zone_status(value: str) -> None:
        page.locator(f'[data-zones-kpi-card="{value}"]').click()

    choose_zone_status("pending")
    page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 1",
        timeout=5_000,
    )
    if page.locator(".zones-bulk-bar").count() != 1:
        raise AssertionError("修改状态筛选后不应清空已选域名")
    if "（当前筛选内 1 · 筛选外 2）" not in page.locator(
        ".zones-bulk-bar"
    ).inner_text():
        raise AssertionError("筛选后已选摘要缺少筛选内外计数")
    choose_zone_status("all")
    page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 3",
        timeout=5_000,
    )
    page.locator(".zones-bulk-bar").get_by_role(
        "button", name="清除选择", exact=True
    ).click()
    page.wait_for_selector(".zones-bulk-bar", state="detached", timeout=5_000)
    page.screenshot(path=os.path.join(shots, "zones_1440.png"))

    page.locator('[data-zone-row="shop.example.net"] .check-cell input').check()
    page.locator('[data-zone-row="new.example.org"] .check-cell input').check()
    if "已选 2 个域名" not in page.locator(".zones-bulk-bar").inner_text():
        raise AssertionError("移除前域名选择计数异常")
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("[data-zones-page]", timeout=10_000)
    select_account_scope(page, "t1")
    page.wait_for_selector("[data-zone-row]", timeout=10_000)
    if (
        not page.locator(
            '[data-zone-row="shop.example.net"] .check-cell input'
        ).is_checked()
        or not page.locator(
            '[data-zone-row="new.example.org"] .check-cell input'
        ).is_checked()
        or page.locator(
            '[data-zone-row="example.com"] .check-cell input'
        ).is_checked()
    ):
        raise AssertionError("刷新后未恢复已勾选域名")
    zone_bulk = page.locator(".zones-bulk-bar")
    if "已选 2 个域名" not in zone_bulk.inner_text():
        raise AssertionError("刷新后域名批量条计数异常")
    zone_bulk.get_by_role("button", name="移除域名", exact=True).click()
    remove_modal = page.locator(".remove-zones-modal")
    remove_modal.wait_for(timeout=10_000)
    modal_text = remove_modal.inner_text()
    if (
        "从账号移除域名" not in modal_text
        or "shop.example.net" not in modal_text
        or "new.example.org" not in modal_text
        or "待激活" not in modal_text
        or "已激活" not in modal_text
        or "最多同时移除 2 个域名" not in modal_text
    ):
        raise AssertionError(f"移除确认弹窗内容异常: {modal_text[:300]}")
    if (
        page.evaluate(
            "getComputedStyle(document.querySelector('.remove-zones-modal')).animationName"
        )
        == "none"
    ):
        raise AssertionError("移除弹窗缺少入场过渡动画")
    wait_for_shot(ctx, page, 200)
    page.screenshot(path=os.path.join(shots, "zones_remove_confirm_1440.png"))
    remove_submit = remove_modal.get_by_role(
        "button", name="移除 2 个域名", exact=True
    )
    if remove_submit.is_disabled():
        raise AssertionError("二次确认弹窗内移除按钮应可直接点击")
    if remove_modal.locator("input").count() != 0:
        raise AssertionError("移除弹窗不应要求输入确认词")
    focused_text = page.evaluate(
        "document.activeElement?.textContent?.trim() ?? ''"
    )
    if focused_text != "取消":
        raise AssertionError(f"移除弹窗默认焦点应在取消按钮，实际: {focused_text}")
    zone_delete_requests.clear()
    zone_delete_fail_zones.add("new.example.org")
    expected_resource_errors["remaining"] += 1
    hold_paths.add("/api/v1/zones/delete")
    remove_submit.click()
    page.wait_for_selector(
        '.remove-zones-modal[aria-busy="true"]', timeout=5_000
    )
    page.wait_for_selector(
        '[data-remove-item="shop.example.net"][data-remove-status="running"]',
        timeout=5_000,
    )
    page.wait_for_selector(
        '[data-remove-item="new.example.org"][data-remove-status="running"]',
        timeout=5_000,
    )
    wait_until = time.time() + 5
    while (
        len(held_routes.get("/api/v1/zones/delete", [])) < 2
        and time.time() < wait_until
    ):
        page.wait_for_timeout(50)
    held_batch = list(held_routes.get("/api/v1/zones/delete", []))
    if len(held_batch) != 2:
        raise AssertionError(f"未按并发发出移除请求: {len(held_batch)}")
    live_panel = remove_modal.locator("[data-remove-live]")
    live_text = live_panel.inner_text()
    if (
        "正在并发移除" not in live_text
        or "并发 2" not in live_text
        or "进行中 2/2" not in live_text
        or "已移除 0" not in live_text
        or "等待 0" not in live_text
        or "%" in live_text
    ):
        raise AssertionError(f"移除并发状态展示异常: {live_text}")
    if (
        live_panel.get_attribute("data-remove-concurrency") != "2"
        or live_panel.get_attribute("data-remove-active") != "2"
        or live_panel.locator('[data-remove-slot="active"]').count() != 2
    ):
        raise AssertionError(
            "移除并发槽位未展示 2 路同时进行: "
            f"concurrency={live_panel.get_attribute('data-remove-concurrency')} "
            f"active={live_panel.get_attribute('data-remove-active')}"
        )
    if not remove_modal.get_by_role("button", name="关闭", exact=True).is_disabled():
        raise AssertionError("移除进行中不应允许关闭弹窗")
    if not page.evaluate(
        "getComputedStyle(document.querySelector('.remove-zones-modal .progress-track span')).transitionProperty.includes('width')"
    ):
        raise AssertionError("移除进度条缺少宽度过渡动画")
    page.screenshot(path=os.path.join(shots, "zones_remove_running_1440.png"))
    held_payloads = {
        json.loads(route.request.post_data or "{}").get("zone"): route
        for route in held_batch
    }
    if sorted(held_payloads) != ["new.example.org", "shop.example.net"]:
        raise AssertionError(f"并发移除请求域名异常: {sorted(held_payloads)}")
    for name, held in held_payloads.items():
        payload = json.loads(held.request.post_data or "{}")
        expected_zone_id = "z2" if name == "shop.example.net" else "z3"
        if payload != {
            "account": "t1",
            "zone": name,
            "zone_id": expected_zone_id,
        }:
            raise AssertionError(f"移除请求载荷异常: {payload}")
    held_routes.pop("/api/v1/zones/delete", None)
    shop_delete = held_payloads["shop.example.net"]
    new_delete = held_payloads["new.example.org"]
    ZONES["items"] = [
        z for z in ZONES["items"] if z["name"] != "shop.example.net"
    ]
    ZONES["total"] = len(ZONES["items"])
    shop_delete.fulfill(
        status=200,
        content_type="application/json",
        body=json.dumps(
            {
                "account": "t1",
                "zone": "shop.example.net",
                "zone_id": "z2",
                "deleted": True,
            }
        ),
    )
    page.wait_for_selector(
        '[data-remove-item="shop.example.net"][data-remove-status="removed"]',
        timeout=10_000,
    )
    if (
        not page.locator(
            '[data-remove-item="new.example.org"][data-remove-status="running"]'
        ).count()
        or live_panel.locator('[data-remove-slot="active"]').count() != 1
        or "进行中 1/2" not in live_panel.inner_text()
        or "已移除 1" not in live_panel.inner_text()
    ):
        raise AssertionError("一项完成后并发状态未更新")
    hold_paths.discard("/api/v1/zones/delete")
    new_delete.fulfill(
        status=502,
        content_type="application/json",
        body=json.dumps({"detail": "模拟移除失败"}),
    )
    page.wait_for_selector(
        '[data-remove-item="new.example.org"][data-remove-status="error"]',
        timeout=10_000,
    )
    page.wait_for_selector(".remove-zones-result.is-warning", timeout=10_000)
    result_text = remove_modal.inner_text()
    if "已移除 1 个，1 个失败" not in result_text or "模拟移除失败" not in result_text:
        raise AssertionError(f"移除部分失败结果异常: {result_text[:300]}")
    page.wait_for_function(
        "document.querySelector('[data-zone-row=\"shop.example.net\"]') === null",
        timeout=5_000,
    )
    page.screenshot(path=os.path.join(shots, "zones_remove_result_1440.png"))
    zone_delete_fail_zones.discard("new.example.org")
    remove_modal.get_by_role(
        "button", name="重试失败项（1）", exact=True
    ).click()
    page.wait_for_selector(
        '[data-remove-item="new.example.org"][data-remove-status="removed"]',
        timeout=10_000,
    )
    page.wait_for_selector(".remove-zones-result.is-done", timeout=10_000)
    if "已移除 2 个域名" not in remove_modal.inner_text():
        raise AssertionError("重试失败项后移除汇总异常")
    if not page.evaluate(
        "document.querySelector('.remove-zones-modal .progress-track').classList.contains('done')"
    ):
        raise AssertionError("移除完成进度条未进入完成态")
    if zone_delete_requests != [
        {"account": "t1", "zone": "new.example.org", "zone_id": "z3"}
    ]:
        raise AssertionError(
            f"重试失败项请求序列异常: {zone_delete_requests}"
        )
    remove_modal.get_by_role("button", name="完成", exact=True).click()
    page.wait_for_selector(".remove-zones-modal", state="detached", timeout=5_000)
    page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 1",
        timeout=5_000,
    )
    if page.locator(".zones-bulk-bar").count() != 0:
        raise AssertionError("移除完成后应清空已选域名")

    zones_snapshot = {
        "items": [dict(item) for item in ZONES["items"]],
        "total": ZONES["total"],
    }
    extra_zones = []
    for index in range(20):
        domain = f"stress-{index + 1:02d}.example.com"
        extra_zones.append(
            {
                "name": domain,
                "status": ["moved", "pending", "active"][index % 3],
                "id": f"zs{index + 1}",
                "name_servers": [f"ns1.{domain}", f"ns2.{domain}"],
            }
        )
    ZONES["items"] = [dict(item) for item in ZONES["items"]] + extra_zones
    ZONES["total"] = len(ZONES["items"])
    stress_page = browser.new_page(viewport={"width": 1440, "height": 1000})
    stress_page.on(
        "pageerror",
        lambda exc: errors.append(f"zones stress pageerror: {exc}"),
    )
    stress_page.route("**/api/v1/**", api)
    stress_page.goto(f"{base}/zones", wait_until="domcontentloaded")
    select_account_scope(stress_page, "t1")
    stress_page.wait_for_function(
        "document.querySelectorAll('[data-zone-row]').length === 21",
        timeout=10_000,
    )
    stress_page.locator(
        ".zones-table thead .check-cell input"
    ).check()
    stress_page.locator(".zones-bulk-bar").get_by_role(
        "button", name="移除域名", exact=True
    ).click()
    stress_modal = stress_page.locator(".remove-zones-modal")
    stress_modal.wait_for(timeout=10_000)
    wait_for_shot(ctx, stress_page, 220)
    many_confirm = stress_page.evaluate(
        """() => {
          const list = document.querySelector('.remove-zones-list');
          const rows = [...list.querySelectorAll('.remove-zones-name-row')];
          const box = list.getBoundingClientRect();
          const heights = rows.map((row) => row.getBoundingClientRect().height);
          const first = rows[0]?.getBoundingClientRect();
          return {
            count: rows.length,
            minHeight: Math.min(...heights),
            scrollHeight: list.scrollHeight,
            clientHeight: list.clientHeight,
            firstVisible: !!first && first.top >= box.top - 1 && first.bottom <= box.bottom + 1,
          };
        }"""
    )
    if (
        many_confirm["count"] != 21
        or many_confirm["minHeight"] < 16
        or many_confirm["scrollHeight"] <= many_confirm["clientHeight"]
        or not many_confirm["firstVisible"]
    ):
        raise AssertionError(f"多域名移除确认列表渲染异常: {many_confirm}")
    stress_page.screenshot(
        path=os.path.join(shots, "zones_remove_many_1440.png")
    )
    stress_modal.get_by_role("button", name="取消", exact=True).click()
    stress_page.wait_for_selector(
        ".remove-zones-modal", state="detached", timeout=5_000
    )
    stress_page.set_viewport_size({"width": 390, "height": 900})
    wait_for_layout(stress_page)
    stress_page.locator(".zones-bulk-bar").get_by_role(
        "button", name="移除域名", exact=True
    ).click()
    stress_modal.wait_for(timeout=10_000)
    wait_for_shot(ctx, stress_page, 220)
    many_confirm_mobile = stress_page.evaluate(
        """() => {
          const list = document.querySelector('.remove-zones-list');
          const rows = [...list.querySelectorAll('.remove-zones-name-row')];
          const heights = rows.map((row) => row.getBoundingClientRect().height);
          const modal = document.querySelector('.remove-zones-modal').getBoundingClientRect();
          return {
            count: rows.length,
            minHeight: Math.min(...heights),
            scrollHeight: list.scrollHeight,
            clientHeight: list.clientHeight,
            overflow: document.documentElement.scrollWidth - window.innerWidth,
            modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
          };
        }"""
    )
    if (
        many_confirm_mobile["count"] != 21
        or many_confirm_mobile["minHeight"] < 16
        or many_confirm_mobile["scrollHeight"]
        <= many_confirm_mobile["clientHeight"]
        or many_confirm_mobile["overflow"] > 1
        or not many_confirm_mobile["modalWithin"]
    ):
        raise AssertionError(
            f"390 多域名移除确认弹窗异常: {many_confirm_mobile}"
        )
    stress_page.screenshot(
        path=os.path.join(shots, "zones_remove_many_390.png")
    )
    stress_modal.get_by_role("button", name="取消", exact=True).click()
    stress_page.wait_for_selector(
        ".remove-zones-modal", state="detached", timeout=5_000
    )
    stress_page.set_viewport_size({"width": 1440, "height": 1000})
    wait_for_layout(stress_page)
    stress_page.locator(".zones-bulk-bar").get_by_role(
        "button", name="移除域名", exact=True
    ).click()
    stress_modal.wait_for(timeout=10_000)
    wait_for_shot(ctx, stress_page, 200)
    stress_modal.get_by_role(
        "button", name="移除 21 个域名", exact=True
    ).click()
    stress_page.wait_for_selector(
        ".remove-zones-result.is-done", timeout=20_000
    )
    many_done = stress_page.evaluate(
        """() => {
          const list = document.querySelector('.remove-zones-items');
          const rows = [...list.querySelectorAll('.remove-zones-item')];
          const heights = rows.map((row) => row.getBoundingClientRect().height);
          return {
            count: rows.length,
            minHeight: Math.min(...heights),
            scrollHeight: list.scrollHeight,
            clientHeight: list.clientHeight,
            removed: rows.filter((row) => row.dataset.removeStatus === 'removed').length,
          };
        }"""
    )
    if (
        many_done["count"] != 21
        or many_done["removed"] != 21
        or many_done["minHeight"] < 16
        or many_done["scrollHeight"] <= many_done["clientHeight"]
    ):
        raise AssertionError(f"多域名移除逐项明细渲染异常: {many_done}")
    stress_modal.get_by_role("button", name="完成", exact=True).click()
    stress_page.wait_for_selector(
        ".remove-zones-modal", state="detached", timeout=5_000
    )
    stress_page.close()
    ZONES["items"] = zones_snapshot["items"]
    ZONES["total"] = zones_snapshot["total"]

    timer.mark(
        "DNS 记录选择作用域：本地超 200 原因气泡、服务端 620 快照与失败重试、任务 500 上限。"
    )
    records_state["mode"] = "limit"
    records_state["selection_requests"].clear()
    records_state["selection_fail_remaining"] = 0
    sel_page = browser.new_page(viewport={"width": 1440, "height": 1000})
    sel_errors: list[str] = []
    sel_page.on(
        "pageerror",
        lambda exc: sel_errors.append(f"records selection pageerror: {exc}"),
    )
    sel_page.route("**/api/v1/**", api)
    try:
        sel_page.goto(
            base + "/zones/t1/example.com", wait_until="domcontentloaded"
        )
        sel_page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
        sel_page.wait_for_function(
            "document.querySelectorAll('.zone-detail-page .records-table tbody tr:not(.skeleton-row)').length === 50",
            timeout=10_000,
        )
        if "共 201 条" not in sel_page.locator(".records-footer").inner_text():
            raise AssertionError("本地大记录集分页总数异常")
        sel_scope_trigger = sel_page.locator(
            ".records-toolbar [data-selection-scope-trigger]"
        )
        if sel_scope_trigger.count() != 1:
            raise AssertionError("DNS 记录工具栏缺少选择范围入口")
        sel_scope_trigger.click()
        sel_menu = sel_page.locator(".selection-scope-popover")
        sel_menu.wait_for(state="visible", timeout=5_000)
        wait_for_animations(sel_page, ".selection-scope-popover")
        sel_page.screenshot(
            path=os.path.join(shots, "records_selection_scope_1440.png")
        )
        sel_menu_text = sel_menu.inner_text()
        if (
            "全选当前筛选结果（201）" not in sel_menu_text
            or "当前筛选内已选 0 条，新增选中 201 条" not in sel_menu_text
            or "反选本页（50）" not in sel_menu_text
            or "当前页已选 0 条，将选中全部 50 条" not in sel_menu_text
            or "反选当前筛选结果（201）" not in sel_menu_text
            or "当前筛选内已选 0 条，将选中全部 201 条"
            not in sel_menu_text
            or "全部反选（201）" not in sel_menu_text
            or "扣除已选 0 条，选中其余 201 条" not in sel_menu_text
            or "仅选当前筛选结果" in sel_menu_text
        ):
            raise AssertionError(f"DNS 记录选择范围菜单异常: {sel_menu_text}")
        sel_menu.locator(
            '[data-selection-scope-action="invert-all-filtered"]'
        ).click()
        sel_menu.wait_for(state="detached", timeout=5_000)
        sel_bulk = sel_page.locator("[data-bulk-zone]")
        sel_bulk.wait_for(timeout=5_000)
        if "已选 201 条" not in sel_bulk.inner_text():
            raise AssertionError(
                f"DNS 记录全部反选计数异常: {sel_bulk.inner_text()}"
            )
        sel_scope_trigger.click()
        sel_menu = sel_page.locator(".selection-scope-popover")
        sel_menu.wait_for(state="visible", timeout=5_000)
        selected_menu_text = sel_menu.inner_text()
        if (
            "取消当前筛选已选（201）" not in selected_menu_text
            or "当前筛选内已选 201 条，将全部取消" not in selected_menu_text
            or "取消当前筛选已选（201）"
            not in sel_menu.locator(
                '[data-selection-scope-action="toggle-filtered"]'
            ).inner_text()
            or "全部反选（0）" not in selected_menu_text
            or "扣除已选 201 条，选中其余 0 条" not in selected_menu_text
        ):
            raise AssertionError(
                f"DNS 记录全选态菜单文案异常: {selected_menu_text}"
            )
        sel_page.keyboard.press("Escape")
        sel_menu.wait_for(state="detached", timeout=5_000)
        bulk_posts_before = len(bulk_update_posts)
        for quick_key, expected_text in (
            ("proxied", "200 条可代理记录"),
            ("content", "200 条记录"),
            ("delete", "200 条记录"),
        ):
            quick_btn = sel_page.locator(f'[data-quick-bulk="{quick_key}"]')
            if quick_btn.get_attribute("aria-disabled") != "true":
                raise AssertionError(f"{quick_key} 超限时应为 aria-disabled")
            if quick_btn.get_attribute("title"):
                raise AssertionError(f"{quick_key} 超限原因不应重复原生 title")
            quick_btn.hover()
            quick_tip = sel_page.locator(
                ".popover-panel.action-reason-tooltip"
            )
            quick_tip.wait_for(state="visible", timeout=3_000)
            if expected_text not in quick_tip.inner_text():
                raise AssertionError(
                    f"{quick_key} 超限原因气泡异常: {quick_tip.inner_text()}"
                )
            if sel_page.locator(".popover-panel.action-reason-tooltip").count() != 1:
                raise AssertionError("超限原因气泡应保持唯一")
            if quick_key == "content":
                wait_for_animations(sel_page, ".action-reason-tooltip")
                sel_page.screenshot(
                    path=os.path.join(
                        shots, "records_limit_reason_tooltip_1440.png"
                    )
                )
            sel_page.mouse.move(0, 0)
            quick_tip.wait_for(state="detached", timeout=3_000)
        sel_page.locator('[data-quick-bulk="delete"]').dispatch_event("click")
        if sel_page.locator(".modal").count() != 0:
            raise AssertionError("超限删除按钮点击不应打开确认弹窗")
        sel_page.keyboard.press("Escape")
        if "反选当前页（50）" not in sel_bulk.inner_text():
            raise AssertionError(
                f"DNS 记录批量条反选当前页文案异常: {sel_bulk.inner_text()}"
            )
        sel_page.locator('[data-quick-bulk="invert-page"]').click()
        if "已选 151 条" not in sel_bulk.inner_text():
            raise AssertionError(
                f"DNS 记录反选当前页应保留其他页已选: {sel_bulk.inner_text()}"
            )
        sel_bulk.locator('[data-quick-bulk="clear"]').click()
        sel_bulk.wait_for(state="detached", timeout=5_000)
        if len(bulk_update_posts) != bulk_posts_before:
            raise AssertionError("超限禁用期间不应触发批量写入")

        # 服务端分页：620 条时全选当前筛选调用只读快照，失败保留原选择并可重试。
        records_state["mode"] = "server"
        records_state["selection_requests"].clear()
        sel_page.reload(wait_until="domcontentloaded")
        sel_page.wait_for_selector("[data-zone-detail-page]", timeout=10_000)
        sel_page.wait_for_function(
            "document.querySelectorAll('.zone-detail-page .records-table tbody tr:not(.skeleton-row)').length === 50",
            timeout=10_000,
        )
        if "共 620 条" not in sel_page.locator(".records-footer").inner_text():
            raise AssertionError("服务端分页记录总数异常")
        if "服务端分页" not in sel_page.locator(".zone-detail-mode").inner_text():
            raise AssertionError("大记录集未进入服务端分页模式")
        sel_page.get_by_label("搜索记录", exact=True).fill("server-1")
        sel_page.wait_for_function(
            "document.querySelector('.records-footer')?.textContent?.includes('共 100 条') === true",
            timeout=10_000,
        )
        sel_scope_trigger = sel_page.locator(
            ".records-toolbar [data-selection-scope-trigger]"
        )
        sel_scope_trigger.click()
        sel_menu = sel_page.locator(".selection-scope-popover")
        sel_menu.wait_for(state="visible", timeout=5_000)
        server_menu_text = sel_menu.inner_text()
        if (
            "全选当前筛选结果（100）" not in server_menu_text
            or "全部反选（100）" not in server_menu_text
            or "扣除已选 0 条，选中其余 100 条" not in server_menu_text
        ):
            raise AssertionError(
                f"服务端分页筛选后菜单计数异常: {server_menu_text}"
            )
        sel_menu.locator(
            '[data-selection-scope-action="invert-all-filtered"]'
        ).click()
        sel_menu.wait_for(state="detached", timeout=5_000)
        sel_bulk = sel_page.locator("[data-bulk-zone]")
        sel_page.wait_for_function(
            "document.querySelector('.zd-quick-count')?.textContent?.includes('已选 100 条') && document.querySelector('.zd-quick-count')?.textContent?.includes('当前筛选内 100 · 筛选外 0')",
            timeout=10_000,
        )
        if len(records_state["selection_requests"]) != 1:
            raise AssertionError(
                f"服务端选择快照请求次数异常: {records_state['selection_requests']}"
            )
        first_request = records_state["selection_requests"][0]
        allowed_selection_params = {
            "account",
            "zone",
            "type",
            "search",
            "proxied",
            "condition",
            "match",
        }
        if not set(first_request["keys"]).issubset(allowed_selection_params):
            raise AssertionError(
                f"选择快照携带非法参数: {first_request['keys']}"
            )
        if first_request["query"].get("search") != ["server-1"]:
            raise AssertionError(
                f"选择快照未携带当前筛选: {first_request['query']}"
            )

        sel_page.get_by_label("搜索记录", exact=True).fill("")
        sel_page.wait_for_function(
            "document.querySelector('.records-footer')?.textContent?.includes('共 620 条') === true",
            timeout=10_000,
        )
        records_state["selection_fail_remaining"] = 1
        sel_scope_trigger.click()
        sel_menu = sel_page.locator(".selection-scope-popover")
        sel_menu.wait_for(state="visible", timeout=5_000)
        sel_page.wait_for_function(
            "document.querySelector('[data-selection-scope-action=\"toggle-filtered\"]')?.getAttribute('aria-disabled') !== 'true'",
            timeout=5_000,
        )
        sel_menu.locator(
            '[data-selection-scope-action="toggle-filtered"]'
        ).click()
        sel_menu.wait_for(state="detached", timeout=5_000)
        sel_page.wait_for_function(
            "document.querySelector('.toast')?.textContent?.includes('读取当前筛选结果失败') === true",
            timeout=10_000,
        )
        sel_page.wait_for_function(
            "document.querySelector('[data-selection-scope-trigger]')?.getAttribute('aria-busy') !== 'true'",
            timeout=5_000,
        )
        if "已选 100 条" not in sel_page.locator("[data-bulk-zone]").inner_text():
            raise AssertionError("选择快照失败后不应改写原已选集合")
        sel_scope_trigger.click()
        sel_menu = sel_page.locator(".selection-scope-popover")
        sel_menu.wait_for(state="visible", timeout=5_000)
        retry_menu_text = sel_menu.inner_text()
        if (
            "读取当前筛选结果失败" not in retry_menu_text
            or "全部反选（520）" not in retry_menu_text
            or "扣除已选 100 条，选中其余 520 条" not in retry_menu_text
        ):
            raise AssertionError(
                f"选择快照失败后菜单缺少错误、重试提示或全部反选文案: {retry_menu_text}"
            )
        sel_menu.locator(
            '[data-selection-scope-action="toggle-filtered"]'
        ).click()
        sel_menu.wait_for(state="detached", timeout=5_000)
        sel_page.wait_for_function(
            "document.querySelector('.zd-quick-count')?.textContent?.includes('已选 620 条') === true",
            timeout=10_000,
        )
        if len(records_state["selection_requests"]) != 3:
            raise AssertionError(
                f"选择快照重试请求次数异常: {records_state['selection_requests']}"
            )
        last_request = records_state["selection_requests"][-1]
        if not set(last_request["keys"]).issubset(allowed_selection_params):
            raise AssertionError(
                f"重试快照携带非法参数: {last_request['keys']}"
            )

        # 620 条已选时任务 record_ids 500 上限：默认当前域名全部，已选作用域禁用并提示。
        sel_page.locator("[data-bulk-tools-trigger]").click()
        sel_page.wait_for_selector(".bulk-tools-menu", timeout=5_000)
        sel_page.locator('[data-bulk-action="update"]').click()
        sel_page.wait_for_selector(
            "#zone-detail-action-drawer .zd-drawer-shell", timeout=10_000
        )
        if (
            sel_page.locator(".zd-scope-option.active").inner_text().strip()
            != "当前域名全部记录"
        ):
            raise AssertionError("超过 500 条时任务默认作用域应回退当前域名全部记录")
        selected_scope_option = sel_page.locator(".zd-scope-option").first
        if selected_scope_option.get_attribute("aria-disabled") != "true":
            raise AssertionError("超过 500 条时已选作用域应禁用")
        if selected_scope_option.get_attribute("title"):
            raise AssertionError("已选作用域禁用原因不应使用原生 title")
        selected_scope_option.hover()
        scope_tip = sel_page.locator(".popover-panel.action-reason-tooltip")
        scope_tip.wait_for(state="visible", timeout=3_000)
        if "500" not in scope_tip.inner_text():
            raise AssertionError(f"任务已选作用域上限提示异常: {scope_tip.inner_text()}")
        sel_page.locator("[data-action-drawer-close]").click()
        sel_page.locator("#zone-detail-action-drawer").wait_for(
            state="hidden", timeout=5_000
        )
    finally:
        records_state["mode"] = "default"
        records_state["selection_requests"].clear()
        records_state["selection_fail_remaining"] = 0
        sel_page.close()
    if sel_errors:
        errors.extend(sel_errors[:3])

    timer.mark("域名管理 1001 条选择作用域：在线导出 1000 与刷新所选上限原因气泡。")
    zones_limit_snapshot = {
        "items": list(ZONES["items"]),
        "total": ZONES["total"],
    }
    ZONES["items"] = [
        {
            "name": f"bulk-{i:04d}.example.com",
            "status": "active",
            "id": f"zb{i:04d}",
            "name_servers": [f"ns1.bulk-{i:04d}.example.com", f"ns2.bulk-{i:04d}.example.com"],
        }
        for i in range(1001)
    ]
    ZONES["total"] = len(ZONES["items"])
    limit_page = browser.new_page(viewport={"width": 1440, "height": 1000})
    limit_errors: list[str] = []
    limit_page.on(
        "pageerror",
        lambda exc: limit_errors.append(f"zones limit pageerror: {exc}"),
    )
    limit_page.route("**/api/v1/**", api)
    try:
        limit_page.goto(base + "/zones", wait_until="domcontentloaded")
        limit_page.wait_for_selector("[data-zones-page]", timeout=10_000)
        limit_page.wait_for_function(
            "document.querySelectorAll('[data-zone-row]').length === 50",
            timeout=10_000,
        )
        if "共 1001 条" not in limit_page.locator(".zones-pagination").inner_text():
            raise AssertionError("1001 条域名目录总分页统计异常")
        limit_rows = limit_page.locator("[data-zone-row] .check-cell input")
        for index in range(10):
            limit_rows.nth(index).check()
        limit_bulk = limit_page.locator(".zones-bulk-bar")
        limit_bulk.wait_for(timeout=5_000)
        if "已选 10 个域名" not in limit_bulk.inner_text():
            raise AssertionError(
                f"1001 条目录勾选前 10 条计数异常: {limit_bulk.inner_text()}"
            )
        limit_page.locator("[data-selection-scope-trigger]").click()
        limit_menu = limit_page.locator(".selection-scope-popover")
        limit_menu.wait_for(state="visible", timeout=5_000)
        partial_menu_text = limit_menu.inner_text()
        if (
            "全选当前筛选结果（1001）" not in partial_menu_text
            or "当前筛选内已选 10 条，新增选中 991 条"
            not in partial_menu_text
            or "反选本页（50）" not in partial_menu_text
            or "当前页已选 10 条，将取消 10 条并选中其余 40 条"
            not in partial_menu_text
            or "反选当前筛选结果（1001）" not in partial_menu_text
            or "当前筛选内已选 10 条，将取消 10 条并选中其余 991 条"
            not in partial_menu_text
            or "全部反选（991）" not in partial_menu_text
            or "扣除已选 10 条，选中其余 991 条" not in partial_menu_text
            or "仅选当前筛选结果" in partial_menu_text
        ):
            raise AssertionError(
                f"1001 条目录部分已选菜单文案异常: {partial_menu_text}"
            )
        wait_for_animations(limit_page, ".selection-scope-popover")
        limit_page.screenshot(
            path=os.path.join(shots, "zones_invert_all_partial_1440.png")
        )
        limit_menu.locator(
            '[data-selection-scope-action="invert-all-filtered"]'
        ).click()
        limit_menu.wait_for(state="detached", timeout=5_000)
        if "已选 991 个域名" not in limit_bulk.inner_text():
            raise AssertionError(
                f"1001 条目录全部反选后计数异常: {limit_bulk.inner_text()}"
            )
        limit_bulk.get_by_role("button", name="清除选择", exact=True).click()
        limit_bulk.wait_for(state="detached", timeout=5_000)

        limit_page.locator("[data-selection-scope-trigger]").click()
        limit_menu = limit_page.locator(".selection-scope-popover")
        limit_menu.wait_for(state="visible", timeout=5_000)
        if "全选当前筛选结果（1001）" not in limit_menu.inner_text():
            raise AssertionError(
                f"1001 条目录选择范围菜单计数异常: {limit_menu.inner_text()}"
            )
        limit_menu.locator(
            '[data-selection-scope-action="toggle-filtered"]'
        ).click()
        limit_menu.wait_for(state="detached", timeout=5_000)
        limit_bulk = limit_page.locator(".zones-bulk-bar")
        limit_bulk.wait_for(timeout=5_000)
        if "已选 1001 个域名" not in limit_bulk.inner_text():
            raise AssertionError(
                f"1001 条全选当前筛选结果计数异常: {limit_bulk.inner_text()}"
            )
        limit_split = limit_bulk.locator(
            '[data-split-button="zones-export-selected"]'
        )
        limit_export = limit_split.locator(".split-button-main")
        if limit_export.get_attribute("aria-disabled") != "true":
            raise AssertionError("在线导出超过 1000 条时应为 aria-disabled")
        if limit_export.get_attribute("title"):
            raise AssertionError("在线导出超限不应保留同内容原生 title")
        limit_export.hover()
        export_tip = limit_page.locator(".popover-panel.action-reason-tooltip")
        export_tip.wait_for(state="visible", timeout=3_000)
        if (
            "1000" not in export_tip.inner_text()
            or "1001" not in export_tip.inner_text()
        ):
            raise AssertionError(f"在线导出超限原因气泡异常: {export_tip.inner_text()}")
        if limit_page.locator(".popover-panel.action-reason-tooltip").count() != 1:
            raise AssertionError("在线导出超限原因气泡应保持唯一")
        wait_for_animations(limit_page, ".action-reason-tooltip")
        limit_page.screenshot(
            path=os.path.join(
                shots, "zones_export_limit_reason_tooltip_1440.png"
            )
        )
        limit_page.mouse.move(0, 0)
        export_tip.wait_for(state="detached", timeout=3_000)
        limit_refresh = limit_page.locator("[data-zone-refresh-selected]")
        if limit_refresh.get_attribute("aria-disabled") != "true":
            raise AssertionError("刷新所选超过 1000 条时应为 aria-disabled")
        if limit_refresh.get_attribute("title"):
            raise AssertionError("刷新所选超限不应保留同内容原生 title")
        limit_refresh.hover()
        refresh_tip = limit_page.locator(".popover-panel.action-reason-tooltip")
        refresh_tip.wait_for(state="visible", timeout=3_000)
        if (
            "1000" not in refresh_tip.inner_text()
            or "1001" not in refresh_tip.inner_text()
        ):
            raise AssertionError(f"刷新所选超限原因气泡异常: {refresh_tip.inner_text()}")
        limit_page.mouse.move(0, 0)
        refresh_tip.wait_for(state="detached", timeout=3_000)
        if limit_split.locator(".split-button-toggle").is_disabled():
            raise AssertionError("离线导出所选不应因在线导出超限被一并禁用")
        limit_split.locator(".split-button-toggle").click()
        offline_item = limit_split.locator(
            '[data-split-item="offline-selected"]'
        )
        offline_item.wait_for(state="visible", timeout=3_000)
        if offline_item.is_disabled():
            raise AssertionError("5000 条上限内离线导出所选应保持可用")
        limit_page.keyboard.press("Escape")
    finally:
        limit_page.close()
        ZONES["items"] = zones_limit_snapshot["items"]
        ZONES["total"] = zones_limit_snapshot["total"]
    if limit_errors:
        errors.extend(limit_errors[:3])
