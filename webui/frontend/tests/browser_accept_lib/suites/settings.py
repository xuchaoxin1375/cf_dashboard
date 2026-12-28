# -*- coding: utf-8 -*-
"""独立设置页、手动模式与所选域名刷新任务。"""

from __future__ import annotations

import json
import os

from urllib.parse import urlparse


def run(ctx) -> None:
    ZONES = ctx.ZONES
    api = ctx.api
    base = ctx.base
    browser = ctx.browser
    directory_requests = ctx.directory_requests
    directory_state = ctx.directory_state
    errors = ctx.errors
    shots = ctx.shots
    timer = ctx.timer
    wait_for_layout = ctx.wait_for_layout
    wait_for_shot = ctx.wait_for_shot
    zone_directory_settings = ctx.zone_directory_settings

    timer.mark('独立设置页：分类导航、搜索/筛选、即时保存与恢复默认。')
    # 独立设置页、严格手动模式与所选域名刷新任务。
    refresh_section_errors: list[str] = []
    saved_zone_items = [dict(item) for item in ZONES["items"]]
    saved_zone_total = ZONES["total"]
    saved_directory_state = {
        "revision": directory_state["revision"],
        "sync": directory_state["sync"],
        "zone_map": {
            key: [dict(zone) for zone in rows]
            for key, rows in directory_state["zone_map"].items()
        },
        "account_state": json.loads(
            json.dumps(directory_state["account_state"])
        ),
        "mode": directory_state["mode"],
    }
    saved_directory_settings = {
        key: zone_directory_settings[key]
        for key in (
            "auto_sync_enabled",
            "auto_sync_interval_minutes",
            "sync_account_workers",
            "sync_request_interval",
            "updated_at",
        )
    }
    try:
        # 设置页：VS Code 式分类导航、搜索/筛选、即时保存、失败回滚重试与恢复默认。
        zone_directory_settings.update(
            {
                "auto_sync_enabled": False,
                "auto_sync_interval_minutes": 60,
                "sync_account_workers": 8,
                "sync_request_interval": 0.5,
                "updated_at": "",
                "get_failures": 2,
                "put_failures": 0,
            }
        )
        zone_directory_settings["requests"].clear()
        settings_page = browser.new_page(
            viewport={"width": 1440, "height": 1000}
        )
        settings_page.on(
            "pageerror",
            lambda exc, target=refresh_section_errors: target.append(
                f"settings pageerror: {exc}"
            ),
        )
        settings_page.route("**/api/v1/**", api)
        try:
            settings_page.goto(base + "/settings", wait_until="domcontentloaded")
            settings_page.wait_for_selector(
                "[data-settings-page]", timeout=10_000
            )
            settings_page.wait_for_selector(
                "[data-settings-load-error]", timeout=10_000
            )
            if "模拟设置读取失败" not in settings_page.locator(
                "[data-settings-load-error]"
            ).inner_text():
                raise AssertionError("设置读取失败文案缺失")
            settings_page.locator("[data-settings-retry]").click()
            settings_page.wait_for_selector(
                "[data-auto-sync-toggle]", timeout=10_000
            )
            if settings_page.locator("[data-settings-nav]").count() != 1:
                raise AssertionError("侧栏缺少设置入口")
            if settings_page.locator(
                '[data-settings-nav][aria-current="page"]'
            ).count() != 1:
                raise AssertionError("设置页侧栏入口未高亮")
            if settings_page.locator("h1").inner_text() != "设置":
                raise AssertionError("设置工作台标题应为“设置”")
            if (
                settings_page.locator("[data-save-directory-settings]").count()
                != 0
            ):
                raise AssertionError("即时保存模式不应有整页保存按钮")
            if (
                settings_page.locator("[data-settings-category-nav]").count()
                != 1
            ):
                raise AssertionError("缺少设置分类树")
            if (
                settings_page.locator(
                    '[data-settings-section-id="auto-sync"]'
                ).get_attribute("aria-current")
                != "true"
            ):
                raise AssertionError("默认选中分组应为“自动同步”")
            if (
                settings_page.locator("[data-settings-section]").get_attribute(
                    "data-settings-section"
                )
                != "auto-sync"
            ):
                raise AssertionError("右侧未展示默认分组")
            if (
                "域名目录"
                not in settings_page.locator(
                    "[data-settings-category-nav]"
                ).inner_text()
                or "(4)" not in settings_page.locator(
                    "[data-settings-category-nav]"
                ).inner_text()
            ):
                raise AssertionError("分类树缺少分类名称或计数")
            if settings_page.locator(
                "[data-auto-sync-toggle]"
            ).is_checked():
                raise AssertionError("自动拉取默认应关闭")
            if (
                settings_page.locator(
                    "[data-auto-sync-interval]"
                ).input_value()
                != "60"
            ):
                raise AssertionError("自动拉取间隔默认应为 60 分钟")
            if (
                settings_page.locator(
                    "[data-sync-account-workers]"
                ).input_value()
                != "8"
            ):
                raise AssertionError("同步账号并发默认应为 8")
            if (
                settings_page.locator(
                    "[data-sync-request-interval]"
                ).input_value()
                != "0.5"
            ):
                raise AssertionError("账号内请求间隔默认应为 0.5 秒")
            if (
                settings_page.locator("[data-settings-mode]").get_attribute(
                    "data-settings-mode"
                )
                != "manual"
            ):
                raise AssertionError("默认模式应为手动模式")
            settings_text = settings_page.locator(
                "[data-zone-directory-settings]"
            ).inner_text()
            if (
                "手动模式" not in settings_text
                or "自动拉取已关闭" not in settings_text
                or "严格手动" not in settings_text
            ):
                raise AssertionError(f"设置页默认说明异常: {settings_text[:300]}")
            if (
                not settings_page.locator("[data-settings-search]").is_visible()
                or not settings_page.locator("[data-settings-filter]").is_visible()
            ):
                raise AssertionError("设置页缺少搜索或筛选入口")
            if (
                sum(
                    1
                    for method, _payload in zone_directory_settings[
                        "requests"
                    ]
                    if method == "PUT"
                )
                != 0
            ):
                raise AssertionError("默认状态不应产生保存请求")

            # 搜索：匹配项扁平展示，分类树仅保留匹配分类并带计数；无结果隐藏导航并可恢复。
            search_input = settings_page.locator("[data-settings-search]")
            search_input.fill("分钟")
            settings_page.wait_for_selector(
                "[data-settings-search-results]", timeout=5_000
            )
            if (
                settings_page.locator(
                    '[data-settings-search-results] [data-setting-row-id="interval"]'
                ).count()
                != 1
                or settings_page.locator(
                    "[data-settings-search-results] [data-setting-row-id]"
                ).count()
                != 1
            ):
                raise AssertionError("搜索“分钟”应只展示间隔设置项")
            if "找到 1 项 / 共 4 项" not in settings_page.locator(
                "[data-settings-count]"
            ).inner_text():
                raise AssertionError("搜索结果计数文案异常")
            nav_text = settings_page.locator(
                "[data-settings-category-nav]"
            ).inner_text()
            if "域名目录" not in nav_text or "(1)" not in nav_text:
                raise AssertionError(f"搜索结果分类计数异常: {nav_text}")
            if (
                settings_page.locator(
                    '[data-settings-search-results] [data-setting-row-id="interval"]'
                ).get_attribute("data-setting-row-id")
                != "interval"
            ):
                raise AssertionError("搜索匹配设置项标识异常")
            search_input.fill("zzzznotfound")
            settings_page.wait_for_selector(
                '[data-settings-empty="no-results"]', timeout=5_000
            )
            if "未找到匹配的设置" not in settings_page.locator(
                '[data-settings-empty="no-results"]'
            ).inner_text():
                raise AssertionError("搜索无结果提示异常")
            if settings_page.locator(
                "[data-settings-category-nav]"
            ).is_visible():
                raise AssertionError("搜索无结果时应隐藏分类导航")
            settings_page.locator("[data-settings-empty-action]").click()
            settings_page.wait_for_selector(
                '[data-settings-section="auto-sync"]', timeout=5_000
            )
            if search_input.input_value() != "":
                raise AssertionError("清除无结果状态后搜索输入未清空")

            # 筛选浮层：仅已修改（默认 0 项）显示空态，可关闭与恢复。
            settings_page.locator("[data-settings-filter]").click()
            settings_page.wait_for_selector(
                "[data-settings-filter-modified]", timeout=5_000
            )
            filter_checkbox = settings_page.locator(
                "[data-settings-filter-modified]"
            )
            if filter_checkbox.is_checked():
                raise AssertionError("仅已修改筛选默认应未选中")
            filter_checkbox.check()
            settings_page.wait_for_selector(
                '[data-settings-empty="no-modified"]', timeout=5_000
            )
            if "没有已修改的设置" not in settings_page.locator(
                '[data-settings-empty="no-modified"]'
            ).inner_text():
                raise AssertionError("仅已修改空态文案异常")
            if (
                settings_page.locator("[data-settings-filter]").get_attribute(
                    "data-active"
                )
                != "true"
            ):
                raise AssertionError("筛选按钮未显示激活态")
            settings_page.keyboard.press("Escape")
            settings_page.wait_for_selector(
                ".settings-filter-popover", state="detached", timeout=5_000
            )
            settings_page.locator("[data-settings-empty-action]").click()
            settings_page.wait_for_selector(
                '[data-settings-section="auto-sync"]', timeout=5_000
            )
            if (
                settings_page.locator("[data-settings-filter]").get_attribute(
                    "data-active"
                )
                != "false"
            ):
                raise AssertionError("清除筛选后按钮仍为激活态")

            # 即时保存：开关保存失败回滚并保留重试；重试成功后才记为已修改。
            toggle_input = settings_page.locator("[data-auto-sync-toggle]")
            puts_before = sum(
                1
                for method, _payload in zone_directory_settings[
                    "requests"
                ]
                if method == "PUT"
            )
            zone_directory_settings["put_failures"] = 1
            toggle_input.click()
            settings_page.wait_for_selector(
                "[data-settings-save-error]", timeout=10_000
            )
            if "模拟设置保存失败" not in settings_page.locator(
                "[data-settings-save-error]"
            ).inner_text():
                raise AssertionError("开关保存失败提示未展示服务端 detail")
            if settings_page.locator(
                "[data-auto-sync-toggle]"
            ).is_checked():
                raise AssertionError("开关保存失败后应回滚为关闭")
            if zone_directory_settings["auto_sync_enabled"]:
                raise AssertionError("保存失败不应写入服务端")
            failed_puts = [
                payload
                for method, payload in zone_directory_settings["requests"]
                if method == "PUT"
            ]
            if (
                len(failed_puts) != puts_before + 1
                or failed_puts[-1]
                != {
                    "auto_sync_enabled": True,
                    "auto_sync_interval_minutes": 60,
                    "sync_account_workers": 8,
                    "sync_request_interval": 0.5,
                }
            ):
                raise AssertionError(f"开关保存请求异常: {failed_puts}")
            if settings_page.locator('[data-setting-reset="enabled"]').count() != 0:
                raise AssertionError("保存失败回滚后不应出现恢复默认按钮")

            # 失败项尚未重试时保存另一项成功；重试失败项必须按当前确认值合并，不能覆盖已保存的另一项。
            interval_input = settings_page.locator(
                "[data-auto-sync-interval]"
            )
            interval_input.fill("50")
            interval_input.press("Enter")
            settings_page.wait_for_selector(
                '[data-settings-saved]:has-text("50 分钟")',
                timeout=10_000,
            )
            if (
                zone_directory_settings["auto_sync_enabled"]
                or zone_directory_settings["auto_sync_interval_minutes"] != 50
            ):
                raise AssertionError("失败项之外的另一项应可独立即时保存")
            if (
                settings_page.locator('[data-settings-save-error]').count()
                != 1
                or settings_page.locator(
                    '[data-settings-save-retry="enabled"]'
                ).count()
                != 1
            ):
                raise AssertionError("保存其他项不应清掉失败项的重试入口")
            settings_page.locator('[data-settings-save-retry="enabled"]').click()
            settings_page.wait_for_selector(
                '[data-settings-saved]:has-text("自动拉取已开启")',
                timeout=10_000,
            )
            settings_page.wait_for_selector(
                '[data-settings-mode="auto"]', timeout=10_000
            )
            if not settings_page.locator(
                "[data-auto-sync-toggle]"
            ).is_checked():
                raise AssertionError("重试保存成功后开关应为开启")
            if (
                not zone_directory_settings["auto_sync_enabled"]
                or zone_directory_settings["auto_sync_interval_minutes"] != 50
            ):
                raise AssertionError("重试失败项覆盖了另一项已保存的间隔 50")
            if interval_input.input_value() != "50":
                raise AssertionError("重试失败项后另一项输入值应保持 50")
            if (
                settings_page.locator('[data-setting-reset="enabled"]').count()
                != 1
                or settings_page.locator('[data-setting-reset="interval"]').count()
                != 1
            ):
                raise AssertionError("两项均已修改时应各有一个恢复默认按钮")
            settings_page.locator('[data-setting-reset="interval"]').click()
            settings_page.wait_for_selector(
                '[data-settings-saved]:has-text("恢复默认：自动拉取间隔为 60 分钟")',
                timeout=10_000,
            )
            if (
                interval_input.input_value() != "60"
                or zone_directory_settings["auto_sync_interval_minutes"] != 60
                or not zone_directory_settings["auto_sync_enabled"]
            ):
                raise AssertionError("间隔恢复默认 60 不应影响已开启的开关")
            if (
                settings_page.locator('[data-setting-reset="interval"]').count()
                != 0
                or settings_page.locator("[data-setting-modified]").count() != 1
            ):
                raise AssertionError("间隔恢复默认后应移除该行已修改标记与按钮")

            # 数字设置：输入非法时内联报错且不提交；有效值失焦/回车即时保存。
            puts_before = sum(
                1
                for method, _payload in zone_directory_settings[
                    "requests"
                ]
                if method == "PUT"
            )
            interval_input.fill("4")
            interval_input.press("Enter")
            settings_page.wait_for_selector(
                "[data-settings-field-error]", timeout=5_000
            )
            if "5~1440" not in settings_page.locator(
                "[data-settings-field-error]"
            ).inner_text():
                raise AssertionError("间隔范围校验文案异常")
            if interval_input.input_value() != "4":
                raise AssertionError("校验失败后不应清空输入")
            if (
                sum(
                    1
                    for method, _payload in zone_directory_settings[
                        "requests"
                    ]
                    if method == "PUT"
                )
                != puts_before
            ):
                raise AssertionError("前端校验失败不应提交保存请求")
            interval_input.fill("30")
            interval_input.press("Enter")
            settings_page.wait_for_selector(
                '[data-settings-saved]:has-text("30 分钟")',
                timeout=10_000,
            )
            if interval_input.input_value() != "30":
                raise AssertionError("间隔保存成功后输入值异常")
            if (
                zone_directory_settings["auto_sync_interval_minutes"] != 30
                or not zone_directory_settings["auto_sync_enabled"]
            ):
                raise AssertionError("间隔即时保存未写入服务端")
            if settings_page.locator("[data-settings-field-error]").count() != 0:
                raise AssertionError("保存成功后字段错误应清除")
            if (
                settings_page.locator("[data-setting-modified]").count() != 2
            ):
                raise AssertionError("开关与间隔修改后应显示两个已修改标记")
            if (
                settings_page.locator('[data-setting-reset="interval"]').count()
                != 1
            ):
                raise AssertionError("已修改的间隔缺少恢复默认按钮")

            # 仅已修改筛选展示两项；菜单内清除筛选恢复分组视图。
            settings_page.locator("[data-settings-filter]").click()
            settings_page.wait_for_selector(
                "[data-settings-filter-modified]", timeout=5_000
            )
            settings_page.locator("[data-settings-filter-modified]").check()
            settings_page.keyboard.press("Escape")
            settings_page.wait_for_selector(
                "[data-settings-search-results]", timeout=5_000
            )
            if (
                settings_page.locator(
                    "[data-settings-search-results] [data-setting-row-id]"
                ).count()
                != 2
            ):
                raise AssertionError("仅已修改筛选应展示两个已修改设置项")
            if "已修改 2 项 / 共 4 项" not in settings_page.locator(
                "[data-settings-count]"
            ).inner_text():
                raise AssertionError("仅已修改筛选计数文案异常")
            settings_page.locator("[data-settings-filter]").click()
            settings_page.wait_for_selector(
                "[data-settings-clear-filters]", timeout=5_000
            )
            settings_page.locator("[data-settings-clear-filters]").click()
            settings_page.wait_for_selector(
                '[data-settings-section="auto-sync"]', timeout=5_000
            )

            # 恢复默认：间隔恢复 60，开关保持开启；随后保存 45 并离开重进验证无草稿且即时生效持久化。
            settings_page.locator('[data-setting-reset="interval"]').click()
            settings_page.wait_for_selector(
                '[data-settings-saved]:has-text("恢复默认：自动拉取间隔为 60 分钟")',
                timeout=10_000,
            )
            if (
                interval_input.input_value() != "60"
                or zone_directory_settings["auto_sync_interval_minutes"] != 60
            ):
                raise AssertionError("间隔恢复默认失败")
            if (
                settings_page.locator('[data-setting-reset="interval"]').count()
                != 0
                or settings_page.locator("[data-setting-modified]").count() != 1
            ):
                raise AssertionError("间隔恢复默认后应移除已修改标记与按钮")
            interval_input.fill("45")
            interval_input.press("Enter")
            settings_page.wait_for_selector(
                '[data-settings-saved]:has-text("45 分钟")',
                timeout=10_000,
            )
            if (
                zone_directory_settings["auto_sync_interval_minutes"] != 45
                or not zone_directory_settings["auto_sync_enabled"]
            ):
                raise AssertionError("间隔 45 保存未写入服务端")
            settings_page.screenshot(
                path=os.path.join(shots, "settings_zone_directory_1440.png")
            )
            settings_page.locator('[data-setting-reset="enabled"]').click()
            settings_page.wait_for_selector(
                '[data-settings-saved]:has-text("恢复默认：自动拉取已关闭")',
                timeout=10_000,
            )
            settings_page.wait_for_selector(
                '[data-settings-mode="manual"]', timeout=10_000
            )
            if (
                settings_page.locator("[data-auto-sync-toggle]").is_checked()
                or zone_directory_settings["auto_sync_enabled"]
            ):
                raise AssertionError("开关恢复默认后应关闭自动拉取")
            if (
                zone_directory_settings["auto_sync_interval_minutes"] != 45
            ):
                raise AssertionError("开关恢复默认不应改变已保存间隔")
            settings_page.locator(".sidebar [data-domain-nav]").click()
            settings_page.wait_for_function(
                "window.location.pathname === '/zones'", timeout=10_000
            )
            settings_page.wait_for_selector(
                "[data-settings-page]", state="detached", timeout=5_000
            )
            settings_page.wait_for_selector("[data-zones-page]", timeout=10_000)
            settings_page.locator("[data-settings-nav]").click()
            settings_page.wait_for_selector(
                "[data-settings-page]", timeout=10_000
            )
            settings_page.wait_for_selector(
                "[data-auto-sync-interval]", timeout=10_000
            )
            if (
                settings_page.locator(
                    "[data-auto-sync-interval]"
                ).input_value()
                != "45"
            ):
                raise AssertionError("离开后应读取即时保存的间隔值 45")
            if settings_page.locator("[data-settings-draft]").count() != 0:
                raise AssertionError("即时保存模式不应出现未保存草稿提示")
            if (
                settings_page.locator("[data-settings-mode]").get_attribute(
                    "data-settings-mode"
                )
                != "manual"
            ):
                raise AssertionError("离开重进后应保持已保存的手动模式")
            page_overflow = settings_page.evaluate(
                "() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, sh: document.documentElement.scrollHeight, ch: document.documentElement.clientHeight})"
            )
            if (
                page_overflow["sw"] > page_overflow["cw"] + 1
                or page_overflow["sh"] > page_overflow["ch"] + 1
            ):
                raise AssertionError(f"设置工作台出现页面级滚动: {page_overflow}")

            # 同步速度设置：校验、即时保存、仅已修改与恢复默认。
            timer.mark('同步速度设置、搜索命中与设置页窄屏。')
            workers_input = settings_page.locator(
                "[data-sync-account-workers]"
            )
            request_interval_input = settings_page.locator(
                "[data-sync-request-interval]"
            )
            puts_before = sum(
                1
                for method, _payload in zone_directory_settings[
                    "requests"
                ]
                if method == "PUT"
            )
            workers_input.fill("0")
            workers_input.press("Enter")
            settings_page.wait_for_selector(
                "#zone-directory-workers-error", timeout=5_000
            )
            if "1~20" not in settings_page.locator(
                "#zone-directory-workers-error"
            ).inner_text():
                raise AssertionError("同步账号并发范围校验文案异常")
            if workers_input.input_value() != "0":
                raise AssertionError("并发校验失败后不应清空输入")
            request_interval_input.fill("0.05")
            request_interval_input.press("Enter")
            settings_page.wait_for_selector(
                "#zone-directory-request-interval-error", timeout=5_000
            )
            if "0.1~5" not in settings_page.locator(
                "#zone-directory-request-interval-error"
            ).inner_text():
                raise AssertionError("请求间隔范围校验文案异常")
            if (
                sum(
                    1
                    for method, _payload in zone_directory_settings[
                        "requests"
                    ]
                    if method == "PUT"
                )
                != puts_before
            ):
                raise AssertionError("同步速度前端校验失败不应提交保存请求")

            workers_input.fill("12")
            workers_input.press("Enter")
            settings_page.wait_for_selector(
                '[data-settings-saved]:has-text("同步账号并发为 12")',
                timeout=10_000,
            )
            if (
                zone_directory_settings["sync_account_workers"] != 12
                or settings_page.locator(
                    "#zone-directory-workers-error"
                ).count()
                != 0
            ):
                raise AssertionError("同步账号并发即时保存失败")
            request_interval_input.fill("0.2")
            request_interval_input.press("Enter")
            settings_page.wait_for_selector(
                '[data-settings-saved]:has-text("账号内请求间隔为 0.2 秒")',
                timeout=10_000,
            )
            if (
                zone_directory_settings["sync_request_interval"] != 0.2
                or workers_input.input_value() != "12"
                or request_interval_input.input_value() != "0.2"
                or settings_page.locator("[data-settings-field-error]").count()
                != 0
            ):
                raise AssertionError("账号内请求间隔即时保存失败")
            if (
                settings_page.locator('[data-setting-reset="workers"]').count()
                != 1
                or settings_page.locator(
                    '[data-setting-reset="request-interval"]'
                ).count()
                != 1
            ):
                raise AssertionError("同步速度设置修改后缺少恢复默认按钮")

            # 搜索关键字可命中同步速度设置项。
            search_input.fill("并发")
            settings_page.wait_for_selector(
                "[data-settings-search-results]", timeout=5_000
            )
            if (
                settings_page.locator(
                    '[data-settings-search-results] [data-setting-row-id="workers"]'
                ).count()
                != 1
                or settings_page.locator(
                    "[data-settings-search-results] [data-setting-row-id]"
                ).count()
                != 1
            ):
                raise AssertionError("搜索“并发”应命中同步账号并发设置项")
            search_input.fill("请求间隔")
            settings_page.wait_for_selector(
                "[data-settings-search-results]", timeout=5_000
            )
            if (
                settings_page.locator(
                    '[data-settings-search-results] [data-setting-row-id="request-interval"]'
                ).count()
                != 1
            ):
                raise AssertionError("搜索“请求间隔”应命中账号内请求间隔设置项")
            search_input.fill("")
            settings_page.wait_for_selector(
                '[data-settings-section="auto-sync"]', timeout=5_000
            )

            settings_page.locator('[data-setting-reset="workers"]').click()
            settings_page.wait_for_selector(
                '[data-settings-saved]:has-text("恢复默认：同步账号并发为 8")',
                timeout=10_000,
            )
            if (
                zone_directory_settings["sync_account_workers"] != 8
                or workers_input.input_value() != "8"
                or zone_directory_settings["sync_request_interval"] != 0.2
            ):
                raise AssertionError("同步账号并发恢复默认失败或影响了其他设置")
            settings_page.locator(
                '[data-setting-reset="request-interval"]'
            ).click()
            settings_page.wait_for_selector(
                '[data-settings-saved]:has-text("恢复默认：账号内请求间隔为 0.5 秒")',
                timeout=10_000,
            )
            if (
                zone_directory_settings["sync_request_interval"] != 0.5
                or request_interval_input.input_value() != "0.5"
                or zone_directory_settings["auto_sync_interval_minutes"] != 45
            ):
                raise AssertionError("账号内请求间隔恢复默认失败或影响了其他设置")
        finally:
            settings_page.close()

        # 设置页窄屏：分类收为选择器，搜索/内容区无横向溢出，工作台高度不拉长页面。
        zone_directory_settings.update(
            {
                "auto_sync_enabled": True,
                "auto_sync_interval_minutes": 45,
                "sync_account_workers": 8,
                "sync_request_interval": 0.5,
                "updated_at": "2026-12-25T10:00:00.000+00:00",
                "get_failures": 0,
                "put_failures": 0,
            }
        )
        mobile_settings_page = browser.new_page(
            viewport={"width": 390, "height": 844}
        )
        mobile_settings_page.on(
            "pageerror",
            lambda exc, target=refresh_section_errors: target.append(
                f"settings mobile pageerror: {exc}"
            ),
        )
        mobile_settings_page.route("**/api/v1/**", api)
        try:
            mobile_settings_page.goto(
                base + "/settings", wait_until="domcontentloaded"
            )
            mobile_settings_page.wait_for_selector(
                "[data-auto-sync-toggle]", timeout=10_000
            )
            if mobile_settings_page.locator(
                "[data-settings-category-nav]"
            ).is_visible():
                raise AssertionError("390 窄屏不应保留分类侧栏")
            mobile_nav = mobile_settings_page.locator(
                "[data-settings-nav-select]"
            )
            if not mobile_nav.is_visible():
                raise AssertionError("390 窄屏缺少设置分类选择器")
            if mobile_nav.input_value() != "auto-sync":
                raise AssertionError("390 分类选择器未选中当前分组")
            if "域名目录 / 自动同步" not in mobile_nav.locator(
                "option:checked"
            ).inner_text():
                raise AssertionError("390 分类选择器选项文案异常")
            if (
                mobile_settings_page.locator("[data-settings-mode]").get_attribute(
                    "data-settings-mode"
                )
                != "auto"
            ):
                raise AssertionError("390 设置摘要未展示自动模式")
            mobile_overflow = mobile_settings_page.evaluate(
                """() => {
                  const doc = document.documentElement;
                  const panel = document.querySelector('.settings-workspace');
                  const content = document.querySelector('[data-settings-content]');
                  return {
                    docW: doc.scrollWidth,
                    docCw: doc.clientWidth,
                    docH: doc.scrollHeight,
                    docCh: doc.clientHeight,
                    panelW: panel ? panel.scrollWidth - panel.clientWidth : 0,
                    contentW: content ? content.scrollWidth - content.clientWidth : 0,
                  };
                }"""
            )
            if (
                mobile_overflow["docW"] > mobile_overflow["docCw"] + 1
                or mobile_overflow["panelW"] > 1
                or mobile_overflow["contentW"] > 1
                or mobile_overflow["docH"] > mobile_overflow["docCh"] + 1
            ):
                raise AssertionError(
                    f"390 设置页溢出或页面被拉长: {mobile_overflow}"
                )
            mobile_settings_page.screenshot(
                path=os.path.join(shots, "settings_zone_directory_390.png")
            )
            mobile_settings_page.locator("[data-settings-search]").fill(
                "分钟"
            )
            mobile_settings_page.wait_for_selector(
                "[data-settings-search-results]", timeout=5_000
            )
            if mobile_settings_page.locator(
                "[data-settings-search-results] [data-setting-row-id]"
            ).count() != 1:
                raise AssertionError("390 搜索结果数量异常")
            if mobile_settings_page.locator(
                "[data-settings-mobile-nav]"
            ).is_visible():
                raise AssertionError("390 搜索结果模式不应保留分类选择器")
            mobile_overflow_search = mobile_settings_page.evaluate(
                "() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})"
            )
            if (
                mobile_overflow_search["sw"]
                > mobile_overflow_search["cw"] + 1
            ):
                raise AssertionError(
                    f"390 搜索结果出现横向溢出: {mobile_overflow_search}"
                )
        finally:
            mobile_settings_page.close()

        # 严格手动：默认关闭时不自动 POST stale_only，空缓存提示手动同步，手动同步可用。
        timer.mark('严格手动模式：不自动同步、空缓存提示与手动同步。')
        zone_directory_settings.update(
            {
                "auto_sync_enabled": False,
                "auto_sync_interval_minutes": 60,
                "sync_account_workers": 8,
                "sync_request_interval": 0.5,
                "updated_at": "2026-12-25T10:00:00.000+00:00",
                "get_failures": 0,
                "put_failures": 0,
            }
        )
        ZONES["items"] = [
            {
                "name": "alpha.example.com",
                "status": "active",
                "id": "za1",
                "name_servers": ["ns1.alpha.example.com"],
            },
            {
                "name": "beta.example.com",
                "status": "pending",
                "id": "zb1",
                "name_servers": ["ns1.beta.example.com"],
            },
            {
                "name": "gamma.example.com",
                "status": "active",
                "id": "zg1",
                "name_servers": ["ns1.gamma.example.com"],
            },
        ]
        ZONES["total"] = len(ZONES["items"])
        directory_state["revision"] = 60
        directory_state["sync"] = None
        directory_state["zone_map"] = {}
        directory_state["account_state"] = {
            "t1": {
                "synced_at": "",
                "last_attempt_at": "",
                "last_error": "",
                "stale": True,
                "needs_sync": True,
            }
        }
        directory_requests.clear()
        manual_page = browser.new_page(
            viewport={"width": 1440, "height": 1000}
        )
        manual_page.on(
            "pageerror",
            lambda exc, target=refresh_section_errors: target.append(
                f"manual pageerror: {exc}"
            ),
        )
        manual_page.route("**/api/v1/**", api)
        try:
            manual_page.goto(base + "/zones", wait_until="domcontentloaded")
            manual_page.wait_for_selector(
                "[data-zones-page]", timeout=10_000
            )
            manual_page.wait_for_selector(
                '[data-zones-auto-sync="off"]', timeout=10_000
            )
            manual_page.wait_for_selector(
                "[data-directory-manual-mode]", timeout=10_000
            )
            manual_page.wait_for_selector(
                "[data-zones-manual-empty]", timeout=10_000
            )
            manual_status = manual_page.locator(".zones-overview")
            if (
                manual_status.get_attribute("data-zones-auto-sync") != "off"
                or manual_status.get_attribute(
                    "data-directory-manual-mode"
                )
                is None
            ):
                raise AssertionError("概览区缺少手动模式状态属性")
            if (
                "自动拉取已关闭" in manual_page.locator(".zones-head").inner_text()
                or "自动拉取已关闭" in manual_status.inner_text()
            ):
                raise AssertionError("自动拉取关闭说明不应常驻页头或概览卡片")
            if "缓存与同步" not in manual_status.inner_text():
                raise AssertionError(
                    f"手动模式无缓存概览 KPI 异常: {manual_status.inner_text()}"
                )
            if (
                manual_page.locator('[data-zones-kpi-card="cache"]').get_attribute(
                    "data-zones-cache-state"
                )
                != "missing"
            ):
                raise AssertionError("无缓存时缓存卡片状态应为 missing")
            manual_page.locator("[data-zones-notice-trigger]").click()
            manual_notice = manual_page.locator(".zones-notice-popover")
            manual_notice.wait_for(state="visible", timeout=5_000)
            manual_notice_text = manual_notice.inner_text()
            if (
                "自动拉取已关闭（严格手动）" not in manual_notice_text
                or "前往设置" not in manual_notice_text
                or manual_notice.locator('a[href="/settings"]').count() != 1
            ):
                raise AssertionError(
                    f"通知缺少严格手动说明或设置入口: {manual_notice_text[:300]}"
                )
            manual_page.keyboard.press("Escape")
            manual_notice.wait_for(state="detached", timeout=5_000)
            manual_page.wait_for_timeout(300)
            sync_posts = [
                payload
                for method, path, payload in directory_requests
                if method == "POST" and path.endswith("/zones/directory/sync")
            ]
            if sync_posts:
                raise AssertionError(f"手动模式不应自动同步: {sync_posts}")
            empty_text = manual_page.locator(
                "[data-zones-manual-empty]"
            ).inner_text()
            if (
                "尚未同步域名缓存" not in empty_text
                or "自动拉取已关闭" not in empty_text
                or "手动同步" not in empty_text
            ):
                raise AssertionError(f"手动空态文案异常: {empty_text}")
            ctx.select_account_scope(manual_page, "t1")
            wait_for_layout(manual_page)
            manual_page.locator("[data-zone-picker]").click()
            manual_page.wait_for_selector(
                "[data-zone-menu]", timeout=10_000
            )
            manual_page.wait_for_selector(
                "[data-resource-manual-empty]", timeout=10_000
            )
            picker_text = manual_page.locator("[data-zone-menu]").inner_text()
            if (
                "自动拉取已关闭" not in picker_text
                or "去域名管理页同步" not in picker_text
                or "所有账号暂无域名" in picker_text
            ):
                raise AssertionError(f"选择器手动模式空态异常: {picker_text[:300]}")
            if (
                manual_page.locator("[data-zone-menu]").get_attribute(
                    "data-resource-sync-mode"
                )
                is None
                and manual_page.locator(
                    '[data-resource-sync-mode="manual"]'
                ).count()
                != 1
            ):
                raise AssertionError("选择器缺少手动同步模式提示")
            manual_page.wait_for_timeout(200)
            sync_posts = [
                payload
                for method, path, payload in directory_requests
                if method == "POST" and path.endswith("/zones/directory/sync")
            ]
            if sync_posts:
                raise AssertionError(f"选择器打开不应自动同步: {sync_posts}")
            manual_page.keyboard.press("Escape")
            manual_page.wait_for_selector(
                "[data-zone-menu]", state="detached", timeout=5_000
            )
            manual_page.locator("[data-zones-manual-empty]").get_by_role(
                "button", name="同步当前账号", exact=True
            ).click()
            manual_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 3",
                timeout=10_000,
            )
            sync_posts = [
                payload
                for method, path, payload in directory_requests
                if method == "POST" and path.endswith("/zones/directory/sync")
            ]
            if sync_posts != [
                {"accounts": ["t1"], "stale_only": False}
            ]:
                raise AssertionError(
                    f"手动同步请求异常: {sync_posts}"
                )
        finally:
            manual_page.close()

        # 所选域名刷新任务：创建设置、进度、失败重试、取消、恢复与 404 失效。
        timer.mark('所选域名刷新：创建校验、进度槽位、部分失败重试与终态。')
        refresh_state = {
            "seq": 0,
            "tasks": {},
            "missing": set(),
            "posts": [],
            "actions": [],
            "scenario": "partial",
            "hold": True,
            "fail_create": "",
        }

        def refresh_item(
            index: int, zone_id: str, status: str = "pending", **patch
        ) -> dict:
            zone_name = next(
                (
                    str(item.get("name"))
                    for item in ZONES["items"]
                    if str(item.get("id")) == zone_id
                ),
                zone_id,
            )
            item = {
                "index": index,
                "account": "t1",
                "zone_id": zone_id,
                "zone": zone_name,
                "status": status,
                "message": "",
                "retryable": False,
                "error_kind": "",
                "attempts": 0,
                "retry_delay": 0.0,
                "retry_until": "",
                "retry_kind": "",
                "started_at": ""
                if status == "pending"
                else "2026-12-25T10:00:00.000+00:00",
                "finished_at": "",
                "elapsed_ms": 0,
            }
            item.update(patch)
            return item

        def refresh_event(
            task: dict, level: str, message: str, zone_id: str = ""
        ) -> None:
            task["events"].append(
                {
                    "ts": "2026-12-25T10:00:01.000+00:00",
                    "level": level,
                    "account": "t1" if zone_id else "",
                    "zone_id": zone_id,
                    "message": message,
                }
            )

        def refresh_snapshot(task: dict) -> dict:
            items = [dict(item) for item in task["items"]]
            in_flight = [
                f"{item['account']}/{item['zone_id']}"
                for item in items
                if item["status"] == "refreshing"
            ]
            done = sum(1 for item in items if item["status"] == "done")
            removed = sum(1 for item in items if item["status"] == "removed")
            failed = sum(1 for item in items if item["status"] == "error")
            cancelled = sum(
                1 for item in items if item["status"] == "cancelled"
            )
            retryable_failed = sum(
                1
                for item in items
                if item["status"] == "error" and item["retryable"]
            )
            terminal = task["status"] in {
                "done",
                "partial",
                "failed",
                "cancelled",
            }
            return {
                "task_id": task["id"],
                "status": task["status"],
                "run_seq": task["run_seq"],
                "params": {
                    "workers": 4,
                    "interval": 0.5,
                    "max_retries": 5,
                },
                "total": len(items),
                "finished": done + removed + failed + cancelled,
                "done": done,
                "removed": removed,
                "failed": failed,
                "retryable_failed": retryable_failed,
                "cancelled": cancelled,
                "in_flight": in_flight,
                "items": items,
                "events": [dict(event) for event in task["events"]],
                "revision": directory_state["revision"],
                "started_at": task["started_at"],
                "finished_at": task["finished_at"],
                "elapsed_ms": task["elapsed_ms"],
                "can_cancel": task["status"] in {"pending", "running"},
                "can_retry": terminal and retryable_failed > 0,
                "error": task["error"],
            }

        def refresh_zone_update(zone_id: str, **patch) -> None:
            for item in ZONES["items"]:
                if str(item.get("id")) == zone_id:
                    item.update(patch)
                    break
            directory_state["revision"] += 1

        def refresh_remove_zone(zone_id: str) -> None:
            ZONES["items"] = [
                item
                for item in ZONES["items"]
                if str(item.get("id")) != zone_id
            ]
            ZONES["total"] = len(ZONES["items"])
            directory_state["revision"] += 1

        def refresh_create_task(payload: dict) -> dict:
            refresh_state["seq"] += 1
            task_id = f"zf-{refresh_state['seq']:04d}"
            scenario = refresh_state["scenario"]
            items: list[dict] = []
            for index, entry in enumerate(payload.get("items") or []):
                zone_id = str(entry.get("zone_id") or "")
                if scenario == "cancel":
                    if index == 0:
                        items.append(
                            refresh_item(
                                index,
                                zone_id,
                                "done",
                                message="已更新域名信息",
                                finished_at="2026-12-25T10:00:00.500+00:00",
                                elapsed_ms=500,
                            )
                        )
                    elif index == 1:
                        items.append(
                            refresh_item(index, zone_id, "refreshing")
                        )
                    else:
                        items.append(
                            refresh_item(index, zone_id, "pending")
                        )
                else:
                    items.append(
                        refresh_item(
                            index,
                            zone_id,
                            "refreshing" if index < 2 else "pending",
                        )
                    )
            task = {
                "id": task_id,
                "status": "running",
                "run_seq": 1,
                "scenario": scenario,
                "stage": "running",
                "items": items,
                "events": [],
                "started_at": "2026-12-25T10:00:00.000+00:00",
                "finished_at": "",
                "elapsed_ms": 1200,
                "error": "",
            }
            refresh_event(
                task, "info", f"刷新任务已创建：{len(items)} 个域名"
            )
            refresh_event(
                task, "info", f"开始刷新 {len(items)} 个域名（并发 4）"
            )
            return task

        def refresh_api(route) -> None:
            request = route.request
            parsed = urlparse(request.url)
            path = parsed.path
            method = request.method
            prefix = "/api/v1/zones/directory/refresh-tasks"
            if not path.startswith(prefix):
                route.fallback()
                return
            rest = path[len(prefix) :].strip("/")
            if method == "POST" and rest == "":
                payload = json.loads(request.post_data or "{}")
                refresh_state["posts"].append(payload)
                if refresh_state["fail_create"]:
                    route.fulfill(
                        status=409,
                        content_type="application/json",
                        body=json.dumps(
                            {"detail": refresh_state["fail_create"]}
                        ),
                    )
                    return
                if not payload.get("items"):
                    route.fulfill(
                        status=400,
                        content_type="application/json",
                        body=json.dumps(
                            {"detail": "至少选择一个要刷新的域名"}
                        ),
                    )
                    return
                task = refresh_create_task(payload)
                refresh_state["tasks"][task["id"]] = task
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(refresh_snapshot(task)),
                )
                return
            parts = rest.split("/") if rest else []
            if not parts:
                route.fallback()
                return
            task_id = parts[0]
            task = refresh_state["tasks"].get(task_id)
            if task_id in refresh_state["missing"] or task is None:
                route.fulfill(
                    status=404,
                    content_type="application/json",
                    body=json.dumps(
                        {
                            "detail": f"刷新任务不存在或已失效: {task_id}"
                        }
                    ),
                )
                return
            if len(parts) == 1 and method == "GET":
                scenario = task["scenario"]
                stage = task["stage"]
                if scenario == "partial":
                    if stage == "running" and not refresh_state["hold"]:
                        refresh_zone_update(
                            "za1",
                            status="moved",
                            name_servers=["ns1.updated-alpha.example.com"],
                        )
                        for item in task["items"]:
                            if item["zone_id"] == "za1":
                                item.update(
                                    status="done",
                                    message="已更新域名信息",
                                    finished_at="2026-12-25T10:00:02.000+00:00",
                                    elapsed_ms=800,
                                )
                            elif item["zone_id"] == "zb1":
                                item.update(
                                    status="error",
                                    message="HTTP 429: rate limit exceeded",
                                    retryable=True,
                                    error_kind="rate_limit",
                                    attempts=1,
                                    retry_delay=0.5,
                                    retry_until="2026-12-25T10:00:03.000+00:00",
                                    retry_kind="rate_limit",
                                    finished_at="2026-12-25T10:00:02.000+00:00",
                                    elapsed_ms=900,
                                )
                            elif item["zone_id"] == "zg1":
                                item.update(
                                    status="error",
                                    message="HTTP 400, API 请求失败: permission denied",
                                    retryable=False,
                                    error_kind="manual",
                                    finished_at="2026-12-25T10:00:02.000+00:00",
                                    elapsed_ms=600,
                                )
                        task.update(
                            status="partial",
                            stage="partial",
                            finished_at="2026-12-25T10:00:02.000+00:00",
                            elapsed_ms=1600,
                        )
                        refresh_event(
                            task,
                            "success",
                            "刷新完成：alpha.example.com（状态 moved）",
                            "za1",
                        )
                        refresh_event(
                            task,
                            "error",
                            "刷新失败（触发 Cloudflare 限流）：HTTP 429: rate limit exceeded",
                            "zb1",
                        )
                        refresh_event(
                            task,
                            "error",
                            "刷新失败（需人工处理）：HTTP 400, API 请求失败: permission denied",
                            "zg1",
                        )
                        refresh_event(
                            task,
                            "warning",
                            "刷新部分完成：成功 1，失败 2，已取消 0",
                        )
                    elif stage == "retry_running":
                        refresh_zone_update(
                            "zb1",
                            status="active",
                            name_servers=["ns1.retried-beta.example.com"],
                        )
                        for item in task["items"]:
                            if item["zone_id"] == "zb1":
                                item.update(
                                    status="done",
                                    message="已更新域名信息",
                                    retryable=False,
                                    error_kind="",
                                    retry_delay=0.0,
                                    retry_until="",
                                    retry_kind="",
                                    finished_at="2026-12-25T10:00:04.000+00:00",
                                    elapsed_ms=700,
                                )
                        task.update(
                            status="partial",
                            stage="retry_done",
                            finished_at="2026-12-25T10:00:04.000+00:00",
                            elapsed_ms=800,
                        )
                        refresh_event(
                            task,
                            "success",
                            "刷新完成：beta.example.com（状态 active）",
                            "zb1",
                        )
                        refresh_event(
                            task,
                            "warning",
                            "刷新部分完成：成功 2，失败 1，已取消 0",
                        )
                elif (
                    scenario == "removed"
                    and stage == "running"
                    and not refresh_state["hold"]
                ):
                    refresh_remove_zone("zb1")
                    refresh_zone_update(
                        "za1",
                        status="active",
                        name_servers=[
                            "ns1.removed-scenario-alpha.example.com"
                        ],
                    )
                    for item in task["items"]:
                        if item["zone_id"] == "zb1":
                            item.update(
                                status="removed",
                                message="该账号已无此域名（可能已迁移或删除），已从目录移除",
                                retryable=False,
                                error_kind="",
                                attempts=0,
                                retry_delay=0.0,
                                retry_until="",
                                retry_kind="",
                                finished_at="2026-12-25T10:00:06.000+00:00",
                                elapsed_ms=400,
                            )
                        else:
                            item.update(
                                status="done",
                                message="已更新域名信息",
                                retryable=False,
                                error_kind="",
                                retry_delay=0.0,
                                retry_until="",
                                retry_kind="",
                                finished_at="2026-12-25T10:00:06.000+00:00",
                                elapsed_ms=500,
                            )
                    task.update(
                        status="done",
                        stage="removed_done",
                        finished_at="2026-12-25T10:00:06.000+00:00",
                        elapsed_ms=900,
                    )
                    refresh_event(
                        task,
                        "success",
                        "刷新完成：alpha.example.com（状态 active）",
                        "za1",
                    )
                    refresh_event(
                        task,
                        "warning",
                        "已移除失效条目：beta.example.com（该账号已无此域名）",
                        "zb1",
                    )
                    refresh_event(
                        task,
                        "success",
                        "刷新完成：gamma.example.com（状态 active）",
                        "zg1",
                    )
                    refresh_event(
                        task,
                        "success",
                        "刷新完成：已更新 2 个域名，移除 1 个失效条目",
                    )
                elif scenario == "cancel" and task["status"] == "cancelling":
                    refresh_zone_update(
                        "za1",
                        status="active",
                        name_servers=["ns1.cancelled-alpha.example.com"],
                    )
                    for item in task["items"]:
                        if item["status"] in {"pending", "refreshing"}:
                            active = item["status"] == "refreshing"
                            item.update(
                                status="cancelled",
                                message="已取消：请求未完成"
                                if active
                                else "任务已取消，未执行",
                                error_kind="",
                                retryable=False,
                                retry_delay=0.0,
                                retry_until="",
                                retry_kind="",
                                finished_at="2026-12-25T10:00:05.000+00:00",
                                elapsed_ms=300 if active else 0,
                            )
                    task.update(
                        status="cancelled",
                        stage="cancelled",
                        finished_at="2026-12-25T10:00:05.000+00:00",
                        elapsed_ms=500,
                    )
                    refresh_event(
                        task,
                        "warning",
                        "刷新已取消：已完成 1/3 个域名，失败 0 个，已取消 2 个",
                    )
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(refresh_snapshot(task)),
                )
                return
            if len(parts) == 2 and method == "POST" and parts[1] == "cancel":
                refresh_state["actions"].append(("cancel", task_id))
                if task["status"] not in {
                    "pending",
                    "running",
                    "cancelling",
                }:
                    route.fulfill(
                        status=409,
                        content_type="application/json",
                        body=json.dumps(
                            {"detail": "刷新任务已结束，不能取消"}
                        ),
                    )
                    return
                if task["status"] != "cancelling":
                    task["status"] = "cancelling"
                    refresh_event(
                        task,
                        "warning",
                        "已请求取消刷新任务，等待进行中的请求返回",
                    )
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(refresh_snapshot(task)),
                )
                return
            if len(parts) == 2 and method == "POST" and parts[1] == "retry":
                refresh_state["actions"].append(("retry", task_id))
                if task["status"] not in {
                    "done",
                    "partial",
                    "failed",
                    "cancelled",
                }:
                    route.fulfill(
                        status=409,
                        content_type="application/json",
                        body=json.dumps(
                            {"detail": "刷新任务已在进行中，不能重试"}
                        ),
                    )
                    return
                if refresh_snapshot(task)["retryable_failed"] <= 0:
                    route.fulfill(
                        status=409,
                        content_type="application/json",
                        body=json.dumps(
                            {"detail": "没有可重试的失败项"}
                        ),
                    )
                    return
                task["run_seq"] += 1
                task["status"] = "running"
                task["stage"] = "retry_running"
                task["finished_at"] = ""
                task["elapsed_ms"] = 0
                for item in task["items"]:
                    if item["status"] == "error" and item["retryable"]:
                        item.update(
                            status="refreshing",
                            message="",
                            retryable=False,
                            error_kind="",
                            attempts=0,
                            retry_delay=0.0,
                            retry_until="",
                            retry_kind="",
                            started_at="2026-12-25T10:00:03.000+00:00",
                            finished_at="",
                            elapsed_ms=0,
                        )
                refresh_event(
                    task, "info", "重试 1 个可重试失败项（第 2 轮）"
                )
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(refresh_snapshot(task)),
                )
                return
            route.fulfill(
                status=404,
                content_type="application/json",
                body=json.dumps({"detail": "not mocked"}),
            )

        ZONES["total"] = 3
        directory_state["revision"] = 70
        directory_state["sync"] = None
        directory_state["zone_map"] = {}
        directory_state["account_state"] = {}
        directory_requests.clear()
        refresh_page = browser.new_page(
            viewport={"width": 1440, "height": 1000}
        )
        refresh_page.on(
            "pageerror",
            lambda exc, target=refresh_section_errors: target.append(
                f"refresh pageerror: {exc}"
            ),
        )
        refresh_page.route("**/api/v1/**", api)
        refresh_page.route("**/api/v1/**", refresh_api)
        try:
            refresh_page.goto(base + "/zones", wait_until="domcontentloaded")
            refresh_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 3",
                timeout=10_000,
            )
            for zone_name in (
                "alpha.example.com",
                "beta.example.com",
                "gamma.example.com",
            ):
                refresh_page.locator(
                    f'[data-zone-row="{zone_name}"] .check-cell input'
                ).check()
            refresh_page.wait_for_selector(".zones-bulk-bar", timeout=5_000)
            # 创建失败只提示错误，不打开弹窗。
            refresh_state["fail_create"] = "已有域名刷新任务进行中，请等待完成或取消"
            refresh_page.locator("[data-zone-refresh-selected]").click()
            refresh_page.wait_for_function(
                "document.querySelector('.toast')?.textContent.includes('刷新所选失败')",
                timeout=10_000,
            )
            if "已有域名刷新任务进行中" not in refresh_page.locator(
                ".toast"
            ).inner_text():
                raise AssertionError("刷新所选创建失败未展示服务端原因")
            if refresh_page.locator("[data-zone-refresh-dialog]").count() != 0:
                raise AssertionError("创建失败不应打开刷新弹窗")
            refresh_state["fail_create"] = ""
            refresh_state["scenario"] = "partial"
            refresh_state["hold"] = True
            refresh_page.locator("[data-zone-refresh-selected]").click()
            refresh_page.wait_for_selector(
                "[data-zone-refresh-dialog]", timeout=10_000
            )
            refresh_modal = refresh_page.locator(
                "[data-zone-refresh-dialog]"
            )
            if (
                refresh_modal.get_attribute("data-zone-refresh-status")
                != "running"
            ):
                raise AssertionError("刷新任务创建后未进入运行态")
            stored_task = refresh_page.evaluate(
                "sessionStorage.getItem('cf-zone-refresh-task')"
            )
            if not stored_task or not stored_task.startswith("zf-"):
                raise AssertionError(f"刷新任务标识未写入会话存储: {stored_task}")
            post_items = refresh_state["posts"][-1]["items"]
            if post_items != [
                {"account": "t1", "zone_id": "za1"},
                {"account": "t1", "zone_id": "zb1"},
                {"account": "t1", "zone_id": "zg1"},
            ]:
                raise AssertionError(f"刷新所选请求条目异常: {post_items}")
            if (
                refresh_modal.locator('[data-zone-refresh-slot="active"]').count()
                != 2
                or "并发 4" not in refresh_modal.inner_text()
                or refresh_modal.locator(
                    '[role="progressbar"]'
                ).get_attribute("aria-valuetext")
                != "已完成 0/3 个域名"
            ):
                raise AssertionError(
                    f"刷新运行中状态异常: {refresh_modal.inner_text()[:400]}"
                )
            if not refresh_modal.locator(
                "button[aria-label*='关闭']"
            ).first.is_disabled():
                raise AssertionError("刷新进行中关闭按钮应禁用")
            if not refresh_modal.locator(
                "[data-zone-refresh-cancel]"
            ).is_enabled():
                raise AssertionError("刷新进行中应允许取消")
            if not refresh_page.evaluate(
                "document.activeElement && document.activeElement.closest('.zone-refresh-modal') !== null"
            ):
                raise AssertionError("刷新弹窗打开后焦点未进入弹窗")
            refresh_page.keyboard.press("Escape")
            refresh_page.wait_for_function(
                "() => document.querySelector('.zone-refresh-modal')?.textContent?.includes('暂不能关闭')",
                timeout=5_000,
            )
            if refresh_modal.count() != 1 or "暂不能关闭" not in (
                refresh_modal.inner_text()
            ):
                raise AssertionError("刷新进行中 Esc 应被阻止并提示")
            refresh_page.screenshot(
                path=os.path.join(shots, "zones_refresh_running_1440.png")
            )

            refresh_state["hold"] = False
            refresh_page.wait_for_selector(
                '[data-zone-refresh-outcome="partial"]',
                timeout=10_000,
            )
            if (
                refresh_modal.locator(
                    '[data-zone-refresh-item="t1/za1"][data-zone-refresh-state="done"]'
                ).count()
                != 1
                or refresh_modal.locator(
                    '[data-zone-refresh-item="t1/zb1"][data-zone-refresh-state="error"]'
                ).count()
                != 1
                or refresh_modal.locator(
                    '[data-zone-refresh-item="t1/zg1"][data-zone-refresh-state="error"]'
                ).count()
                != 1
            ):
                raise AssertionError("刷新逐项状态展示异常")
            partial_text = refresh_modal.inner_text()
            if (
                "已刷新 1 个，失败 2 个" not in partial_text
                or "可重试" not in partial_text
                or "HTTP 429" not in partial_text
                or "permission denied" not in partial_text
            ):
                raise AssertionError(f"刷新部分失败内容异常: {partial_text[:400]}")
            refresh_page.wait_for_function(
                "document.querySelector('[data-zone-row=\"alpha.example.com\"]')?.textContent.includes('ns1.updated-alpha.example.com')",
                timeout=10_000,
            )
            gamma_row_text = refresh_page.locator(
                '[data-zone-row="gamma.example.com"]'
            ).inner_text()
            if "ns1.gamma.example.com" not in gamma_row_text:
                raise AssertionError("失败项不应修改目录旧行")
            retry_button = refresh_modal.locator(
                "[data-zone-refresh-retry]"
            )
            if (
                retry_button.count() != 1
                or "重试失败项（1）" not in retry_button.inner_text()
            ):
                raise AssertionError("刷新部分失败缺少重试失败项按钮")
            retry_button.click()
            refresh_page.wait_for_function(
                "document.querySelector('[data-zone-refresh-dialog]')?.getAttribute('data-zone-refresh-status') === 'partial' && !document.querySelector('[data-zone-refresh-retry]')",
                timeout=10_000,
            )
            if (
                "已刷新 2 个，失败 1 个"
                not in refresh_modal.locator(
                    '[data-zone-refresh-outcome="partial"]'
                ).inner_text()
            ):
                raise AssertionError("刷新重试后计数未更新")
            refresh_page.wait_for_function(
                "document.querySelector('[data-zone-row=\"beta.example.com\"]')?.textContent.includes('ns1.retried-beta.example.com')",
                timeout=10_000,
            )
            if ("retry", stored_task) not in refresh_state["actions"]:
                raise AssertionError("重试请求未提交")
            refresh_page.keyboard.press("Escape")
            refresh_page.wait_for_selector(
                "[data-zone-refresh-dialog]",
                state="detached",
                timeout=5_000,
            )
            if (
                refresh_page.evaluate(
                    "sessionStorage.getItem('cf-zone-refresh-task')"
                )
                is not None
            ):
                raise AssertionError("终态关闭后未清理刷新任务标识")

            # 取消：保留已完成项，在途与未开始项转已取消。
            timer.mark('所选域名刷新：取消保留已完成项。')
            refresh_state["scenario"] = "cancel"
            refresh_state["hold"] = True
            refresh_page.locator("[data-zone-refresh-selected]").click()
            refresh_page.wait_for_selector(
                "[data-zone-refresh-dialog]", timeout=10_000
            )
            refresh_modal = refresh_page.locator(
                "[data-zone-refresh-dialog]"
            )
            if (
                refresh_modal.get_attribute("data-zone-refresh-status")
                != "running"
            ):
                raise AssertionError("取消场景未进入运行态")
            cancel_task_id = refresh_page.evaluate(
                "sessionStorage.getItem('cf-zone-refresh-task')"
            )
            refresh_modal.locator("[data-zone-refresh-cancel]").click()
            refresh_page.wait_for_function(
                "document.querySelector('[data-zone-refresh-dialog]')?.getAttribute('data-zone-refresh-status') === 'cancelled'",
                timeout=10_000,
            )
            cancelled_text = refresh_modal.inner_text()
            if (
                "刷新已取消" not in cancelled_text
                or "成功 1" not in cancelled_text
                or "取消 2" not in cancelled_text
                or "已完成 3/3 个域名" not in cancelled_text
            ):
                raise AssertionError(f"刷新取消结果异常: {cancelled_text[:400]}")
            if (
                refresh_modal.locator(
                    "[data-zone-refresh-retry]"
                ).count()
                != 0
            ):
                raise AssertionError("取消结果不应提供重试")
            refresh_page.wait_for_function(
                "document.querySelector('[data-zone-row=\"alpha.example.com\"]')?.textContent.includes('ns1.cancelled-alpha.example.com')",
                timeout=10_000,
            )
            if ("cancel", cancel_task_id) not in refresh_state["actions"]:
                raise AssertionError("取消请求未提交")
            refresh_modal.locator("[data-zone-refresh-close]").click()
            refresh_page.wait_for_selector(
                "[data-zone-refresh-dialog]",
                state="detached",
                timeout=5_000,
            )

            # 刷新恢复与 404 失效：保留最后可见快照并清理标识，不重复提交。
            timer.mark('所选域名刷新：刷新恢复与 404 失效。')
            refresh_state["scenario"] = "restore"
            refresh_state["hold"] = True
            posts_before_restore = len(refresh_state["posts"])
            refresh_page.locator("[data-zone-refresh-selected]").click()
            refresh_page.wait_for_selector(
                "[data-zone-refresh-dialog]", timeout=10_000
            )
            restore_task_id = refresh_page.evaluate(
                "sessionStorage.getItem('cf-zone-refresh-task')"
            )
            if len(refresh_state["posts"]) != posts_before_restore + 1:
                raise AssertionError("刷新任务创建次数异常")
            refresh_page.reload(wait_until="domcontentloaded")
            refresh_page.wait_for_function(
                "document.querySelector('[data-zone-refresh-dialog]')?.getAttribute('data-zone-refresh-status') === 'running'",
                timeout=10_000,
            )
            restored_modal = refresh_page.locator(
                "[data-zone-refresh-dialog]"
            )
            if (
                restored_modal.get_attribute("data-zone-refresh-id")
                != restore_task_id
            ):
                raise AssertionError("刷新页面后未恢复刷新弹窗与运行状态")
            refresh_state["missing"].add(restore_task_id)
            refresh_page.wait_for_selector(
                "[data-zone-refresh-expired]", timeout=10_000
            )
            expired_text = restored_modal.inner_text()
            if (
                "刷新任务已失效" not in expired_text
                or "已更新的域名条目仍保留" not in expired_text
                or restored_modal.locator(
                    "[data-zone-refresh-item]"
                ).count()
                != 3
            ):
                raise AssertionError(f"404 失效态未保留最后快照: {expired_text[:400]}")
            if (
                refresh_page.evaluate(
                    "sessionStorage.getItem('cf-zone-refresh-task')"
                )
                is not None
            ):
                raise AssertionError("404 失效后未清理刷新任务标识")
            if len(refresh_state["posts"]) != posts_before_restore + 1:
                raise AssertionError("404 失效后不应重复提交刷新任务")
            restored_modal.locator("[data-zone-refresh-close]").click()
            refresh_page.wait_for_selector(
                "[data-zone-refresh-dialog]",
                state="detached",
                timeout=5_000,
            )

            # 390 弹窗/表格容器内横滚且页面不横滚，减少动效关闭脉冲。
            timer.mark('所选域名刷新：390 窄屏与减少动效。')
            refresh_state["scenario"] = "cancel"
            refresh_state["hold"] = True
            for zone_name in (
                "alpha.example.com",
                "beta.example.com",
                "gamma.example.com",
            ):
                checkbox = refresh_page.locator(
                    f'[data-zone-row="{zone_name}"] .check-cell input'
                )
                if not checkbox.is_checked():
                    checkbox.check()
            refresh_page.wait_for_selector(".zones-bulk-bar", timeout=5_000)
            refresh_page.set_viewport_size({"width": 390, "height": 900})
            refresh_page.emulate_media(reduced_motion="reduce")
            wait_for_layout(refresh_page)
            refresh_page.locator("[data-zone-refresh-selected]").click()
            refresh_page.wait_for_selector(
                "[data-zone-refresh-dialog]", timeout=10_000
            )
            mobile_modal = refresh_page.locator(
                "[data-zone-refresh-dialog]"
            )
            mobile_metrics = refresh_page.evaluate(
                """() => {
                  const modal = document.querySelector('.zone-refresh-modal');
                  const wrap = document.querySelector('.zone-refresh-table-wrap');
                  const slot = document.querySelector('.remove-zones-slot.is-active');
                  const progress = document.querySelector('.zone-refresh-summary .progress-track span');
                  const box = modal.getBoundingClientRect();
                  return {
                    pageOverflow: document.documentElement.scrollWidth - window.innerWidth,
                    modalOverflow: modal.scrollWidth - modal.clientWidth,
                    wrapOverflowX: wrap ? getComputedStyle(wrap).overflowX : '',
                    wrapScroll: wrap ? wrap.scrollWidth : 0,
                    wrapClient: wrap ? wrap.clientWidth : 0,
                    modalWithin: box.left >= -1 && box.right <= window.innerWidth + 1,
                    slotAnimation: slot ? getComputedStyle(slot).animationName : '',
                    progressTransition: progress ? getComputedStyle(progress).transitionDuration : '',
                  };
                }"""
            )
            if (
                mobile_metrics["pageOverflow"] > 1
                or mobile_metrics["modalOverflow"] > 1
                or not mobile_metrics["modalWithin"]
                or mobile_metrics["wrapOverflowX"] not in {"auto", "scroll"}
                or mobile_metrics["wrapScroll"] < mobile_metrics["wrapClient"]
                or mobile_metrics["slotAnimation"] not in {"none", ""}
                or mobile_metrics["progressTransition"] not in {"0s", "0.001ms"}
            ):
                raise AssertionError(f"390 刷新弹窗布局/减少动效异常: {mobile_metrics}")
            refresh_page.screenshot(
                path=os.path.join(shots, "zones_refresh_dialog_390.png")
            )
            mobile_modal.locator("[data-zone-refresh-cancel]").click()
            refresh_page.wait_for_function(
                "document.querySelector('[data-zone-refresh-dialog]')?.getAttribute('data-zone-refresh-status') === 'cancelled'",
                timeout=10_000,
            )
            mobile_modal.locator("[data-zone-refresh-close]").click()
            refresh_page.wait_for_selector(
                "[data-zone-refresh-dialog]",
                state="detached",
                timeout=5_000,
            )
            refresh_page.set_viewport_size({"width": 1440, "height": 1000})
            refresh_page.emulate_media(reduced_motion="no-preference")

            # 确认已不存在的失效条目：标记已移除并从目录消失，不计失败。
            timer.mark('所选域名刷新：失效条目移除与目录更新。')
            refresh_state["scenario"] = "removed"
            refresh_state["hold"] = True
            for zone_name in (
                "alpha.example.com",
                "beta.example.com",
                "gamma.example.com",
            ):
                checkbox = refresh_page.locator(
                    f'[data-zone-row="{zone_name}"] .check-cell input'
                )
                if not checkbox.is_checked():
                    checkbox.check()
            refresh_page.wait_for_selector(".zones-bulk-bar", timeout=5_000)
            refresh_page.locator("[data-zone-refresh-selected]").click()
            refresh_page.wait_for_selector(
                "[data-zone-refresh-dialog]", timeout=10_000
            )
            removed_modal = refresh_page.locator("[data-zone-refresh-dialog]")
            if (
                removed_modal.get_attribute("data-zone-refresh-status")
                != "running"
            ):
                raise AssertionError("失效条目移除场景未进入运行态")
            refresh_state["hold"] = False
            refresh_page.wait_for_selector(
                '[data-zone-refresh-outcome="done"]', timeout=10_000
            )
            removed_text = removed_modal.inner_text()
            if (
                "已刷新 2 个，移除 1 个失效条目" not in removed_text
                or "移除 1" not in removed_text
                or removed_modal.locator(
                    '[data-zone-refresh-item="t1/zb1"][data-zone-refresh-state="removed"]'
                ).count()
                != 1
                or "已从目录移除" not in removed_text
            ):
                raise AssertionError(
                    f"失效条目移除结果异常: {removed_text[:500]}"
                )
            refresh_page.wait_for_function(
                "document.querySelectorAll('[data-zone-row]').length === 2 && !document.querySelector('[data-zone-row=\"beta.example.com\"]')",
                timeout=10_000,
            )
            if (
                refresh_page.locator('[data-zone-row="beta.example.com"]').count()
                != 0
            ):
                raise AssertionError("已移除的失效条目未从目录表格消失")
            if refresh_page.locator("[data-zone-refresh-retry]").count() != 0:
                raise AssertionError("全部成功含移除时不应提供重试")
            removed_modal.locator("[data-zone-refresh-close]").click()
            refresh_page.wait_for_selector(
                "[data-zone-refresh-dialog]",
                state="detached",
                timeout=5_000,
            )
        finally:
            refresh_page.close()
    finally:
        ZONES["items"] = saved_zone_items
        ZONES["total"] = saved_zone_total
        directory_state.update(saved_directory_state)
        zone_directory_settings.update(saved_directory_settings)
        zone_directory_settings["get_failures"] = 0
        zone_directory_settings["put_failures"] = 0
        if refresh_section_errors:
            errors.extend(refresh_section_errors[:3])
