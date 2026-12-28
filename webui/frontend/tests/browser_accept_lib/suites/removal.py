# -*- coding: utf-8 -*-
"""按清单与待迁移域名移除：解析、扫描、确认、重试、取消与范围切换。"""

from __future__ import annotations

import os
import time


def run(ctx) -> None:
    api = ctx.api
    base = ctx.base
    browser = ctx.browser
    errors = ctx.errors
    list_state = ctx.list_state
    moved_state = ctx.moved_state
    open_zones_tool = ctx.open_zones_tool
    pick_account = ctx.pick_account
    shots = ctx.shots
    timer = ctx.timer
    wait_for_animations = ctx.wait_for_animations
    wait_for_layout = ctx.wait_for_layout
    wait_for_shot = ctx.wait_for_shot

    timer.mark('按清单移除域名：解析预览、扫描匹配、确认勾选、删除重试、取消、恢复与失效。')
    # 按清单移除域名：解析预览、扫描匹配、确认勾选、删除重试、取消、恢复与失效。
    list_page = browser.new_page(viewport={"width": 1440, "height": 1000})
    list_page.on(
        "pageerror",
        lambda exc: errors.append(f"list removal pageerror: {exc}"),
    )
    list_page.route("**/api/v1/**", api)
    list_page.goto(f"{base}/zones", wait_until="domcontentloaded")
    list_page.wait_for_selector("[data-zones-page]", timeout=10_000)
    open_zones_tool(list_page, "[data-list-removal-trigger]")
    list_modal = list_page.locator(".list-removal-modal")
    list_modal.wait_for(timeout=10_000)
    list_page.wait_for_selector(".list-removal-setup", timeout=10_000)
    list_setup_text = list_modal.inner_text()
    if (
        "按清单移除域名" not in list_setup_text
        or "清单中的域名是本次删除目标" not in list_setup_text
        or "扫描范围" not in list_setup_text
        or "选择 .txt / .csv 文件" not in list_setup_text
    ):
        raise AssertionError(f"按清单移除设置页异常: {list_setup_text[:500]}")
    if not list_modal.locator(
        'input[name="list-removal-scope"][value="account"]'
    ).is_disabled():
        raise AssertionError("未选择账号时按清单移除当前账号范围应禁用")
    if not list_modal.locator(
        'input[name="list-removal-scope"][value="all"]'
    ).is_checked():
        raise AssertionError("未选择账号时按清单移除默认范围应为全部账号")
    scan_btn = list_modal.get_by_role(
        "button", name="扫描匹配域名", exact=True
    )
    if not scan_btn.is_disabled():
        raise AssertionError("未解析清单前扫描按钮应禁用")
    list_page.screenshot(
        path=os.path.join(shots, "zones_list_setup_1440.png")
    )

    timer.mark('无效清单：解析预览报无效行并禁用扫描。')
    # 无效清单：解析预览报无效行并禁用扫描。
    list_modal.locator("textarea").fill("bad domain")
    list_modal.locator("[data-list-parse]").click()
    list_page.wait_for_selector("[data-list-preview]", timeout=10_000)
    invalid_preview_text = list_modal.inner_text()
    if (
        "有效 0 条" not in invalid_preview_text
        or "无效 1 条" not in invalid_preview_text
        or not scan_btn.is_disabled()
    ):
        raise AssertionError(f"无效清单解析预览异常: {invalid_preview_text[:500]}")
    list_modal.locator("details.moved-removal-errors summary").click()
    if "第 1 行" not in list_modal.inner_text():
        raise AssertionError("无效清单行号明细未展示")

    timer.mark('文件导入有效清单：自动解析并展示有效/重复/无效统计与样例。')
    # 文件导入有效清单：自动解析并展示有效/重复/无效统计与样例。
    csv_bytes = (
        "account,zone\n"
        ",list-a.example.com\n"
        ",flip.example.com\n"
        ",rate.example.com\n"
        ",unselected.example.org\n"
        ",missing.example.com\n"
        "t3,only-t3.example.net\n"
        ",list-a.example.com\n"
        "bad,domain with space\n"
    ).encode("utf-8")
    list_modal.locator('input[type="file"]').set_input_files(
        {"name": "remove-list.csv", "mimeType": "text/csv", "buffer": csv_bytes}
    )
    list_page.wait_for_function(
        "document.querySelector('.list-removal-modal')?.innerText.includes('有效 6 条')",
        timeout=10_000,
    )
    list_preview_text = list_modal.inner_text()
    if (
        "其中 1 条限定账号" not in list_preview_text
        or "忽略重复 1 条，无效 1 条" not in list_preview_text
        or "remove-list.csv" not in list_preview_text
    ):
        raise AssertionError(f"清单文件解析结果异常: {list_preview_text[:500]}")
    if not list_modal.locator("textarea").input_value().count("list-a.example.com"):
        raise AssertionError("文件内容未填入清单文本框")
    list_modal.locator("details.moved-removal-errors summary").click()
    if "第 9 行" not in list_modal.inner_text() or "域名格式无效" not in list_modal.inner_text():
        raise AssertionError("无效清单明细异常")
    list_modal.locator("details").filter(has_text="查看有效条目").locator("summary").click()
    if "t3/only-t3.example.net" not in list_modal.inner_text():
        raise AssertionError("有效条目样例未展示 t3 限定账号")
    if list_state["previews"][-1].find("list-a.example.com") < 0:
        raise AssertionError("预览请求未携带清单原文")
    if scan_btn.is_disabled():
        raise AssertionError("有效清单解析后扫描按钮应可点击")
    list_page.screenshot(
        path=os.path.join(shots, "zones_list_preview_1440.png")
    )

    timer.mark('扫描阶段：并发槽位、账号明细、实时匹配与日志。')
    # 扫描阶段：并发槽位、账号明细、实时匹配与日志。
    scan_btn.click()
    list_page.wait_for_selector("[data-list-scan]", timeout=10_000)
    list_page.wait_for_selector('[data-moved-found-item="za1"]', timeout=10_000)
    list_scan_text = list_modal.inner_text()
    if (
        "正在按清单匹配全部账号的域名" not in list_scan_text
        or "已扫描 1/3" not in list_scan_text
        or "清单有效 6 条" not in list_scan_text
        or "已匹配 1" not in list_scan_text
        or "并发 4" not in list_scan_text
        or "正在扫描 2/4" not in list_scan_text
        or "账号扫描明细" not in list_scan_text
        or "扫描进度日志" not in list_scan_text
    ):
        raise AssertionError(f"按清单扫描态展示异常: {list_scan_text[:500]}")
    if list_state["tasks"]["zl-0001"]["scope"] != "all":
        raise AssertionError("按清单全部账号扫描未以 scope=all 创建任务")
    list_scan_metrics = list_page.evaluate(
        """() => {
          const table = document.querySelector('.moved-removal-account-table');
          const rows = [...(table?.querySelectorAll('tbody tr') ?? [])];
          const accounts = Object.fromEntries(
            rows.map((row) => [
              row.dataset.movedAccountScan,
              {
                state: row.dataset.movedAccountState,
                matched: row.dataset.movedAccountMoved,
                text: row.innerText,
              },
            ])
          );
          const log = document.querySelector('[data-moved-log="scan"]');
          const heights = rows.map((row) => row.getBoundingClientRect().height);
          return {
            header: [...(table?.querySelectorAll('thead th') ?? [])].map((th) => th.textContent?.trim()),
            serials: rows.map((row) => row.querySelector('.moved-removal-seq')?.textContent?.trim()),
            accounts,
            slots: [...document.querySelectorAll('[data-list-scan-slot]')].map((el) => el.dataset.listScanSlot),
            logCount: Number(log?.dataset.movedLogCount ?? 0),
            logText: log?.innerText ?? '',
            minHeight: Math.min(...heights),
            maxHeight: Math.max(...heights),
          };
        }"""
    )
    if (
        list_scan_metrics["header"]
        != ["序号", "账号", "状态", "Zone 总数", "匹配数", "说明"]
        or list_scan_metrics["serials"] != ["1", "2", "3"]
        or list_scan_metrics["slots"] != ["active", "active", "idle", "idle"]
        or list_scan_metrics["accounts"]["t1"]["state"] != "done"
        or list_scan_metrics["accounts"]["t1"]["matched"] != "1"
        or "已完成" not in list_scan_metrics["accounts"]["t1"]["text"]
        or list_scan_metrics["accounts"]["t2"]["state"] != "scanning"
        or list_scan_metrics["accounts"]["t2"]["matched"] != "0"
        or "正在读取账号 zone 列表" not in list_scan_metrics["accounts"]["t2"]["text"]
        or list_scan_metrics["logCount"] <= 0
        or "匹配到清单域名：list-a.example.com" not in list_scan_metrics["logText"]
        or list_scan_metrics["minHeight"] < 16
        or list_scan_metrics["maxHeight"] > 46
    ):
        raise AssertionError(f"按清单扫描明细异常: {list_scan_metrics}")
    if not list_modal.get_by_role("button", name="关闭").is_disabled():
        raise AssertionError("按清单扫描进行中不应允许关闭弹窗")
    list_page.screenshot(
        path=os.path.join(shots, "zones_list_scanning_1440.png")
    )

    timer.mark('刷新恢复活动任务。')
    # 刷新恢复活动任务。
    list_page.reload(wait_until="domcontentloaded")
    list_page.wait_for_selector(".list-removal-modal", timeout=10_000)
    list_modal = list_page.locator(".list-removal-modal")
    list_page.wait_for_selector("[data-list-scan]", timeout=10_000)
    if (
        list_page.evaluate(
            "sessionStorage.getItem('cf-list-removal-task') === 'zl-0001'"
        )
        is not True
    ):
        raise AssertionError("刷新后未保留按清单移除任务标识")

    timer.mark('390 窄屏：弹窗不撑宽页面，表格与日志在容器内滚动。')
    # 390 窄屏：弹窗不撑宽页面，表格与日志在容器内滚动。
    list_page.set_viewport_size({"width": 390, "height": 900})
    wait_for_layout(list_page)
    list_scan_mobile = list_page.evaluate(
        """() => {
          const modal = document.querySelector('.list-removal-modal').getBoundingClientRect();
          const wrap = document.querySelector('.moved-removal-table-wrap-account');
          const wrapRect = wrap.getBoundingClientRect();
          const log = document.querySelector('[data-moved-log="scan"]');
          return {
            overflow: document.documentElement.scrollWidth - window.innerWidth,
            modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
            wrapWithin: wrapRect.left >= modal.left - 1 && wrapRect.right <= modal.right + 1,
            accountTableScrollable: wrap.scrollWidth > wrap.clientWidth,
            logWithin: log ? log.getBoundingClientRect().right <= modal.right + 1 : false,
          };
        }"""
    )
    if (
        list_scan_mobile["overflow"] > 1
        or not list_scan_mobile["modalWithin"]
        or not list_scan_mobile["wrapWithin"]
        or not list_scan_mobile["accountTableScrollable"]
        or not list_scan_mobile["logWithin"]
    ):
        raise AssertionError(f"390 按清单扫描态异常: {list_scan_mobile}")
    list_page.screenshot(
        path=os.path.join(shots, "zones_list_scanning_390.png")
    )
    list_page.set_viewport_size({"width": 1440, "height": 1000})
    wait_for_layout(list_page)

    timer.mark('扫描完成：预览、未匹配原因、默认全选与按账号勾选。')
    # 扫描完成：预览、未匹配原因、默认全选与按账号勾选。
    list_state["tasks"]["zl-0001"]["_release_scan"] = True
    list_page.wait_for_selector('[data-list-account="t1"]', timeout=10_000)
    list_preview_ready = list_modal.inner_text()
    if (
        "匹配到 4 个清单域名，分布在 2 个账号；另有 2 条清单未匹配"
        not in list_preview_ready
        or "list-a.example.com" not in list_preview_ready
        or "t3" not in list_preview_ready
        or "未匹配清单条目 2 条" not in list_preview_ready
    ):
        raise AssertionError(f"按清单预览内容异常: {list_preview_ready[:600]}")
    focused = list_page.evaluate(
        "document.activeElement?.textContent?.trim() ?? ''"
    )
    if focused != "取消":
        raise AssertionError(f"按清单预览默认焦点应在取消按钮，实际: {focused}")
    list_modal.locator(".moved-removal-account-warning summary").click()
    if "token invalid" not in list_modal.inner_text():
        raise AssertionError("按清单预览未展示失败账号原因")
    list_modal.locator("details.list-removal-unmatched summary").click()
    unmatched_text = list_modal.inner_text()
    if (
        "未找到同名域名" not in unmatched_text
        or "账号读取失败，无法确认" not in unmatched_text
        or list_modal.locator("[data-list-unmatched]").count() != 2
    ):
        raise AssertionError(f"未匹配清单原因展示异常: {unmatched_text[-500:]}")
    confirm_all = list_modal.get_by_role(
        "button", name="移除所选 4 个域名", exact=True
    )
    if confirm_all.is_disabled():
        raise AssertionError("按清单预览默认应可确认全部匹配目标")
    preview_table = list_page.evaluate(
        """() => {
          const table = document.querySelector('.moved-removal-table-wrap-preview .moved-removal-table');
          const rows = [...(table?.querySelectorAll('tbody tr') ?? [])];
          return {
            header: [...(table?.querySelectorAll('thead th') ?? [])].map((th) => th.textContent?.trim()),
            serials: rows.map((row) => row.querySelector('.moved-removal-seq')?.textContent?.trim()),
            firstHeight: rows[0]?.getBoundingClientRect().height ?? 0,
          };
        }"""
    )
    if (
        preview_table["header"]
        != ["序号", "选择", "域名", "账号", "Zone ID", "状态"]
        or preview_table["serials"] != ["1", "2", "3", "4"]
        or not preview_table["firstHeight"] <= 40
    ):
        raise AssertionError(f"按清单预览表格异常: {preview_table}")
    list_modal.locator('[data-moved-item="za2"] input').uncheck()
    list_page.wait_for_function(
        "document.querySelector('.list-removal-modal')?.innerText.includes('移除所选 3 个域名')",
        timeout=5_000,
    )
    t1_group = list_modal.locator('[data-list-account="t1"] input')
    if not t1_group.evaluate("el => el.indeterminate"):
        raise AssertionError("按清单账号分组勾选未显示半选状态")
    t1_group.check()
    list_page.wait_for_function(
        "document.querySelector('.list-removal-modal')?.innerText.includes('移除所选 4 个域名')",
        timeout=5_000,
    )
    list_modal.get_by_role("button", name="清除选择", exact=True).click()
    if not list_modal.get_by_role(
        "button", name="移除所选 0 个域名", exact=True
    ).is_disabled():
        raise AssertionError("按清单清空选择后移除按钮仍可点击")
    list_modal.get_by_role("button", name="全选", exact=True).click()
    list_page.wait_for_function(
        "document.querySelector('.list-removal-modal')?.innerText.includes('已选 4 / 4 个域名')",
        timeout=5_000,
    )
    list_page.set_viewport_size({"width": 390, "height": 900})
    wait_for_layout(list_page)
    list_preview_mobile = list_page.evaluate(
        """() => {
          const modal = document.querySelector('.list-removal-modal').getBoundingClientRect();
          const wrap = document.querySelector('.moved-removal-table-wrap-preview');
          const wrapRect = wrap.getBoundingClientRect();
          return {
            overflow: document.documentElement.scrollWidth - window.innerWidth,
            modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
            wrapWithin: wrapRect.left >= modal.left - 1 && wrapRect.right <= modal.right + 1,
            tableScrollable: wrap.scrollWidth > wrap.clientWidth,
            modalLeft: modal.left,
            modalRight: modal.right,
            wrapLeft: wrapRect.left,
            wrapRight: wrapRect.right,
          };
        }"""
    )
    if (
        list_preview_mobile["overflow"] > 1
        or not list_preview_mobile["modalWithin"]
        or not list_preview_mobile["wrapWithin"]
        or not list_preview_mobile["tableScrollable"]
    ):
        raise AssertionError(f"390 按清单预览弹窗异常: {list_preview_mobile}")
    list_page.screenshot(
        path=os.path.join(shots, "zones_list_preview_390.png")
    )
    list_page.set_viewport_size({"width": 1440, "height": 1000})
    wait_for_layout(list_page)
    wait_for_shot(ctx, list_page, 120)
    list_page.screenshot(
        path=os.path.join(shots, "zones_list_preview_ready_1440.png")
    )
    list_modal.locator('[data-moved-item="zu1"] input').uncheck()
    list_page.wait_for_function(
        "document.querySelector('.list-removal-modal')?.innerText.includes('移除所选 3 个域名')",
        timeout=5_000,
    )

    timer.mark('确认删除、部分失败与失败重试。')
    # 确认删除、部分失败与失败重试。
    list_modal.get_by_role(
        "button", name="移除所选 3 个域名", exact=True
    ).click()
    list_page.wait_for_selector("[data-list-live]", timeout=10_000)
    list_live = list_modal.locator("[data-list-live]")
    list_live_text = list_live.inner_text()
    if (
        "正在移除清单域名" not in list_live_text
        or "并发 4" not in list_live_text
        or "进行中 1/4" not in list_live_text
        or "已移除 0" not in list_live_text
        or "%" in list_live_text
    ):
        raise AssertionError(f"按清单删除进行中展示异常: {list_live_text}")
    delete_log = list_modal.locator('[data-moved-log="delete"]')
    if delete_log.count() != 1:
        raise AssertionError("按清单删除进行中缺少进度日志面板")
    if (
        "已确认移除 3 个域名" not in delete_log.inner_text()
        or int(delete_log.get_attribute("data-moved-log-count") or "0") <= 0
    ):
        raise AssertionError("按清单删除进度日志异常")
    if list_state["confirm_payloads"][-1] != [
        {"account": "t1", "zone_id": "za1"},
        {"account": "t1", "zone_id": "za2"},
        {"account": "t1", "zone_id": "zr1"},
    ]:
        raise AssertionError(
            f"按清单确认目标载荷异常: {list_state['confirm_payloads'][-1]}"
        )
    if (
        list_modal.locator('[data-moved-row="za1"]').get_attribute(
            "data-moved-status"
        )
        != "in_flight"
        or list_modal.locator('[data-moved-row="zr1"]').get_attribute(
            "data-moved-status"
        )
        != "queued"
        or list_modal.locator('[data-moved-row="zu1"]').get_attribute(
            "data-moved-status"
        )
        != "skipped"
    ):
        raise AssertionError("按清单删除逐项状态未体现进行中、等待与未选择跳过")
    list_page.screenshot(
        path=os.path.join(shots, "zones_list_running_1440.png")
    )
    list_state["tasks"]["zl-0001"]["_release_delete"] = True
    list_page.wait_for_selector(
        ".remove-zones-result.is-warning", timeout=10_000
    )
    list_partial_text = list_modal.inner_text()
    if (
        "已移除 1 个，跳过 2 个，失败 1 个" not in list_partial_text
        or "域名信息已变化，未执行删除" not in list_partial_text
        or "HTTP 429: rate limit exceeded" not in list_partial_text
        or "重试失败项（1）" not in list_partial_text
    ):
        raise AssertionError(f"按清单部分失败结果异常: {list_partial_text[:600]}")
    if (
        list_modal.locator('[data-moved-row="za1"]').get_attribute(
            "data-moved-status"
        )
        != "removed"
        or list_modal.locator('[data-moved-row="za2"]').get_attribute(
            "data-moved-status"
        )
        != "skipped"
        or list_modal.locator('[data-moved-row="zr1"]').get_attribute(
            "data-moved-status"
        )
        != "error"
        or list_modal.locator('[data-moved-row="zu1"]').get_attribute(
            "data-moved-status"
        )
        != "skipped"
    ):
        raise AssertionError("按清单部分失败逐项状态异常")
    list_page.screenshot(
        path=os.path.join(shots, "zones_list_result_1440.png")
    )
    list_modal.get_by_role(
        "button", name="重试失败项（1）", exact=True
    ).click()
    list_page.wait_for_selector("[data-list-live]", timeout=10_000)
    list_state["tasks"]["zl-0001"]["_release_retry"] = True
    list_page.wait_for_function(
        "document.querySelector('.list-removal-modal')?.innerText.includes('重试 1 次后成功')",
        timeout=10_000,
    )
    list_retry_text = list_modal.inner_text()
    if (
        "已移除 2 个，跳过 2 个，1 个账号扫描失败" not in list_retry_text
        or "重试失败项" in list_retry_text
    ):
        raise AssertionError(f"按清单重试结果异常: {list_retry_text[:600]}")
    list_modal.get_by_role("button", name="完成", exact=True).click()
    list_page.wait_for_selector(
        ".list-removal-modal", state="detached", timeout=5_000
    )

    timer.mark('服务重启/任务失效：保留过期提示并重新选择清单与范围。')
    # 服务重启/任务失效：保留过期提示并重新选择清单与范围。
    list_page.evaluate(
        "sessionStorage.setItem('cf-list-removal-task', 'zl-missing')"
    )
    list_page.reload(wait_until="domcontentloaded")
    list_page.wait_for_selector(".list-removal-modal", timeout=10_000)
    list_modal = list_page.locator(".list-removal-modal")
    expired_text = list_modal.inner_text()
    if (
        "上次任务已失效" not in expired_text
        or "重新选择清单与范围" not in expired_text
    ):
        raise AssertionError(f"按清单失效任务提示异常: {expired_text[:400]}")
    list_modal.get_by_role(
        "button", name="重新选择清单与范围", exact=True
    ).click()
    list_page.wait_for_selector(".list-removal-setup", timeout=10_000)
    if list_modal.locator("textarea").input_value() != "":
        raise AssertionError("重新选择清单与范围后应清空已解析内容")
    list_modal.get_by_role("button", name="取消", exact=True).click()
    list_page.wait_for_selector(
        ".list-removal-modal", state="detached", timeout=5_000
    )
    list_page.close()

    timer.mark('当前账号范围与“更换清单/范围”取消等待确认任务。')
    # 当前账号范围与“更换清单/范围”取消等待确认任务。
    list_scope_page = browser.new_page(
        viewport={"width": 1440, "height": 1000}
    )
    list_scope_page.on(
        "pageerror",
        lambda exc: errors.append(f"list scope pageerror: {exc}"),
    )
    list_scope_page.route("**/api/v1/**", api)
    list_scope_page.goto(f"{base}/zones", wait_until="domcontentloaded")
    list_scope_page.wait_for_selector("[data-zones-page]", timeout=10_000)
    pick_account(list_scope_page, "t1")
    ctx.select_account_scope(list_scope_page, "t1")
    list_scope_page.wait_for_function(
        "document.querySelector('[data-account-scope]')?.getAttribute('data-account-scope-value') === 't1'",
        timeout=5_000,
    )
    open_zones_tool(list_scope_page, "[data-list-removal-trigger]")
    list_scope_page.wait_for_selector(".list-removal-modal", timeout=10_000)
    list_scope_page.wait_for_selector(".list-removal-setup", timeout=10_000)
    scope_modal = list_scope_page.locator(".list-removal-modal")
    if not scope_modal.locator(
        'input[name="list-removal-scope"][value="account"]'
    ).is_checked():
        raise AssertionError("已选账号时按清单移除默认范围应为当前账号")
    if "当前账号：t1" not in scope_modal.inner_text():
        raise AssertionError("按清单当前账号范围未展示账号名")
    scope_modal.locator("textarea").fill(
        "account,zone\n,list-a.example.com\n,flip.example.com\nt2,two.example.net"
    )
    scope_modal.locator("[data-list-parse]").click()
    list_scope_page.wait_for_selector("[data-list-preview]", timeout=10_000)
    scope_modal.get_by_role(
        "button", name="扫描匹配域名", exact=True
    ).click()
    list_scope_page.wait_for_selector("[data-list-scan]", timeout=10_000)
    list_scope_page.wait_for_selector(
        '[data-moved-found-item="za1"]', timeout=10_000
    )
    if "正在按清单匹配当前账号 t1 的域名" not in scope_modal.inner_text():
        raise AssertionError("按清单当前账号扫描进度未展示账号名")
    list_state["tasks"]["zl-0002"]["_release_scan"] = True
    list_scope_page.wait_for_selector('[data-list-account="t1"]', timeout=10_000)
    scope_preview_text = scope_modal.inner_text()
    if (
        "当前账号 t1 · " not in scope_preview_text
        or "匹配到 2 个清单域名" not in scope_preview_text
        or scope_modal.locator('[data-list-account="t2"]').count() != 0
        or "账号扫描失败" in scope_preview_text
    ):
        raise AssertionError(f"按清单当前账号预览异常: {scope_preview_text[:500]}")
    scope_modal.locator("details.list-removal-unmatched summary").click()
    if "不在所选范围" not in scope_modal.inner_text():
        raise AssertionError("按清单当前账号范围未展示范围外未匹配原因")
    list_scope_page.screenshot(
        path=os.path.join(shots, "zones_list_account_scope_1440.png")
    )
    scope_modal.locator("[data-list-change-scope]").click()
    list_scope_page.wait_for_selector(".list-removal-setup", timeout=10_000)
    if not scope_modal.locator(
        'input[name="list-removal-scope"][value="account"]'
    ).is_checked():
        raise AssertionError("更换清单/范围后未保留当前账号选择")
    if scope_modal.locator("textarea").input_value() != "":
        raise AssertionError("更换清单/范围后应清空已解析清单")
    deadline = time.time() + 5
    while "zl-0002" not in list_state["cancels"] and time.time() < deadline:
        time.sleep(0.05)
    if "zl-0002" not in list_state["cancels"]:
        raise AssertionError("更换清单/范围未取消等待确认的按清单任务")
    scope_modal.get_by_role("button", name="取消", exact=True).click()
    list_scope_page.wait_for_selector(
        ".list-removal-modal", state="detached", timeout=5_000
    )
    list_scope_page.close()

    timer.mark('待迁移移除：范围选择、扫描并发槽位、实时发现与 390 布局。')
    moved_page = browser.new_page(viewport={"width": 1440, "height": 1000})
    moved_page.on(
        "pageerror",
        lambda exc: errors.append(f"moved removal pageerror: {exc}"),
    )
    moved_page.route("**/api/v1/**", api)
    moved_page.goto(f"{base}/zones", wait_until="domcontentloaded")
    moved_page.wait_for_selector("[data-zones-page]", timeout=10_000)
    open_zones_tool(moved_page, "[data-moved-removal-trigger]")
    moved_modal = moved_page.locator(".moved-removal-modal")
    moved_modal.wait_for(timeout=10_000)
    moved_page.wait_for_selector(".moved-removal-scope", timeout=10_000)
    setup_text = moved_modal.inner_text()
    if (
        "扫描范围" not in setup_text
        or "当前账号" not in setup_text
        or "全部账号" not in setup_text
        or "请先在域名管理页选择账号" not in setup_text
    ):
        raise AssertionError(f"待迁移范围选择页异常: {setup_text[:400]}")
    wait_for_animations(moved_page, ".moved-removal-modal")
    account_scope_radio = moved_modal.locator(
        'input[name="moved-removal-scope"][value="account"]'
    )
    all_scope_radio = moved_modal.locator(
        'input[name="moved-removal-scope"][value="all"]'
    )
    if not account_scope_radio.is_disabled():
        raise AssertionError("未选择账号时当前账号范围应禁用")
    if not all_scope_radio.is_checked():
        raise AssertionError("未选择账号时默认范围应为全部账号")
    moved_page.screenshot(
        path=os.path.join(shots, "zones_moved_setup_1440.png")
    )
    moved_modal.get_by_role(
        "button", name="扫描待迁移域名", exact=True
    ).click()
    moved_page.wait_for_selector("[data-moved-scan]", timeout=10_000)
    moved_page.wait_for_selector(
        '[data-moved-found-item="za1"]', timeout=10_000
    )
    scan_text = moved_modal.inner_text()
    if (
        "正在扫描全部账号中的待迁移域名" not in scan_text
        or "已扫描 1/3" not in scan_text
        or "已发现 1 个待迁移域名" not in scan_text
        or "moved-a.example.com" not in scan_text
        or "按账号实时列出" not in scan_text
        or "并发 4" not in scan_text
        or "正在扫描 2/4" not in scan_text
        or "账号扫描明细" not in scan_text
        or "扫描进度日志" not in scan_text
    ):
        raise AssertionError(f"待迁移扫描态展示异常: {scan_text[:500]}")
    scan_progress = moved_page.evaluate(
        """() => {
          const table = document.querySelector('.moved-removal-account-table');
          const rows = [...(table?.querySelectorAll('tbody tr') ?? [])];
          const accounts = Object.fromEntries(
            rows.map((row) => [
              row.dataset.movedAccountScan,
              {
                state: row.dataset.movedAccountState,
                moved: row.dataset.movedAccountMoved,
                text: row.innerText,
              },
            ])
          );
          const log = document.querySelector('[data-moved-log="scan"]');
          const logRows = [...(log?.querySelectorAll('.scan-event') ?? [])];
          const heights = rows.map((row) => row.getBoundingClientRect().height);
          const cellOverflow = rows
            .flatMap((row) => [...row.querySelectorAll('td')])
            .filter((td) => {
              const box = td.getBoundingClientRect();
              return [...td.querySelectorAll('*')].some((el) => {
                const rect = el.getBoundingClientRect();
                return (
                  rect.left < box.left - 1 ||
                  rect.right > box.right + 1 ||
                  rect.top < box.top - 1 ||
                  rect.bottom > box.bottom + 1
                );
              });
            }).length;
          const titled = rows.every(
            (row) =>
              row.querySelector('.moved-removal-account')?.getAttribute('title') &&
              row.querySelector('.moved-removal-message')?.getAttribute('title')
          );
          return {
            header: [...(table?.querySelectorAll('thead th') ?? [])].map((th) => th.textContent?.trim()),
            serials: rows.map((row) => row.querySelector('.moved-removal-seq')?.textContent?.trim()),
            accounts,
            slots: [...document.querySelectorAll('[data-moved-scan-slot]')].map((el) => el.dataset.movedScanSlot),
            logCount: Number(log?.dataset.movedLogCount ?? 0),
            logRows: logRows.length,
            logText: log?.innerText ?? '',
            logScrollable: log ? log.scrollHeight > log.clientHeight : false,
            minHeight: Math.min(...heights),
            maxHeight: Math.max(...heights),
            cellOverflow,
            titled,
          };
        }"""
    )
    if (
        scan_progress["header"]
        != ["序号", "账号", "状态", "Zone 总数", "待迁移", "说明"]
        or scan_progress["serials"] != ["1", "2", "3"]
        or scan_progress["slots"] != ["active", "active", "idle", "idle"]
        or scan_progress["accounts"]["t1"]["state"] != "done"
        or scan_progress["accounts"]["t1"]["moved"] != "1"
        or "已完成" not in scan_progress["accounts"]["t1"]["text"]
        or scan_progress["accounts"]["t2"]["state"] != "scanning"
        or scan_progress["accounts"]["t2"]["moved"] != "0"
        or "正在读取账号 zone 列表" not in scan_progress["accounts"]["t2"]["text"]
        or scan_progress["accounts"]["t3"]["state"] != "scanning"
        or scan_progress["logCount"] <= 0
        or scan_progress["logRows"] != scan_progress["logCount"]
        or "发现待迁移域名：moved-a.example.com" not in scan_progress["logText"]
        or "开始扫描账号 t2" not in scan_progress["logText"]
        or scan_progress["minHeight"] < 16
        or scan_progress["maxHeight"] > 46
        or scan_progress["cellOverflow"] != 0
        or not scan_progress["titled"]
    ):
        raise AssertionError(f"扫描并行与账号进度展示异常: {scan_progress}")
    if moved_state["tasks"]["zr-0001"]["scope"] != "all":
        raise AssertionError("全部账号扫描未以 scope=all 创建任务")
    scan_table = moved_page.evaluate(
        """() => {
          const wrap = document.querySelector('.moved-removal-live-found .moved-removal-table-wrap');
          const table = wrap?.querySelector('table');
          const rows = [...(table?.querySelectorAll('tbody tr') ?? [])];
          return {
            header: [...(table?.querySelectorAll('thead th') ?? [])].map((th) => th.textContent?.trim()),
            rows: rows.length,
            firstSeq: rows[0]?.querySelector('.moved-removal-seq')?.textContent?.trim(),
            firstHeight: rows[0]?.getBoundingClientRect().height ?? 0,
            firstAccount: rows[0]?.querySelector('.moved-removal-account')?.textContent?.trim(),
          };
        }"""
    )
    if (
        scan_table["header"] != ["序号", "域名", "账号", "Zone ID", "状态"]
        or scan_table["rows"] != 1
        or scan_table["firstSeq"] != "1"
        or not scan_table["firstHeight"] <= 40
        or scan_table["firstAccount"] != "t1"
    ):
        raise AssertionError(f"扫描中实时列表表格异常: {scan_table}")
    if not moved_modal.get_by_role("button", name="关闭").is_disabled():
        raise AssertionError("扫描进行中不应允许关闭待迁移弹窗")
    moved_page.screenshot(
        path=os.path.join(shots, "zones_moved_scanning_1440.png")
    )
    moved_page.set_viewport_size({"width": 390, "height": 900})
    wait_for_layout(moved_page)
    scan_mobile = moved_page.evaluate(
        """() => {
          const modal = document.querySelector('.moved-removal-modal').getBoundingClientRect();
          const wrap = document.querySelector('.moved-removal-table-wrap-account');
          const wrapRect = wrap.getBoundingClientRect();
          const log = document.querySelector('[data-moved-log="scan"]');
          return {
            overflow: document.documentElement.scrollWidth - window.innerWidth,
            modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
            wrapWithin: wrapRect.left >= modal.left - 1 && wrapRect.right <= modal.right + 1,
            accountTableScrollable: wrap.scrollWidth > wrap.clientWidth,
            logWithin: log ? log.getBoundingClientRect().right <= modal.right + 1 : false,
          };
        }"""
    )
    if (
        scan_mobile["overflow"] > 1
        or not scan_mobile["modalWithin"]
        or not scan_mobile["wrapWithin"]
        or not scan_mobile["accountTableScrollable"]
        or not scan_mobile["logWithin"]
    ):
        raise AssertionError(f"390 待迁移扫描态异常: {scan_mobile}")
    moved_page.screenshot(
        path=os.path.join(shots, "zones_moved_scanning_390.png")
    )
    moved_page.set_viewport_size({"width": 1440, "height": 1000})
    wait_for_layout(moved_page)
    timer.mark('待迁移移除：扫描完成预览、分组勾选与 390 布局。')
    moved_state["tasks"]["zr-0001"]["_release_scan"] = True
    moved_page.wait_for_selector(
        '[data-moved-account="t1"]', timeout=10_000
    )
    preview_text = moved_modal.inner_text()
    if (
        "发现 3 个待迁移域名，分布在 2 个账号" not in preview_text
        or "moved-a.example.com" not in preview_text
        or "moved-b.example.net" not in preview_text
        or "待迁移" not in preview_text
        or "t3" not in preview_text
    ):
        raise AssertionError(f"待迁移预览内容异常: {preview_text[:500]}")
    focused = moved_page.evaluate(
        "document.activeElement?.textContent?.trim() ?? ''"
    )
    if focused != "取消":
        raise AssertionError(f"待迁移预览默认焦点应在取消按钮，实际: {focused}")
    moved_modal.get_by_text("查看失败账号", exact=True).click()
    if "token invalid" not in moved_modal.inner_text():
        raise AssertionError("待迁移失败账号明细未展示错误原因")
    if moved_modal.locator('[data-moved-account="t2"]').count() != 1:
        raise AssertionError("待迁移预览未按账号分组")
    if (
        moved_page.evaluate(
            "getComputedStyle(document.querySelector('.moved-removal-modal')).animationName"
        )
        == "none"
    ):
        raise AssertionError("待迁移弹窗缺少入场动画")
    confirm_btn = moved_modal.get_by_role(
        "button", name="移除所选 3 个域名", exact=True
    )
    if confirm_btn.is_disabled():
        raise AssertionError("待迁移预览默认应可确认全部目标")
    preview_table = moved_page.evaluate(
        """() => {
          const table = document.querySelector('.moved-removal-table-wrap-preview .moved-removal-table');
          const rows = [...(table?.querySelectorAll('tbody tr') ?? [])];
          return {
            header: [...(table?.querySelectorAll('thead th') ?? [])].map((th) => th.textContent?.trim()),
            serials: rows.map((row) => row.querySelector('.moved-removal-seq')?.textContent?.trim()),
            firstHeight: rows[0]?.getBoundingClientRect().height ?? 0,
          };
        }"""
    )
    if (
        preview_table["header"]
        != ["序号", "选择", "域名", "账号", "Zone ID", "状态"]
        or preview_table["serials"] != ["1", "2", "3"]
        or not preview_table["firstHeight"] <= 40
    ):
        raise AssertionError(f"待迁移预览表格异常: {preview_table}")
    moved_modal.locator('[data-moved-item="za2"] input').uncheck()
    moved_page.wait_for_function(
        "document.querySelector('.moved-removal-modal')?.innerText.includes('移除所选 2 个域名')",
        timeout=5_000,
    )
    t1_group_checkbox = moved_modal.locator(
        '[data-moved-account="t1"] input'
    )
    if not t1_group_checkbox.evaluate("el => el.indeterminate"):
        raise AssertionError("账号分组勾选未显示半选状态")
    t1_group_checkbox.check()
    moved_page.wait_for_function(
        "document.querySelector('.moved-removal-modal')?.innerText.includes('移除所选 3 个域名')",
        timeout=5_000,
    )
    moved_modal.get_by_role("button", name="清除选择", exact=True).click()
    if not moved_modal.get_by_role(
        "button", name="移除所选 0 个域名", exact=True
    ).is_disabled():
        raise AssertionError("清空选择后移除按钮仍可点击")
    moved_modal.get_by_role("button", name="全选", exact=True).click()
    moved_page.wait_for_function(
        "document.querySelector('.moved-removal-modal')?.innerText.includes('已选 3 / 3 个域名')",
        timeout=5_000,
    )
    moved_page.screenshot(
        path=os.path.join(shots, "zones_moved_preview_1440.png")
    )
    moved_page.set_viewport_size({"width": 390, "height": 900})
    wait_for_layout(moved_page)
    moved_preview_mobile = moved_page.evaluate(
        """() => {
          const modal = document.querySelector('.moved-removal-modal').getBoundingClientRect();
          const wrap = document.querySelector('.moved-removal-table-wrap-preview');
          const wrapRect = wrap.getBoundingClientRect();
          return {
            overflow: document.documentElement.scrollWidth - window.innerWidth,
            modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
            wrapWithin: wrapRect.left >= modal.left - 1 && wrapRect.right <= modal.right + 1,
            tableScrollable: wrap.scrollWidth > wrap.clientWidth,
          };
        }"""
    )
    if (
        moved_preview_mobile["overflow"] > 1
        or not moved_preview_mobile["modalWithin"]
        or not moved_preview_mobile["wrapWithin"]
        or not moved_preview_mobile["tableScrollable"]
    ):
        raise AssertionError(
            f"390 待迁移预览弹窗异常: {moved_preview_mobile}"
        )
    moved_page.screenshot(
        path=os.path.join(shots, "zones_moved_preview_390.png")
    )
    moved_page.set_viewport_size({"width": 1440, "height": 1000})
    wait_for_layout(moved_page)
    timer.mark('待迁移移除：确认删除、进度槽位与部分失败重试。')
    moved_modal.get_by_role(
        "button", name="移除所选 3 个域名", exact=True
    ).click()
    moved_page.wait_for_selector("[data-moved-live]", timeout=10_000)
    live = moved_modal.locator("[data-moved-live]")
    live_text = live.inner_text()
    if (
        "正在移除待迁移域名" not in live_text
        or "并发 4" not in live_text
        or "进行中 1/4" not in live_text
        or "已移除 0" not in live_text
        or "%" in live_text
    ):
        raise AssertionError(f"待迁移删除进行中展示异常: {live_text}")
    delete_log = moved_modal.locator('[data-moved-log="delete"]')
    if delete_log.count() != 1:
        raise AssertionError("待迁移删除进行中缺少进度日志面板")
    delete_log_text = delete_log.inner_text()
    if (
        "删除进度日志" not in delete_log_text
        or "已确认移除 3 个域名" not in delete_log_text
        or int(delete_log.get_attribute("data-moved-log-count") or "0") <= 0
    ):
        raise AssertionError(f"待迁移删除进度日志异常: {delete_log_text[:300]}")
    running_table = moved_page.evaluate(
        """() => {
          const table = document.querySelector('.moved-removal-table-wrap-progress .moved-removal-table');
          const rows = [...(table?.querySelectorAll('tbody tr') ?? [])];
          return {
            header: [...(table?.querySelectorAll('thead th') ?? [])].map((th) => th.textContent?.trim()),
            serials: rows.map((row) => row.querySelector('.moved-removal-seq')?.textContent?.trim()),
            firstHeight: rows[0]?.getBoundingClientRect().height ?? 0,
          };
        }"""
    )
    if (
        running_table["header"]
        != ["序号", "域名", "账号", "Zone ID", "状态", "说明"]
        or running_table["serials"] != ["1", "2", "3"]
        or not running_table["firstHeight"] <= 40
    ):
        raise AssertionError(f"待迁移删除进度表格异常: {running_table}")
    if (
        moved_modal.locator('[data-moved-row="za1"]').get_attribute(
            "data-moved-status"
        )
        != "in_flight"
        or moved_modal.locator('[data-moved-row="zb1"]').get_attribute(
            "data-moved-status"
        )
        != "queued"
    ):
        raise AssertionError("待迁移删除逐项状态未体现进行中与等待")
    if moved_state["confirm_payloads"][-1] != [
        {"account": "t1", "zone_id": "za1"},
        {"account": "t1", "zone_id": "za2"},
        {"account": "t2", "zone_id": "zb1"},
    ]:
        raise AssertionError(
            f"确认目标载荷异常: {moved_state['confirm_payloads'][-1]}"
        )
    moved_page.screenshot(
        path=os.path.join(shots, "zones_moved_running_1440.png")
    )
    moved_state["tasks"]["zr-0001"]["_release_delete"] = True
    moved_page.wait_for_selector(
        ".remove-zones-result.is-warning", timeout=10_000
    )
    partial_text = moved_modal.inner_text()
    if (
        "已移除 1 个，跳过 1 个，失败 1 个" not in partial_text
        or "状态已变为 active，未执行删除" not in partial_text
        or "HTTP 429: rate limit exceeded" not in partial_text
        or "重试失败项（1）" not in partial_text
    ):
        raise AssertionError(f"待迁移部分失败结果异常: {partial_text[:600]}")
    if (
        moved_modal.locator('[data-moved-row="za1"]').get_attribute(
            "data-moved-status"
        )
        != "removed"
        or moved_modal.locator('[data-moved-row="za2"]').get_attribute(
            "data-moved-status"
        )
        != "skipped"
        or moved_modal.locator('[data-moved-row="zb1"]').get_attribute(
            "data-moved-status"
        )
        != "error"
    ):
        raise AssertionError("待迁移部分失败逐项状态异常")
    moved_page.screenshot(
        path=os.path.join(shots, "zones_moved_partial_1440.png")
    )
    moved_modal.get_by_role(
        "button", name="重试失败项（1）", exact=True
    ).click()
    moved_page.wait_for_selector("[data-moved-live]", timeout=10_000)
    moved_state["tasks"]["zr-0001"]["_release_retry"] = True
    moved_page.wait_for_function(
        "document.querySelector('.moved-removal-modal')?.innerText.includes('重试 1 次后成功')",
        timeout=10_000,
    )
    retry_text = moved_modal.inner_text()
    if (
        "已移除 2 个，跳过 1 个" not in retry_text
        or "账号扫描失败" not in retry_text
        or "执行记录" not in retry_text
    ):
        raise AssertionError(f"待迁移重试完成结果异常: {retry_text[:600]}")
    if (
        moved_modal.locator('[data-moved-row="zb1"]').get_attribute(
            "data-moved-status"
        )
        != "removed"
    ):
        raise AssertionError("重试失败项后未移除成功")
    wait_for_shot(ctx, moved_page, 260)
    moved_page.screenshot(
        path=os.path.join(shots, "zones_moved_done_1440.png")
    )
    moved_modal.get_by_role("button", name="完成", exact=True).click()
    moved_page.wait_for_selector(
        ".moved-removal-modal", state="detached", timeout=5_000
    )

    timer.mark('服务重启后任务失效恢复与刷新恢复任务：无效 ID -> 重新选择范围 -> 刷新恢复 -> 取消任务。')
    # 服务重启后任务失效恢复与刷新恢复任务：无效 ID -> 重新选择范围 -> 刷新恢复 -> 取消任务。
    moved_page.evaluate(
        "sessionStorage.setItem('cf-moved-removal-task', 'zr-missing')"
    )
    moved_page.reload(wait_until="domcontentloaded")
    moved_page.wait_for_selector(".moved-removal-modal", timeout=10_000)
    moved_page.wait_for_selector("text=上次任务已失效", timeout=10_000)
    moved_modal = moved_page.locator(".moved-removal-modal")
    moved_modal.get_by_role(
        "button", name="重新选择范围", exact=True
    ).click()
    moved_page.wait_for_selector(".moved-removal-scope", timeout=10_000)
    moved_modal.get_by_role(
        "button", name="扫描待迁移域名", exact=True
    ).click()
    moved_page.wait_for_selector("[data-moved-scan]", timeout=10_000)
    moved_page.wait_for_function(
        "sessionStorage.getItem('cf-moved-removal-task') === 'zr-0002'",
        timeout=10_000,
    )
    moved_page.reload(wait_until="domcontentloaded")
    moved_page.wait_for_selector(".moved-removal-modal", timeout=10_000)
    moved_page.wait_for_selector("[data-moved-scan]", timeout=10_000)
    if "正在扫描全部账号中的待迁移域名" not in moved_modal.inner_text():
        raise AssertionError("刷新后未恢复待迁移扫描任务")
    moved_modal.get_by_role("button", name="取消任务", exact=True).click()
    moved_page.wait_for_selector(
        ".remove-zones-result.is-warning", timeout=10_000
    )
    if "任务已取消" not in moved_modal.inner_text():
        raise AssertionError("取消待迁移任务后未显示取消结果")
    moved_modal.get_by_role("button", name="完成", exact=True).click()
    moved_page.wait_for_selector(
        ".moved-removal-modal", state="detached", timeout=5_000
    )
    if moved_page.evaluate(
        "sessionStorage.getItem('cf-moved-removal-task')"
    ):
        raise AssertionError("关闭待迁移弹窗后未清理会话任务标识")
    if "zr-0002" not in moved_state["cancels"]:
        raise AssertionError("取消任务未调用取消接口")

    timer.mark('代表性规模：30 个域名紧凑明细表在弹窗内限高滚动并显示 1–30 序号，390 表格容器内横滚且页面不横滚；关闭等待确')
    # 代表性规模：30 个域名紧凑明细表在弹窗内限高滚动并显示 1–30 序号，390 表格容器内横滚且页面不横滚；关闭等待确认的弹窗会取消任务。
    moved_state["scenario"] = "stress"
    open_zones_tool(moved_page, "[data-moved-removal-trigger]")
    moved_page.wait_for_selector(".moved-removal-modal", timeout=10_000)
    moved_page.wait_for_selector(".moved-removal-scope", timeout=10_000)
    moved_modal = moved_page.locator(".moved-removal-modal")
    moved_modal.get_by_role(
        "button", name="扫描待迁移域名", exact=True
    ).click()
    moved_page.wait_for_selector("[data-moved-scan]", timeout=10_000)
    moved_page.wait_for_function(
        "sessionStorage.getItem('cf-moved-removal-task') === 'zr-0003'",
        timeout=10_000,
    )
    moved_state["tasks"]["zr-0003"]["_release_scan"] = True
    moved_page.wait_for_selector(
        '[data-moved-account="t3"]', timeout=10_000
    )
    moved_modal = moved_page.locator(".moved-removal-modal")
    many_preview = moved_page.evaluate(
        """() => {
          const wrap = document.querySelector('.moved-removal-table-wrap-preview');
          const table = wrap.querySelector('.moved-removal-table');
          const rows = [...table.querySelectorAll('tbody tr')];
          const heights = rows.map((row) => row.getBoundingClientRect().height);
          const serials = rows.map((row) => row.querySelector('.moved-removal-seq')?.textContent?.trim());
          const cellOverflow = rows
            .flatMap((row) => [...row.querySelectorAll('td')])
            .filter((td) => {
              const box = td.getBoundingClientRect();
              return [...td.querySelectorAll('*')].some((el) => {
                const rect = el.getBoundingClientRect();
                return (
                  rect.left < box.left - 1 ||
                  rect.right > box.right + 1 ||
                  rect.top < box.top - 1 ||
                  rect.bottom > box.bottom + 1
                );
              });
            }).length;
          const titled = rows.every(
            (row) =>
              row.querySelector('.moved-removal-domain')?.getAttribute('title') &&
              row.querySelector('.moved-removal-zoneid code')?.getAttribute('title')
          );
          const modal = document.querySelector('.moved-removal-modal').getBoundingClientRect();
          return {
            count: rows.length,
            header: [...table.querySelectorAll('thead th')].map((th) => th.textContent?.trim()),
            serials,
            cellOverflow,
            titled,
            minHeight: Math.min(...heights),
            scrollHeight: wrap.scrollHeight,
            clientHeight: wrap.clientHeight,
            scrollWidth: wrap.scrollWidth,
            clientWidth: wrap.clientWidth,
            modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
          };
        }"""
    )
    if (
        many_preview["count"] != 30
        or many_preview["header"]
        != ["序号", "选择", "域名", "账号", "Zone ID", "状态"]
        or many_preview["serials"] != [str(i) for i in range(1, 31)]
        or many_preview["cellOverflow"] != 0
        or not many_preview["titled"]
        or many_preview["minHeight"] < 16
        or many_preview["scrollHeight"] <= many_preview["clientHeight"]
        or many_preview["scrollWidth"] > many_preview["clientWidth"] + 1
        or not many_preview["modalWithin"]
    ):
        raise AssertionError(f"30 个待迁移域名预览列表异常: {many_preview}")
    if "已选 30 / 30 个域名" not in moved_modal.inner_text():
        raise AssertionError("多域名预览默认全选计数异常")
    moved_page.screenshot(
        path=os.path.join(shots, "zones_moved_many_1440.png")
    )
    moved_page.set_viewport_size({"width": 390, "height": 900})
    wait_for_layout(moved_page)
    many_mobile = moved_page.evaluate(
        """() => {
          const wrap = document.querySelector('.moved-removal-table-wrap-preview');
          const rows = [...wrap.querySelectorAll('tbody tr')];
          const heights = rows.map((row) => row.getBoundingClientRect().height);
          const modal = document.querySelector('.moved-removal-modal').getBoundingClientRect();
          const wrapRect = wrap.getBoundingClientRect();
          return {
            count: rows.length,
            minHeight: Math.min(...heights),
            scrollHeight: wrap.scrollHeight,
            clientHeight: wrap.clientHeight,
            overflow: document.documentElement.scrollWidth - window.innerWidth,
            tableScrollable: wrap.scrollWidth > wrap.clientWidth,
            wrapWithin: wrapRect.left >= modal.left - 1 && wrapRect.right <= modal.right + 1,
            modalWithin: modal.left >= -1 && modal.right <= window.innerWidth + 1,
          };
        }"""
    )
    if (
        many_mobile["count"] != 30
        or many_mobile["minHeight"] < 16
        or many_mobile["scrollHeight"] <= many_mobile["clientHeight"]
        or many_mobile["overflow"] > 1
        or not many_mobile["tableScrollable"]
        or not many_mobile["wrapWithin"]
        or not many_mobile["modalWithin"]
    ):
        raise AssertionError(f"390 多域名待迁移预览异常: {many_mobile}")
    moved_page.screenshot(
        path=os.path.join(shots, "zones_moved_many_390.png")
    )
    moved_modal.get_by_role("button", name="取消", exact=True).click()
    moved_page.wait_for_selector(
        ".moved-removal-modal", state="detached", timeout=5_000
    )
    deadline = time.time() + 5
    while "zr-0003" not in moved_state["cancels"] and time.time() < deadline:
        time.sleep(0.05)
    if "zr-0003" not in moved_state["cancels"]:
        raise AssertionError("关闭等待确认的弹窗未取消待迁移任务")
    moved_page.close()

    timer.mark('当前账号范围：默认选中当前账号，仅扫描该账号，预览后可通过“更换范围”返回范围选择。')
    # 当前账号范围：默认选中当前账号，仅扫描该账号，预览后可通过“更换范围”返回范围选择。
    scope_page = browser.new_page(viewport={"width": 1440, "height": 1000})
    scope_page.on(
        "pageerror",
        lambda exc: errors.append(f"moved scope pageerror: {exc}"),
    )
    scope_page.route("**/api/v1/**", api)
    scope_page.goto(f"{base}/zones", wait_until="domcontentloaded")
    scope_page.wait_for_selector("[data-zones-page]", timeout=10_000)
    pick_account(scope_page, "t1")
    ctx.select_account_scope(scope_page, "t1")
    scope_page.wait_for_function(
        "document.querySelector('[data-account-scope]')?.getAttribute('data-account-scope-value') === 't1'",
        timeout=5_000,
    )
    open_zones_tool(scope_page, "[data-moved-removal-trigger]")
    scope_page.wait_for_selector(".moved-removal-modal", timeout=10_000)
    scope_page.wait_for_selector(".moved-removal-scope", timeout=10_000)
    scope_modal = scope_page.locator(".moved-removal-modal")
    if not scope_modal.locator(
        'input[name="moved-removal-scope"][value="account"]'
    ).is_checked():
        raise AssertionError("已选账号时默认范围应为当前账号")
    if "当前账号：t1" not in scope_modal.inner_text():
        raise AssertionError("当前账号范围未展示账号名")
    scope_modal.get_by_role(
        "button", name="扫描待迁移域名", exact=True
    ).click()
    scope_page.wait_for_selector("[data-moved-scan]", timeout=10_000)
    scope_page.wait_for_function(
        "sessionStorage.getItem('cf-moved-removal-task') === 'zr-0004'",
        timeout=10_000,
    )
    if (
        moved_state["tasks"]["zr-0004"]["scope"] != "account"
        or moved_state["tasks"]["zr-0004"]["account"] != "t1"
        or moved_state["tasks"]["zr-0004"]["accounts_total"] != 1
    ):
        raise AssertionError(
            f"当前账号扫描任务参数异常: {moved_state['tasks']['zr-0004']}"
        )
    scope_page.wait_for_selector(
        '[data-moved-found-account="t1"]', timeout=10_000
    )
    if "正在扫描当前账号 t1 中的待迁移域名" not in scope_modal.inner_text():
        raise AssertionError("当前账号扫描进度未展示账号名")
    moved_state["tasks"]["zr-0004"]["_release_scan"] = True
    scope_page.wait_for_selector(
        '[data-moved-item="za1"]', timeout=10_000
    )
    scope_preview_text = scope_modal.inner_text()
    if (
        "当前账号 t1 · " not in scope_preview_text
        or "发现 2 个待迁移域名" not in scope_preview_text
        or scope_modal.locator('[data-moved-item="za2"]').count() != 1
        or scope_modal.locator('[data-moved-item="zb1"]').count() != 0
        or "账号扫描失败" in scope_preview_text
    ):
        raise AssertionError(
            f"当前账号预览内容异常: {scope_preview_text[:500]}"
        )
    scope_page.screenshot(
        path=os.path.join(shots, "zones_moved_account_scope_1440.png")
    )
    scope_modal.locator("[data-moved-change-scope]").click()
    scope_page.wait_for_selector(".moved-removal-scope", timeout=10_000)
    if not scope_modal.locator(
        'input[name="moved-removal-scope"][value="account"]'
    ).is_checked():
        raise AssertionError("更换范围后未保留当前账号选择")
    scope_modal.get_by_role("button", name="取消", exact=True).click()
    scope_page.wait_for_selector(
        ".moved-removal-modal", state="detached", timeout=5_000
    )
    deadline = time.time() + 5
    while "zr-0004" not in moved_state["cancels"] and time.time() < deadline:
        time.sleep(0.05)
    if "zr-0004" not in moved_state["cancels"]:
        raise AssertionError("更换范围未取消等待确认的待迁移任务")
    scope_page.close()
