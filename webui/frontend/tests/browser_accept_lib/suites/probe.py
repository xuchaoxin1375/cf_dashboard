# -*- coding: utf-8 -*-
"""网站拨测：站点增删改查、运行历史、筛选导出与取消恢复。"""

from __future__ import annotations

import csv
import json
import os
import time


def run(ctx) -> None:
    api = ctx.api
    assert_table_baseline = ctx.assert_table_baseline
    base = ctx.base
    browser = ctx.browser
    errors = ctx.errors
    expected_resource_errors = ctx.expected_resource_errors
    shots = ctx.shots
    site_probe_state = ctx.site_probe_state
    timer = ctx.timer
    wait_for_attr = ctx.wait_for_attr
    wait_for_layout = ctx.wait_for_layout
    wait_for_shot = ctx.wait_for_shot

    timer.mark('网站拨测：空态、添加与批量导入、设置、运行/历史/筛选/导出、取消、刷新恢复与 404 失效、窄屏卡片。')
    # 网站拨测：空态、添加与批量导入、设置、运行/历史/筛选/导出、取消、刷新恢复与 404 失效、窄屏卡片。
    probe_errors: list[str] = []
    probe_page = browser.new_page(viewport={"width": 1440, "height": 1000})
    probe_page.on(
        "pageerror",
        lambda exc: probe_errors.append(f"site probe pageerror: {exc}"),
    )

    def probe_console(msg) -> None:
        if msg.type != "error":
            return
        if (
            expected_resource_errors["remaining"] > 0
            and "Failed to load resource" in msg.text
        ):
            expected_resource_errors["remaining"] -= 1
            return
        probe_errors.append(f"site probe console-{msg.type}: {msg.text}")

    probe_page.on("console", probe_console)
    probe_page.route("**/api/v1/**", api)
    site_probe_state["items"].clear()
    site_probe_state["histories"].clear()
    site_probe_state["runs"].clear()
    site_probe_state["active_run_id"] = None
    site_probe_state["latest_run"] = None
    site_probe_state["seq"] = 0
    site_probe_state["settings"] = {
        "schedule_enabled": False,
        "schedule_interval_minutes": 60,
        "egress_mode": "direct",
        "doh_provider": "cloudflare",
        "probe_mode": "head",
        "updated_at": "2026-12-24T00:00:00.000+00:00",
    }
    site_probe_state["proxies"] = []
    site_probe_state["proxy_seq"] = 0
    site_probe_state["requests"].clear()
    probe_page.goto(f"{base}/probes", wait_until="domcontentloaded")
    probe_page.wait_for_selector("[data-site-probes-page]", timeout=10_000)
    if not probe_page.get_by_text("还没有拨测站点", exact=True).is_visible():
        raise AssertionError("网站拨测空态文案缺失")
    if not probe_page.locator(
        '.sidebar .nav-link[aria-current="page"]', has_text="网站拨测"
    ).count():
        raise AssertionError("侧栏网站拨测未高亮")
    probe_page.screenshot(
        path=os.path.join(shots, "site_probes_empty_1440.png")
    )

    timer.mark('添加单个站点。')
    # 添加单个站点。
    probe_page.locator("[data-site-probe-add-trigger]").click()
    probe_page.wait_for_selector(".site-probe-add-modal", timeout=10_000)
    add_modal = probe_page.locator(".site-probe-add-modal")
    add_modal.locator("#site-probe-host").fill("Example.COM")
    add_modal.locator("#site-probe-note").fill("主站")
    add_modal.get_by_role("button", name="添加站点", exact=True).click()
    probe_page.wait_for_selector(
        ".site-probe-add-modal", state="detached", timeout=5_000
    )
    probe_page.wait_for_selector('[data-site-row="example.com"]', timeout=5_000)
    example_row = probe_page.locator('[data-site-row="example.com"]')
    if "主站" not in example_row.inner_text() or "未拨测" not in example_row.inner_text():
        raise AssertionError("新增站点行内容异常")

    timer.mark('打开新增弹窗测试单站 400 错误提示。')
    # 打开新增弹窗测试单站 400 错误提示。
    probe_page.locator("[data-site-probe-add-trigger]").click()
    probe_page.wait_for_selector(".site-probe-add-modal", timeout=10_000)
    add_modal = probe_page.locator(".site-probe-add-modal")
    add_modal.locator("#site-probe-host").fill("bad host")
    expected_resource_errors["remaining"] += 1
    add_modal.get_by_role("button", name="添加站点", exact=True).click()
    add_modal.locator(".inline-warning").wait_for(timeout=5_000)
    if "主机名格式错误" not in add_modal.locator(".inline-warning").inner_text():
        raise AssertionError("新增站点错误提示未展示服务端 detail")
    add_modal.get_by_role("button", name="取消", exact=True).click()
    probe_page.wait_for_selector(
        ".site-probe-add-modal", state="detached", timeout=5_000
    )

    timer.mark('批量导入：粘贴 + 结果统计 + 无效条目明细。')
    # 批量导入：粘贴 + 结果统计 + 无效条目明细。
    probe_page.locator("[data-site-probe-add-trigger]").click()
    probe_page.wait_for_selector(".site-probe-add-modal", timeout=10_000)
    add_modal = probe_page.locator(".site-probe-add-modal")
    add_modal.get_by_role("tab", name="批量导入").click()
    add_modal.locator("#site-probe-bulk-content").fill(
        "example.com\nshop.example.net\ndown.example.org\ndns.example.org\n"
        "probe.example.org\nbad host\n"
    )
    add_modal.get_by_role("button", name="开始导入", exact=True).click()
    add_modal.locator("[data-site-probe-import-result]").wait_for(
        timeout=5_000
    )
    import_text = add_modal.locator("[data-site-probe-import-result]").inner_text()
    if "新增 4" not in import_text or "已存在 1" not in import_text or "无效 1" not in import_text:
        raise AssertionError(f"批量导入统计异常: {import_text}")
    if "bad host" not in import_text:
        raise AssertionError("批量导入未展示无效条目")
    timer.mark('文件导入：隐藏文件输入设置 .csv 文件并导入。')
    # 文件导入：隐藏文件输入设置 .csv 文件并导入。
    add_modal.locator('input[type="file"]').set_input_files(
        {
            "name": "probe_sites.csv",
            "mimeType": "text/csv",
            "buffer": b"file.example.com\nbad csv host\n",
        }
    )
    probe_page.wait_for_function(
        "document.querySelector('#site-probe-bulk-content')?.value.includes('file.example.com')",
        timeout=5_000,
    )
    add_modal.get_by_role("button", name="开始导入", exact=True).click()
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-import-result]')?.textContent?.includes('新增 1')",
        timeout=5_000,
    )
    add_modal.get_by_role("button", name="完成", exact=True).click()
    probe_page.wait_for_selector(
        ".site-probe-add-modal", state="detached", timeout=5_000
    )
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 6",
        timeout=10_000,
    )
    if probe_page.locator(".site-probe-metric.is-ok strong").inner_text() != "0":
        raise AssertionError("初始正常计数应为 0")
    probe_page.screenshot(
        path=os.path.join(shots, "site_probes_table_1440.png")
    )

    timer.mark('搜索、清空、结论筛选与列宽持久化。')
    # 搜索、清空、结论筛选与列宽持久化。
    probe_page.get_by_label("搜索站点").fill("shop")
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 1"
        " && !!document.querySelector('[data-site-row=\"shop.example.net\"]')",
        timeout=5_000,
    )
    probe_page.get_by_role("button", name="清空搜索", exact=True).click()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 6",
        timeout=5_000,
    )
    probe_page.get_by_label("结论筛选").select_option("untested")
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 6",
        timeout=5_000,
    )
    probe_page.get_by_label("结论筛选").select_option("all")

    timer.mark('拨测条件筛选：按备注/站点条件过滤并移除 chip。')
    # 拨测条件筛选：按备注/站点条件过滤并移除 chip。
    probe_condition_trigger = probe_page.locator(
        ".site-probe-toolbar .filter-trigger"
    )
    probe_condition_trigger.click()
    probe_condition_panel = probe_page.locator(
        ".popover-panel.filter-conditions-panel"
    )
    probe_condition_panel.wait_for(state="visible", timeout=5_000)
    probe_condition_panel.get_by_label("第 1 条筛选值").fill("shop")
    probe_condition_panel.get_by_role(
        "button", name="应用筛选", exact=True
    ).click()
    probe_condition_panel.wait_for(state="detached", timeout=5_000)
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 1"
        " && !!document.querySelector('[data-site-row=\"shop.example.net\"]')",
        timeout=5_000,
    )
    probe_chips = probe_page.locator(".site-probes-panel .table-chips-row")
    if "站点 包含 shop" not in probe_chips.inner_text():
        raise AssertionError(f"拨测条件 chips 异常: {probe_chips.inner_text()}")
    probe_chips.get_by_role(
        "button", name="移除筛选：站点 包含 shop", exact=True
    ).click()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 6",
        timeout=5_000,
    )
    if probe_page.locator(".site-probes-panel .table-chips-row").count() != 0:
        raise AssertionError("移除拨测条件后 chips 行未隐藏")
    probe_page.locator('.col-resizer[data-column="host"]').focus()
    probe_page.keyboard.press("ArrowRight")
    wait_for_layout(probe_page)
    stored_widths = probe_page.evaluate(
        "JSON.parse(localStorage.getItem('cf-site-probes-cols') || '{}')"
    )
    if (stored_widths.get("widths") or {}).get("host", 0) < 178:
        raise AssertionError(f"列宽未写入 localStorage: {stored_widths}")
    probe_page.locator('.col-resizer[data-column="host"]').focus()
    probe_page.keyboard.press("Enter")
    wait_for_layout(probe_page)
    layout_issues = probe_page.evaluate(
        """() => {
          const bad = [];
          document.querySelectorAll('.site-probe-table thead th').forEach((th, index) => {
            const res = th.querySelector('.col-resizer');
            if (!res) return;
            const r = res.getBoundingClientRect();
            const b = th.getBoundingClientRect();
            if (r.right > b.right + 1 || r.bottom > b.bottom + 1) {
              bad.push(`resizer:${index}`);
            }
          });
          document.querySelectorAll('.site-probe-table tbody td').forEach((td, index) => {
            const box = td.getBoundingClientRect();
            const child = td.querySelector('.site-probe-host-cell, .site-probe-verdict-cell, .site-probe-failure-cell, .site-probe-value');
            if (!child) return;
            const r = child.getBoundingClientRect();
            if (r.right > box.right + 1) bad.push(`cell:${index}`);
          });
          return bad;
        }"""
    )
    if layout_issues:
        raise AssertionError(f"拨测表格单元格越界: {layout_issues[:6]}")

    assert_table_baseline(probe_page, ".site-probe-table")
    probe_display_trigger = probe_page.locator(
        ".site-probe-toolbar [data-table-display-trigger]"
    )
    probe_display_trigger.click()
    probe_panel = probe_page.locator(".popover-panel.display-panel")
    probe_panel.wait_for(state="visible", timeout=5_000)
    if [
        text.strip()
        for text in probe_panel.locator('[role="tab"]').all_inner_texts()
    ] != ["显示列", "列顺序", "列宽"]:
        raise AssertionError("拨测表显示选项页签异常")
    home_checkbox = probe_panel.locator(
        ".display-item", has_text="首页"
    ).locator("input[type=checkbox]")
    home_checkbox.uncheck()
    probe_page.wait_for_function(
        "() => !Array.from(document.querySelectorAll('.site-probe-table thead th .th-label')).some((el) => el.textContent?.includes('首页'))",
        timeout=5_000,
    )
    if (
        probe_page.locator(".site-probe-table thead th .th-label")
        .filter(has_text="首页")
        .count()
        != 0
    ):
        raise AssertionError("拨测表隐藏首页列后表头仍存在")
    if json.loads(
        probe_page.evaluate("localStorage.getItem('cf-site-probes-cols')")
    )["columns"].get("home") is not False:
        raise AssertionError("拨测表列隐藏未持久化")
    home_checkbox.check()
    probe_page.wait_for_function(
        "() => Array.from(document.querySelectorAll('.site-probe-table thead th .th-label')).some((el) => el.textContent?.includes('首页'))",
        timeout=5_000,
    )
    if (
        probe_page.locator(".site-probe-table thead th .th-label")
        .filter(has_text="首页")
        .count()
        != 1
    ):
        raise AssertionError("拨测表重新显示首页列失败")
    probe_panel.get_by_role("tab", name="列顺序", exact=True).click()
    probe_panel.get_by_role("button", name="下移站点", exact=True).click()
    probe_order_keys = probe_page.locator(
        ".site-probe-table thead th[data-column-key]"
    ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
    if probe_order_keys[:2] != ["verdict", "host"]:
        raise AssertionError(f"拨测表列顺序调整异常: {probe_order_keys}")
    probe_panel.get_by_role(
        "button", name="恢复默认列顺序", exact=True
    ).click()
    wait_for_layout(probe_page)
    probe_panel.get_by_role("button", name="完成", exact=True).click()
    probe_panel.wait_for(state="detached", timeout=5_000)

    timer.mark('设置弹窗：默认值、探测方式、拨测代理快捷填入/连接测试/保存前校验与保存。')
    # 设置弹窗：默认值、探测方式、拨测代理快捷填入/连接测试/保存前校验与保存。
    probe_page.locator("[data-site-probe-settings-trigger]").click()
    probe_page.wait_for_selector(".site-probe-settings-modal", timeout=10_000)
    settings_modal = probe_page.locator(".site-probe-settings-modal")
    if settings_modal.get_by_label("启用定时自动拨测").is_checked():
        raise AssertionError("定时拨测默认应关闭")
    if settings_modal.get_by_label("定时间隔（分钟）").input_value() != "60":
        raise AssertionError("定时间隔默认应为 60")
    if settings_modal.get_by_label("出口模式").input_value() != "direct":
        raise AssertionError("出口模式默认应为直连")
    if settings_modal.get_by_label("探测方式").input_value() != "head":
        raise AssertionError("探测方式默认应为轻量 HEAD")
    if settings_modal.locator(".site-probe-proxy-item").count() != 0:
        raise AssertionError("拨测代理默认应为空")
    settings_modal.get_by_label("出口模式").select_option("proxy")
    settings_modal.locator(".inline-warning").wait_for(timeout=5_000)
    if "已选择“走拨测代理”" not in settings_modal.inner_text():
        raise AssertionError("设置弹窗缺少拨测代理不可用提示")
    settings_modal.get_by_role("button", name="保存设置", exact=True).click()
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-settings-modal')?.textContent?.includes('至少需要一个启用的拨测代理')",
        timeout=5_000,
    )
    timer.mark('发现本机代理：只读候选、来源说明、逐个添加与已添加状态。')
    # 发现本机代理：只读候选、来源说明、逐个添加与已添加状态。
    settings_modal.locator("[data-site-probe-proxy-discover]").click()
    settings_modal.locator("[data-site-probe-discovered]").wait_for(
        timeout=5_000
    )
    discovered_text = settings_modal.locator(
        "[data-site-probe-discovered]"
    ).inner_text()
    if (
        "发现的本机代理" not in discovered_text
        or "已检查 4 个候选端口" not in discovered_text
        or "跳过 2 个" not in discovered_text
        or "运行时 API" not in discovered_text
        or "xray.exe" not in discovered_text
    ):
        raise AssertionError(f"本机代理发现结果展示异常: {discovered_text}")
    if settings_modal.locator(".site-probe-discovered-item").count() != 2:
        raise AssertionError("本机代理发现候选数量异常")
    if not any(
        method == "GET" and path == "/api/v1/site-probes/proxy/discover"
        for method, path, _payload in site_probe_state["requests"]
    ):
        raise AssertionError("未调用本机代理发现接口")
    settings_modal.locator(
        '[data-discovered-proxy="http://127.0.0.1:7897"] button'
    ).click()
    if settings_modal.locator(".site-probe-proxy-item").count() != 1:
        raise AssertionError("添加发现的本机代理后列表未更新")
    if not settings_modal.locator(
        '[data-discovered-proxy="http://127.0.0.1:7897"] button'
    ).is_disabled():
        raise AssertionError("已添加的发现候选未显示为已添加")
    timer.mark('快捷填入与粘贴带凭据地址，界面只显示脱敏地址。')
    # 快捷填入与粘贴带凭据地址，界面只显示脱敏地址。
    settings_modal.get_by_role(
        "button", name="v2rayN HTTP 10809", exact=True
    ).click()
    if settings_modal.locator(".site-probe-proxy-item").count() != 2:
        raise AssertionError("快捷填入本地代理后列表未更新")
    settings_modal.locator("#site-probe-proxy-add-url").fill(
        "http://user:secret@127.0.0.1:7890"
    )
    settings_modal.locator(".site-probe-proxy-add-row").get_by_role(
        "button", name="添加", exact=True
    ).click()
    if settings_modal.locator(".site-probe-proxy-item").count() != 3:
        raise AssertionError("添加带凭据拨测代理后列表数量不符")
    settings_text = settings_modal.inner_text()
    if "secret" in settings_text or "http://127.0.0.1:7890" not in settings_text:
        raise AssertionError("拨测代理地址未脱敏展示或缺少地址")
    settings_modal.get_by_role(
        "button", name="测试连通性", exact=True
    ).click()
    settings_modal.locator(".site-probe-proxy-test.is-ok").first.wait_for(
        timeout=5_000
    )
    if "可用" not in settings_modal.locator(
        ".site-probe-proxy-test"
    ).first.inner_text():
        raise AssertionError("拨测代理连通性测试结果未展示")
    timer.mark('单项开关切换后保存。')
    # 单项开关切换后保存。
    settings_modal.locator(".site-probe-proxy-item .switch").nth(0).click()
    if settings_modal.locator(
        ".site-probe-proxy-item input[type=checkbox]"
    ).nth(0).is_checked():
        raise AssertionError("拨测代理单项开关未关闭")
    settings_modal.locator(".site-probe-proxy-item .switch").nth(0).click()
    settings_modal.get_by_label("探测方式").select_option("standard")
    settings_modal.get_by_label("DoH 主解析器").select_option("google")
    settings_modal.locator(".switch-row .switch").click()
    if not settings_modal.get_by_label("启用定时自动拨测").is_checked():
        raise AssertionError("点击开关后定时拨测未勾选")
    settings_modal.get_by_label("定时间隔（分钟）").fill("15")
    settings_modal.get_by_role("button", name="保存设置", exact=True).click()
    probe_page.wait_for_selector(
        ".site-probe-settings-modal", state="detached", timeout=5_000
    )
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-status-lines')?.textContent?.includes('每 15 分钟')",
        timeout=5_000,
    )
    status_text = probe_page.locator(".site-probe-status-lines").inner_text()
    if "标准（GET）" not in status_text or "走拨测代理（3/3 启用）" not in status_text:
        raise AssertionError(f"拨测摘要未显示探测方式或代理状态: {status_text}")
    settings_saved = site_probe_state["settings"]
    if (
        not settings_saved["schedule_enabled"]
        or settings_saved["doh_provider"] != "google"
        or settings_saved["probe_mode"] != "standard"
        or settings_saved["egress_mode"] != "proxy"
    ):
        raise AssertionError(f"设置未保存: {settings_saved}")
    if len(site_probe_state["proxies"]) != 3:
        raise AssertionError(
            f"拨测代理未保存: {site_probe_state['proxies']}"
        )
    if "secret" in status_text:
        raise AssertionError("拨测摘要泄露代理凭据")

    timer.mark('正常轮次：运行面板、终态、结论计数、筛选、排序与导出。')
    # 正常轮次：运行面板、终态、结论计数、筛选、排序与导出。
    site_probe_state["run_scenario"] = "normal"
    probe_page.locator("[data-site-probe-run-all]").click()
    probe_page.wait_for_selector("[data-site-probe-run]", timeout=10_000)
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="done"]', timeout=10_000
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"shop.example.net\"]')?.getAttribute('data-site-verdict') === 'suspected_suspended'",
        timeout=10_000,
    )
    expected_verdicts = {
        "example.com": "ok",
        "shop.example.net": "suspected_suspended",
        "down.example.org": "web_unreachable",
        "dns.example.org": "dns_error",
        "probe.example.org": "probe_error",
        "file.example.com": "ok",
    }
    for host, verdict in expected_verdicts.items():
        attr = probe_page.locator(f'[data-site-row="{host}"]').get_attribute(
            "data-site-verdict"
        )
        if attr != verdict:
            raise AssertionError(f"{host} 结论异常: {attr} != {verdict}")
    if probe_page.locator(".site-probe-metric.is-ok strong").inner_text() != "2":
        raise AssertionError("正常计数应为 2")
    if probe_page.locator(".site-probe-metric.is-suspected strong").inner_text() != "1":
        raise AssertionError("疑似停止解析计数应为 1")
    if "连续异常 1 次" not in probe_page.locator(
        '[data-site-row="shop.example.net"]'
    ).inner_text():
        raise AssertionError("连续异常计数缺失")
    run_panel_text = probe_page.locator(".site-probe-run-panel").inner_text()
    if run_panel_text.find("拨测完成") < 0:
        raise AssertionError("轮次完成态文案缺失")
    if "方式：标准（GET）" not in run_panel_text:
        raise AssertionError("运行面板未显示探测方式")
    probe_page.screenshot(
        path=os.path.join(shots, "site_probes_run_done_1440.png")
    )

    probe_page.get_by_label("结论筛选").select_option("suspected_suspended")
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 1"
        " && !!document.querySelector('[data-site-row=\"shop.example.net\"]')",
        timeout=5_000,
    )
    probe_page.get_by_label("结论筛选").select_option("all")
    probe_page.get_by_label("仅看异常").check()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 4",
        timeout=5_000,
    )
    probe_page.get_by_label("仅看异常").uncheck()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 6",
        timeout=5_000,
    )

    site_header_button = probe_page.locator(
        ".site-probe-table thead th button", has_text="站点"
    ).first
    site_header_button.click()
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row]')?.getAttribute('data-site-row') === 'dns.example.org'",
        timeout=5_000,
    )
    first_row = probe_page.locator("[data-site-row]").first.get_attribute(
        "data-site-row"
    )
    if first_row != "dns.example.org":
        raise AssertionError(f"站点升序排序异常: {first_row}")
    site_header_button.click()
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row]')?.getAttribute('data-site-row') === 'shop.example.net'",
        timeout=5_000,
    )
    first_row = probe_page.locator("[data-site-row]").first.get_attribute(
        "data-site-row"
    )
    if first_row != "shop.example.net":
        raise AssertionError(f"站点降序排序异常: {first_row}")
    probe_page.get_by_role("button", name="重置排序", exact=True).click()
    wait_for_layout(probe_page)

    with probe_page.expect_download() as probe_download_info:
        probe_page.locator("[data-site-probe-export]").click()
    probe_download = probe_download_info.value
    if not probe_download.suggested_filename.startswith(
        "site_probe_results_"
    ) or not probe_download.suggested_filename.endswith(".csv"):
        raise AssertionError(
            f"拨测导出文件名异常: {probe_download.suggested_filename}"
        )
    probe_csv_path = probe_download.path()
    with open(probe_csv_path, encoding="utf-8-sig", newline="") as csv_handle:
        exported_rows = list(csv.DictReader(csv_handle))
    if len(exported_rows) != 6:
        raise AssertionError(f"拨测导出条数异常: {len(exported_rows)}")
    exported_shop = next(
        row for row in exported_rows if row["host"] == "shop.example.net"
    )
    if exported_shop["verdict"] != "疑似停止解析":
        raise AssertionError(f"拨测导出结论异常: {exported_shop}")
    if "domain is parked" not in exported_shop["reasons"]:
        raise AssertionError("拨测导出缺少原因摘要")
    if exported_shop.get("probe_mode") != "standard":
        raise AssertionError(f"拨测导出缺少探测方式: {exported_shop}")

    timer.mark('历史弹窗。')
    # 历史弹窗。
    probe_page.locator('[data-site-row="shop.example.net"]').get_by_role(
        "button", name="历史", exact=True
    ).click()
    probe_page.wait_for_selector(".site-probe-history-modal", timeout=10_000)
    history_modal = probe_page.locator(".site-probe-history-modal")
    history_modal.locator(".site-probe-history-table tbody tr").first.wait_for(
        timeout=5_000
    )
    history_text = history_modal.inner_text()
    if (
        "疑似停止解析" not in history_text
        or "domain is parked" not in history_text
        or "标准（GET）" not in history_text
    ):
        raise AssertionError(f"历史弹窗内容异常: {history_text[:300]}")
    probe_page.screenshot(
        path=os.path.join(shots, "site_probes_history_1440.png")
    )
    history_modal.locator('header button[aria-label="关闭"]').click()
    probe_page.wait_for_selector(
        ".site-probe-history-modal", state="detached", timeout=5_000
    )

    timer.mark('编辑备注与启用状态、批量启用、单条移除确认。')
    # 编辑备注与启用状态、批量启用、单条移除确认。
    probe_page.locator('[data-site-row="file.example.com"]').get_by_role(
        "button", name="编辑", exact=True
    ).click()
    probe_page.wait_for_selector(".site-probe-edit-modal", timeout=10_000)
    edit_modal = probe_page.locator(".site-probe-edit-modal")
    edit_modal.locator("#site-probe-edit-note").fill("文件导入")
    edit_modal.locator(".switch").click()
    if edit_modal.get_by_label("启用拨测").is_checked():
        raise AssertionError("点击编辑弹窗开关后应取消启用")
    edit_modal.get_by_role("button", name="保存修改", exact=True).click()
    probe_page.wait_for_selector(
        ".site-probe-edit-modal", state="detached", timeout=5_000
    )
    file_site = next(
        item
        for item in site_probe_state["items"]
        if item["host"] == "file.example.com"
    )
    if file_site["enabled"] or file_site["note"] != "文件导入":
        raise AssertionError(f"编辑站点未保存: {file_site}")
    probe_page.locator('[data-site-row="file.example.com"] input[type="checkbox"]').check()
    probe_page.locator(".site-probe-bulk-bar").wait_for(timeout=5_000)
    probe_page.locator(".site-probe-bulk-bar").get_by_role(
        "button", name="启用所选", exact=True
    ).click()
    deadline = time.time() + 5
    while not file_site["enabled"] and time.time() < deadline:
        probe_page.wait_for_timeout(20)
    if not file_site["enabled"]:
        raise AssertionError("批量启用未生效")
    probe_page.locator(".site-probe-bulk-bar").get_by_role(
        "button", name="清除", exact=True
    ).click()
    probe_page.locator(
        '[data-site-row="file.example.com"] button[aria-label="移出 file.example.com"]'
    ).click()
    remove_modal = probe_page.locator(".site-probe-remove-modal")
    remove_modal.wait_for(timeout=10_000)
    if "同时删除" not in remove_modal.inner_text() and "历史结果" not in remove_modal.inner_text():
        raise AssertionError("移除确认缺少历史删除提示")
    remove_modal.get_by_role("button", name="取消", exact=True).click()
    probe_page.wait_for_selector(
        ".site-probe-remove-modal", state="detached", timeout=5_000
    )
    probe_page.locator(
        '[data-site-row="file.example.com"] button[aria-label="移出 file.example.com"]'
    ).click()
    remove_modal.wait_for(timeout=10_000)
    remove_modal.get_by_role("button", name="移出 1 个站点", exact=True).click()
    probe_page.wait_for_selector(
        ".site-probe-remove-modal", state="detached", timeout=5_000
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"file.example.com\"]') === null",
        timeout=10_000,
    )
    if any(item["host"] == "file.example.com" for item in site_probe_state["items"]):
        raise AssertionError("移除站点后 mock 列表仍存在")

    timer.mark('运行中刷新恢复，模拟服务重启 -> 轮次 404 失效提示与关闭快照。')
    # 运行中刷新恢复，模拟服务重启 -> 轮次 404 失效提示与关闭快照。
    site_probe_state["run_scenario"] = "hold"
    probe_page.locator("[data-site-probe-run-all]").click()
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="running"]', timeout=10_000
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-run]')?.textContent?.includes('当前处理')",
        timeout=8_000,
    )
    hold_run_id = site_probe_state["active_run_id"]
    if not hold_run_id:
        raise AssertionError("运行中轮次未记录 active_run_id")
    probe_page.reload(wait_until="domcontentloaded")
    probe_page.wait_for_selector("[data-site-probes-page]", timeout=10_000)
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="running"]', timeout=10_000
    )
    if "当前处理" not in probe_page.locator("[data-site-probe-run]").inner_text():
        raise AssertionError("刷新后未恢复运行中轮次进度")
    site_probe_state["active_run_id"] = None
    site_probe_state["stale_runs"].add(hold_run_id)
    expected_resource_errors["remaining"] += 1
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-run]')?.textContent?.includes('轮次已失效')",
        timeout=8_000,
    )
    probe_page.get_by_role("button", name="关闭快照", exact=True).click()
    probe_page.wait_for_selector("[data-site-probe-run]", state="detached", timeout=5_000)

    timer.mark('取消进行中的轮次：已完成结果保留，状态终态为 cancelled。')
    # 取消进行中的轮次：已完成结果保留，状态终态为 cancelled。
    site_probe_state["run_scenario"] = "hold"
    probe_page.locator("[data-site-probe-run-all]").click()
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="running"]', timeout=10_000
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-run]')?.textContent?.includes('当前处理')",
        timeout=8_000,
    )
    cancel_run_id = site_probe_state["active_run_id"]
    probe_page.get_by_role("button", name="取消拨测", exact=True).click()
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="cancelled"]', timeout=10_000
    )
    if "拨测已取消" not in probe_page.locator("[data-site-probe-run]").inner_text():
        raise AssertionError("取消后终态文案异常")
    cancelled_run = site_probe_state["runs"][cancel_run_id]["snapshot"]
    if cancelled_run["status"] != "cancelled" or not site_probe_state["latest_run"] or site_probe_state["latest_run"]["status"] != "cancelled":
        raise AssertionError("取消轮次未收敛为 cancelled 并写入最近轮次")
    if site_probe_state["active_run_id"] is not None:
        raise AssertionError("取消后 active_run_id 未清空")
    probe_page.get_by_role("button", name="关闭结果", exact=True).click()
    probe_page.wait_for_selector("[data-site-probe-run]", state="detached", timeout=5_000)

    timer.mark('390/1024 窄屏卡片、无页面横滚与设置弹窗不横滚。')
    # 390/1024 窄屏卡片、无页面横滚与设置弹窗不横滚。
    probe_page.set_viewport_size({"width": 390, "height": 900})
    wait_for_layout(probe_page)
    if probe_page.locator(".site-probe-table-wrap").is_visible():
        raise AssertionError("390 网站拨测不应显示桌面表格")
    if not probe_page.locator(".site-probe-cards .zone-card").first.is_visible():
        raise AssertionError("390 网站拨测未切换为卡片")
    overflow = probe_page.evaluate(
        "document.documentElement.scrollWidth - window.innerWidth"
    )
    if overflow > 1:
        raise AssertionError(f"390 网站拨测页面横滚 {overflow}px")
    probe_page.screenshot(
        path=os.path.join(shots, "site_probes_390.png"), full_page=True
    )
    probe_page.locator("[data-site-probe-settings-trigger]").click()
    probe_page.wait_for_selector(".site-probe-settings-modal", timeout=10_000)
    settings_overflow = probe_page.evaluate(
        """() => {
          const modal = document.querySelector('.site-probe-settings-modal');
          return modal ? modal.scrollWidth - modal.clientWidth : 0;
        }"""
    )
    if settings_overflow > 1:
        raise AssertionError(f"390 拨测设置弹窗横滚 {settings_overflow}px")
    probe_page.locator(
        '.site-probe-settings-modal header button[aria-label="关闭"]'
    ).click()
    probe_page.wait_for_selector(
        ".site-probe-settings-modal", state="detached", timeout=5_000
    )
    probe_page.set_viewport_size({"width": 1440, "height": 1000})
    probe_page.close()
    if probe_errors:
        errors.extend(probe_errors[:3])
