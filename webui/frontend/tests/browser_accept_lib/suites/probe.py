# -*- coding: utf-8 -*-
"""网站拨测：方案 A 站点清单、详情覆盖、出口配置、轮次记录、重试与响应式。"""

from __future__ import annotations

import copy
import csv
import json
import os
import time
from datetime import datetime, timedelta, timezone

from ..page_helpers import click_site_row_action, open_site_row_actions
from .probe_quick import run_site_quick_actions_checks


def run(ctx) -> None:
    api = ctx.api
    assert_table_baseline = ctx.assert_table_baseline
    base = ctx.base
    browser = ctx.browser
    errors = ctx.errors
    expected_resource_errors = ctx.expected_resource_errors
    held_routes = ctx.held_routes
    hold_paths = ctx.hold_paths
    release_held = ctx.release_held
    shots = ctx.shots
    site_probe_state = ctx.site_probe_state
    timer = ctx.timer
    wait_for_animations = ctx.wait_for_animations
    wait_for_layout = ctx.wait_for_layout

    timer.mark("网站拨测：页签、空态、添加与批量导入、详情覆盖、出口配置与设置。")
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

    def new_probe_page(width: int, height: int = 1000):
        page = browser.new_page(viewport={"width": width, "height": height})
        page.on(
            "pageerror",
            lambda exc: probe_errors.append(
                f"site probe {width}px pageerror: {exc}"
            ),
        )
        page.route("**/api/v1/**", api)
        return page

    def probe_more_selector(page) -> str:
        width = (page.viewport_size or {}).get("width", 1440)
        return "dialog.toolbar-sheet" if width <= 800 else ".toolbar-more-popover"

    def open_probe_more(page):
        panel = page.locator(probe_more_selector(page))
        page.locator(".site-probe-toolbar [data-toolbar-more-trigger]").click()
        panel.wait_for(state="visible", timeout=5_000)
        return panel

    def wait_probe_more_closed(page, panel) -> None:
        panel.wait_for(state="detached", timeout=5_000)

    def probe_card_labels(page, host: str) -> list[str]:
        return [
            text.strip()
            for text in page.locator(
                f'[data-site-card="{host}"] .zones-card-fields dt'
            ).all_inner_texts()
        ]

    def assert_probe_toolbar_single_row(page, width: int) -> str:
        metrics = page.evaluate(
            """() => {
              const toolbar = document.querySelector('.site-probe-toolbar');
              if (!toolbar) return { error: 'missing-toolbar' };
              const box = toolbar.getBoundingClientRect();
              const children = [...toolbar.children]
                .filter((el) => {
                  const style = getComputedStyle(el);
                  const rect = el.getBoundingClientRect();
                  return style.display !== 'none' && rect.width > 0 && rect.height > 0;
                })
                .map((el) => {
                  const rect = el.getBoundingClientRect();
                  return {
                    tag: el.tagName,
                    cls: String(el.className),
                    left: rect.left,
                    right: rect.right,
                    top: rect.top,
                    bottom: rect.bottom,
                  };
                });
              return {
                tier: toolbar.getAttribute('data-toolbar-tier') || '',
                overflow: document.documentElement.scrollWidth - window.innerWidth,
                toolbarLeft: box.left,
                toolbarRight: box.right,
                toolbarWidth: box.width,
                toolbarHeight: box.height,
                children,
                wrap: getComputedStyle(toolbar).flexWrap,
              };
            }"""
        )
        if metrics.get("error"):
            raise AssertionError(f"{width} 站点工具栏异常: {metrics}")
        if metrics["wrap"] != "nowrap" or metrics["toolbarHeight"] > 60:
            raise AssertionError(f"{width} 站点工具栏未保持单行: {metrics}")
        if metrics["overflow"] > 1:
            raise AssertionError(f"{width} 站点清单页面横向溢出 {metrics['overflow']}px")
        for child in metrics["children"]:
            if (
                child["right"] > metrics["toolbarRight"] + 1
                or child["left"] < metrics["toolbarLeft"] - 1
            ):
                raise AssertionError(f"{width} 站点工具栏子项越界: {child} / {metrics}")
        return metrics["tier"]

    def assert_table_toolbar_polish(
        selector: str,
        label: str,
        *,
        expected_search_label: str,
        expect_result_count: bool = False,
    ) -> dict:
        info = probe_page.evaluate(
            """(selector) => {
              const toolbar = document.querySelector(selector);
              if (!toolbar) return { error: `missing ${selector}` };
              const visible = (el) => {
                if (!el) return false;
                const rect = el.getBoundingClientRect();
                const style = getComputedStyle(el);
                return rect.width > 0 && rect.height > 0
                  && style.display !== "none" && style.visibility !== "hidden";
              };
              const controls = [];
              const addControl = (name, el) => {
                if (!visible(el)) return;
                const rect = el.getBoundingClientRect();
                controls.push({
                  name,
                  height: Math.round(rect.height * 10) / 10,
                  centerY: Math.round((rect.top + rect.height / 2) * 10) / 10,
                });
              };
              addControl("search", toolbar.querySelector(".zones-search-input"));
              addControl("run-search", toolbar.querySelector(".site-probe-run-search .zones-search-input"));
              addControl("only-issues", toolbar.querySelector(".site-probe-only-issues"));
              addControl("view-switch", toolbar.querySelector(".site-probe-view-switch"));
              addControl("run-filter", toolbar.querySelector(".site-probe-run-filter select"));
              const actionEls = new Set([
                ...toolbar.querySelectorAll(".site-probe-toolbar-actions .button"),
                ...toolbar.querySelectorAll(".zones-toolbar-action"),
                ...toolbar.querySelectorAll(".toolbar-more-trigger"),
                ...toolbar.querySelectorAll(".filter-trigger"),
                ...toolbar.querySelectorAll(":scope > .button"),
              ]);
              actionEls.forEach((el, index) => {
                addControl(`action-${index}:${(el.textContent || "").trim()}`, el);
              });
              const firstVisible = (selectors) => {
                for (const item of selectors) {
                  const el = toolbar.querySelector(item);
                  if (visible(el)) return el;
                }
                return null;
              };
              const fontTargets = {
                searchInput: firstVisible([".zones-search-input input", ".site-probe-run-search input"]),
                checkbox: firstVisible([".site-probe-only-issues"]),
                viewSwitch: firstVisible([".site-probe-view-switch .view-switch-btn"]),
                actionButton: firstVisible([
                  ".site-probe-toolbar-actions .button",
                  ".zones-toolbar-action",
                  ".toolbar-more-trigger",
                  ":scope > .button",
                ]),
                filterTrigger: firstVisible([".filter-trigger"]),
                runFilter: firstVisible([".site-probe-run-filter select"]),
                resultCount: firstVisible([".site-probe-run-filter-count"]),
              };
              const fontSizes = {};
              for (const [key, el] of Object.entries(fontTargets)) {
                if (el) fontSizes[key] = parseFloat(getComputedStyle(el).fontSize);
              }
              const count = toolbar.querySelector(".zones-count");
              const resultCount = toolbar.querySelector(".site-probe-run-filter-count");
              return {
                visibleLabels: [...toolbar.querySelectorAll(".field-label")]
                  .filter(visible)
                  .map((el) => el.textContent.trim()),
                countText: count ? count.textContent.trim() : null,
                searchLabel: toolbar.querySelector(
                  ".zones-search .sr-only, .site-probe-run-search .sr-only"
                )?.textContent?.trim() || "",
                toolbarHeight: Math.round(toolbar.getBoundingClientRect().height * 10) / 10,
                controls,
                fontSizes,
                resultCountText: resultCount ? resultCount.textContent.trim() : null,
              };
            }""",
            selector,
        )
        if info.get("error"):
            raise AssertionError(f"{label}异常: {info}")
        if info["visibleLabels"]:
            raise AssertionError(f"{label}不应再显示字段标签行: {info['visibleLabels']}")
        if info["countText"] is not None:
            raise AssertionError(f"{label}不应重复显示工具栏计数: {info['countText']}")
        if info["searchLabel"] != expected_search_label:
            raise AssertionError(
                f"{label}搜索框可访问标签异常: {info['searchLabel']!r} != {expected_search_label!r}"
            )
        controls = info["controls"]
        if len(controls) < 2:
            raise AssertionError(f"{label}可见控件不足: {controls}")
        bad_heights = [
            item for item in controls if abs(item["height"] - 32) > 1.5
        ]
        if bad_heights:
            raise AssertionError(f"{label}控件高度未统一为 32px: {bad_heights}")
        centers = [item["centerY"] for item in controls]
        if max(centers) - min(centers) > 1.5:
            raise AssertionError(f"{label}控件未垂直居中: {controls}")
        bad_fonts = {
            key: size for key, size in info["fontSizes"].items() if abs(size - 12) > 0.1
        }
        if bad_fonts:
            raise AssertionError(f"{label}控件字号未统一为 12px: {bad_fonts}")
        if info["toolbarHeight"] > 60:
            raise AssertionError(f"{label}高度异常: {info['toolbarHeight']}")
        if expect_result_count:
            text = info["resultCountText"]
            if not text or "显示 " not in text or "/" not in text or "项" not in text:
                raise AssertionError(f"{label}缺少结果数: {text!r}")
        elif info["resultCountText"] is not None:
            raise AssertionError(
                f"{label}不应重复显示工具栏结果数: {info['resultCountText']}"
            )
        return info

    def assert_run_detail_table_baseline(
        dialog, *, label: str = "轮次详情逐项表"
    ) -> dict:
        assert_table_baseline(
            probe_page, ".site-probe-run-detail-modal .site-probe-run-items-table"
        )
        info = probe_page.evaluate(
            """() => {
              const table = document.querySelector(
                '.site-probe-run-detail-modal .site-probe-run-items-table'
              );
              if (!table) return { error: 'missing-table' };
              const headers = [...table.querySelectorAll('thead th')];
              const dataHeaders = headers.filter((th) => th.querySelector('.th-sort'));
              const labels = dataHeaders.map(
                (th) => th.querySelector('.th-label')?.textContent?.trim() || ''
              );
              const sortStates = Object.fromEntries(
                dataHeaders.map((th) => [
                  th.querySelector('.th-label')?.textContent?.trim() || '',
                  th.getAttribute('aria-sort'),
                ])
              );
              const missingTitle = dataHeaders
                .filter((th) => {
                  const labelEl = th.querySelector('.th-label');
                  return !labelEl || labelEl.getAttribute('title') !== labelEl.textContent?.trim();
                })
                .map((th) => th.textContent?.trim() || '');
              const resizers = [...table.querySelectorAll('thead .col-resizer')];
              const dataCols = [...table.querySelectorAll('colgroup col[data-column-key]')];
              const allCols = [...table.querySelectorAll('colgroup col')];
              const headerOverflow = [];
              headers.forEach((th, index) => {
                const res = th.querySelector('.col-resizer');
                if (!res) return;
                const resBox = res.getBoundingClientRect();
                const thBox = th.getBoundingClientRect();
                const sort = th.querySelector('.th-sort');
                const labelEl = th.querySelector('.th-label');
                if (
                  resBox.right > thBox.right + 1
                  || resBox.bottom > thBox.bottom + 1
                  || resBox.top < thBox.top - 1
                ) {
                  headerOverflow.push({ index, reason: 'resizer-bounds' });
                }
                if (sort && resBox.left + 0.5 < sort.getBoundingClientRect().right) {
                  headerOverflow.push({
                    index,
                    reason: 'sort-resizer-overlap',
                    sortRight: sort.getBoundingClientRect().right,
                    resizerLeft: resBox.left,
                  });
                }
                if (labelEl && resBox.left + 0.5 < labelEl.getBoundingClientRect().right) {
                  headerOverflow.push({
                    index,
                    reason: 'label-resizer-overlap',
                    labelRight: labelEl.getBoundingClientRect().right,
                    resizerLeft: resBox.left,
                  });
                }
              });
              const cellOverflow = [];
              table.querySelectorAll('tbody td').forEach((td, index) => {
                if (
                  td.classList.contains('check-cell')
                  || td.classList.contains('filler-cell')
                ) {
                  return;
                }
                const box = td.getBoundingClientRect();
                td.querySelectorAll('*').forEach((child) => {
                  const childBox = child.getBoundingClientRect();
                  if (
                    childBox.left < box.left - 1
                    || childBox.right > box.right + 1
                    || childBox.top < box.top - 1
                    || childBox.bottom > box.bottom + 1
                  ) {
                    cellOverflow.push({
                      index,
                      reason: 'child-bounds',
                      tag: child.tagName,
                      className: String(child.className || ''),
                    });
                  }
                });
                if (td.scrollWidth > td.clientWidth + 1) {
                  const hasTitle = Boolean(td.getAttribute('title'))
                    || Boolean(td.querySelector('[title]'));
                  if (!hasTitle) {
                    cellOverflow.push({
                      index,
                      reason: 'truncated-without-title',
                      text: (td.textContent || '').trim().slice(0, 60),
                    });
                  }
                }
              });
              return {
                labels,
                sortStates,
                missingTitle,
                resizerCount: resizers.length,
                dataColCount: dataCols.length,
                colCount: allCols.length,
                leadingColStyle: (allCols[0]?.getAttribute('style') || '').replace(/\\s+/g, ''),
                hasActionHead: Boolean(table.querySelector('thead .sticky-action')),
                caption: table.querySelector('caption')?.textContent?.trim() || '',
                headerOverflow,
                cellOverflow,
              };
            }"""
        )
        if info.get("error"):
            raise AssertionError(f"{label}基线检查失败: {info}")
        expected_labels = [
            "序号",
            "站点",
            "状态",
            "结论与原因",
            "耗时",
            "生效出口 / 方式 / 判定标准",
        ]
        if info["labels"] != expected_labels:
            raise AssertionError(f"{label}表头列异常: {info['labels']}")
        expected_sorts = {
            "序号": "ascending",
            "站点": "none",
            "状态": "none",
            "结论与原因": "none",
            "耗时": "none",
            "生效出口 / 方式 / 判定标准": "none",
        }
        if info["sortStates"] != expected_sorts:
            raise AssertionError(f"{label}默认排序/anchor 状态异常: {info['sortStates']}")
        if info["missingTitle"]:
            raise AssertionError(f"{label}表头缺少完整 title: {info['missingTitle']}")
        if info["resizerCount"] != 6 or info["dataColCount"] != 6 or info["colCount"] != 8:
            raise AssertionError(
                f"{label}共享列组/把手数量异常: {info['resizerCount']}/{info['dataColCount']}/{info['colCount']}"
            )
        if "44px" not in info["leadingColStyle"]:
            raise AssertionError(f"{label}选择列宽异常: {info['leadingColStyle']}")
        if info["hasActionHead"]:
            raise AssertionError(f"{label}不应渲染操作列表头")
        if (
            "原始顺序" not in info["caption"]
            or "排序" not in info["caption"]
            or "列宽" not in info["caption"]
        ):
            raise AssertionError(f"{label} caption 未说明排序/列宽/原始序号: {info['caption']}")
        if info["headerOverflow"]:
            raise AssertionError(f"{label}表头文案与把手重叠/越界: {info['headerOverflow']}")
        if info["cellOverflow"]:
            raise AssertionError(f"{label}单元格内容越界或缺完整值入口: {info['cellOverflow'][:6]}")
        return info

    def wait_run_detail_host_order(expected: list[str]) -> None:
        probe_page.wait_for_function(
            """(expected) => {
              const rows = [...document.querySelectorAll(
                '.site-probe-run-detail-modal .site-probe-run-items-table tbody tr[data-run-item]'
              )];
              return JSON.stringify(
                rows.map((row) => row.getAttribute('data-run-item'))
              ) === JSON.stringify(expected);
            }""",
            arg=expected,
            timeout=5_000,
        )

    def run_detail_host_order() -> list[str]:
        return probe_page.evaluate(
            """() => [...document.querySelectorAll(
              '.site-probe-run-detail-modal .site-probe-run-items-table tbody tr[data-run-item]'
            )].map((row) => row.getAttribute('data-run-item'))"""
        )

    def run_detail_aria_sort() -> dict[str, str]:
        return probe_page.evaluate(
            """() => Object.fromEntries(
              [...document.querySelectorAll(
                '.site-probe-run-detail-modal .site-probe-run-items-table thead th'
              )]
                .filter((th) => th.querySelector('.th-label'))
                .map((th) => [
                  th.querySelector('.th-label').textContent.trim(),
                  th.getAttribute('aria-sort'),
                ])
            )"""
        )

    site_probe_state["items"].clear()
    site_probe_state["histories"].clear()
    site_probe_state["runs"].clear()
    site_probe_state["active_run_id"] = None
    site_probe_state["active_single_run_ids"].clear()
    site_probe_state["latest_run"] = None
    site_probe_state["seq"] = 0
    site_probe_state["run_seq"] = 0
    site_probe_state["run_scenario"] = "normal"
    site_probe_state["run_polls"] = 0
    site_probe_state["stale_runs"].clear()
    site_probe_state["settings"] = {
        "schedule_enabled": False,
        "schedule_interval_minutes": 60,
        "egress_mode": "direct",
        "doh_provider": "cloudflare",
        "probe_mode": "minimal",
        "probe_concurrency": 32,
        "single_probe_concurrency": 4,
        "updated_at": "2026-12-24T00:00:00.000+00:00",
    }
    site_probe_state["proxies"] = []
    site_probe_state["proxy_seq"] = 0
    site_probe_state["discover_fail_remaining"] = 0
    site_probe_state["schedule_fail_remaining"] = 0
    site_probe_state["next_run_at_override"] = None
    site_probe_state["analytics_runs"].clear()
    site_probe_state["analytics_failures"].clear()
    site_probe_state["requests"].clear()
    site_probe_state["runs_list_fail_remaining"] = 0

    def probe_run_summaries() -> list[dict]:
        summaries: list[dict] = []
        for entry in site_probe_state["runs"].values():
            snapshot = entry["snapshot"]
            if snapshot["status"] not in {"done", "cancelled", "failed", "interrupted"}:
                continue
            summaries.append(
                {
                    "run_id": snapshot["run_id"],
                    "trigger": snapshot["trigger"],
                    "status": snapshot["status"],
                    "scope": snapshot["scope"],
                    "lane": snapshot.get("lane", "batch"),
                    "egress_mode": snapshot["egress_mode"],
                    "egress_override": snapshot.get("egress_override", "inherit"),
                    "retry_of": snapshot.get("retry_of", ""),
                    "doh_provider": snapshot["doh_provider"],
                    "probe_mode": snapshot["probe_mode"],
                    "ok_standard": snapshot.get("ok_standard", "any_http"),
                    "concurrency": snapshot.get("concurrency", 32),
                    "total": snapshot["total"],
                    "counts": dict(snapshot["counts"]),
                    "retryable_count": int(snapshot.get("retryable_count", 0)),
                    "started_at": snapshot["started_at"],
                    "finished_at": snapshot["finished_at"],
                    "elapsed_ms": snapshot["elapsed_ms"],
                    "error": snapshot.get("error", ""),
                }
            )
        summaries.sort(
            key=lambda item: (item["started_at"], item["run_id"]),
            reverse=True,
        )
        return summaries

    probe_run_count_fields = {
        "ok",
        "suspected_suspended",
        "dns_error",
        "web_unreachable",
        "http_status_error",
        "probe_error",
    }
    probe_run_enum_orders = {
        "trigger": {"scheduled": 0, "manual": 1},
        "status": {
            "done": 0,
            "cancelled": 1,
            "interrupted": 2,
            "failed": 3,
        },
        "scope": {"all": 0, "selected": 1, "hosts": 2},
        "egress_mode": {"direct": 0, "proxy": 1},
        "egress_override": {"inherit": 0, "direct": 1, "proxy": 2},
        "probe_mode": {"minimal": 0, "head": 1, "standard": 2},
        "ok_standard": {"any_http": 0, "http_200": 1},
        "doh_provider": {"cloudflare": 0, "google": 1},
    }

    def probe_run_sort_value(item: dict, field: str):
        if field in probe_run_count_fields:
            return int((item.get("counts") or {}).get(field, 0))
        if field in {"total", "concurrency", "elapsed_ms", "retryable_count"}:
            return int(item.get(field) or 0)
        enum_order = probe_run_enum_orders.get(field)
        if enum_order is not None:
            value = str(item.get(field) or "")
            return enum_order.get(value, len(enum_order))
        return str(item.get(field) or "")

    def sorted_probe_run_ids(sort_field: str, order: str) -> list[str]:
        summaries = probe_run_summaries()
        if sort_field == "started_at":
            if order == "asc":
                summaries.sort(
                    key=lambda item: (item["started_at"], item["run_id"])
                )
        else:
            summaries.sort(
                key=lambda item: probe_run_sort_value(item, sort_field),
                reverse=order == "desc",
            )
        return [item["run_id"] for item in summaries[:20]]

    def probe_runs_payload() -> dict:
        summaries = probe_run_summaries()
        return {
            "items": summaries[:20],
            "total": len(summaries),
            "limit": 20,
            "offset": 0,
        }

    probe_page.goto(f"{base}/probes", wait_until="domcontentloaded")
    probe_page.wait_for_selector("[data-site-probes-page]", timeout=10_000)
    for tab in ("站点清单", "拨测记录", "历史分析", "出口配置"):
        if not probe_page.get_by_role("tab", name=tab).count():
            raise AssertionError(f"缺少拨测页签: {tab}")
    probe_tab_names = [
        text.strip()
        for text in probe_page.locator("[data-site-probe-tab]").all_inner_texts()
    ]
    if probe_tab_names != ["站点清单", "拨测记录", "历史分析", "出口配置"]:
        raise AssertionError(f"拨测页签顺序异常: {probe_tab_names}")
    if not probe_page.get_by_text("还没有拨测站点", exact=True).is_visible():
        raise AssertionError("网站拨测空态文案缺失")
    if not probe_page.locator(
        '.sidebar .nav-link[aria-current="page"]', has_text="网站拨测"
    ).count():
        raise AssertionError("侧栏网站拨测未高亮")
    probe_page.screenshot(path=os.path.join(shots, "site_probes_empty_1440.png"))

    # 页签记忆：刷新/重开恢复、URL 深链、非法值回退与键盘切换
    timer.mark("页签记忆：刷新恢复、URL 查询参数、本地偏好与键盘切换。")

    def probe_tab_state() -> dict:
        return probe_page.evaluate(
            """() => ({
              path: window.location.pathname,
              search: window.location.search,
              stored: localStorage.getItem('cf-site-probes-tab'),
              selected: [...document.querySelectorAll('[data-site-probe-tab][aria-selected="true"]')].map((el) => el.getAttribute('data-site-probe-tab')),
            })"""
        )

    initial_probe_tab = probe_tab_state()
    if (
        initial_probe_tab["selected"] != ["sites"]
        or initial_probe_tab["search"] != ""
        or initial_probe_tab["stored"] is not None
    ):
        raise AssertionError(f"拨测默认页签状态异常: {initial_probe_tab}")
    if (
        probe_page.locator('[data-site-probe-tab="runs"]').get_attribute("tabindex")
        != "-1"
    ):
        raise AssertionError("非活动页签不应进入 Tab 顺序")

    probe_page.locator('[data-site-probe-tab="sites"]').focus()
    probe_page.keyboard.press("ArrowRight")
    probe_page.wait_for_selector(".site-probe-runs-panel", timeout=10_000)
    probe_page.wait_for_function(
        "() => window.location.search === '?tab=runs'"
        " && localStorage.getItem('cf-site-probes-tab') === 'runs'"
        " && document.activeElement?.id === 'site-probe-tab-runs'",
        timeout=5_000,
    )
    keyboard_runs = probe_tab_state()
    if keyboard_runs["selected"] != ["runs"] or keyboard_runs["path"] != "/probes":
        raise AssertionError(f"方向键切换拨测页签异常: {keyboard_runs}")
    probe_page.keyboard.press("ArrowRight")
    probe_page.wait_for_selector("[data-site-probe-analytics]", timeout=10_000)
    probe_page.wait_for_function(
        "() => window.location.search === '?tab=analytics'"
        " && localStorage.getItem('cf-site-probes-tab') === 'analytics'"
        " && document.activeElement?.id === 'site-probe-tab-analytics'",
        timeout=5_000,
    )
    keyboard_analytics = probe_tab_state()
    if (
        keyboard_analytics["selected"] != ["analytics"]
        or keyboard_analytics["path"] != "/probes"
    ):
        raise AssertionError(f"方向键切换历史分析页签异常: {keyboard_analytics}")
    probe_page.keyboard.press("End")
    probe_page.wait_for_selector(".site-probe-egress-panel", timeout=10_000)
    probe_page.wait_for_function(
        "() => window.location.search === '?tab=egress'"
        " && localStorage.getItem('cf-site-probes-tab') === 'egress'"
        " && document.activeElement?.id === 'site-probe-tab-egress'",
        timeout=5_000,
    )
    probe_page.keyboard.press("Home")
    probe_page.wait_for_selector(".site-probe-overview", timeout=10_000)
    probe_page.wait_for_function(
        "() => window.location.search === ''"
        " && localStorage.getItem('cf-site-probes-tab') === 'sites'"
        " && document.activeElement?.id === 'site-probe-tab-sites'",
        timeout=5_000,
    )

    # 刷新后保持当前页签（拨测记录 / 出口配置）
    probe_page.locator('[data-site-probe-tab="runs"]').click()
    probe_page.wait_for_selector(".site-probe-runs-panel", timeout=10_000)
    probe_page.reload(wait_until="domcontentloaded")
    probe_page.wait_for_selector(".site-probe-runs-panel", timeout=10_000)
    reloaded_runs = probe_tab_state()
    if reloaded_runs["selected"] != ["runs"] or reloaded_runs["search"] != "?tab=runs":
        raise AssertionError(f"刷新后未保持拨测记录页签: {reloaded_runs}")

    probe_page.locator('[data-site-probe-tab="egress"]').click()
    probe_page.wait_for_selector(".site-probe-egress-panel", timeout=10_000)
    probe_page.reload(wait_until="domcontentloaded")
    probe_page.wait_for_selector(".site-probe-egress-panel", timeout=10_000)
    reloaded_egress = probe_tab_state()
    if (
        reloaded_egress["selected"] != ["egress"]
        or reloaded_egress["search"] != "?tab=egress"
    ):
        raise AssertionError(f"刷新后未保持出口配置页签: {reloaded_egress}")

    # 裸 /probes 重入恢复上次页签并规范化 URL
    probe_page.goto(f"{base}/probes", wait_until="domcontentloaded")
    probe_page.wait_for_selector(".site-probe-egress-panel", timeout=10_000)
    probe_page.wait_for_function(
        "() => window.location.search === '?tab=egress'",
        timeout=5_000,
    )

    # 深链直接进入指定页签并写入记住的偏好
    probe_page.evaluate("localStorage.removeItem('cf-site-probes-tab')")
    probe_page.goto(f"{base}/probes?tab=runs", wait_until="domcontentloaded")
    probe_page.wait_for_selector(".site-probe-runs-panel", timeout=10_000)
    deep_link_tab = probe_tab_state()
    if (
        deep_link_tab["selected"] != ["runs"]
        or deep_link_tab["search"] != "?tab=runs"
        or deep_link_tab["stored"] != "runs"
    ):
        raise AssertionError(f"拨测页签深链恢复异常: {deep_link_tab}")

    # 非法查询参数回退到已记住页签并清理参数
    probe_page.goto(f"{base}/probes?tab=unknown", wait_until="domcontentloaded")
    probe_page.wait_for_selector(".site-probe-runs-panel", timeout=10_000)
    probe_page.wait_for_function(
        "() => window.location.search === '?tab=runs'",
        timeout=5_000,
    )
    # 无偏好且非法参数时回退默认站点清单
    probe_page.evaluate("localStorage.removeItem('cf-site-probes-tab')")
    probe_page.goto(f"{base}/probes?tab=unknown", wait_until="domcontentloaded")
    probe_page.wait_for_selector(".site-probe-overview", timeout=10_000)
    probe_page.wait_for_function(
        "() => window.location.search === ''"
        " && localStorage.getItem('cf-site-probes-tab') === null",
        timeout=5_000,
    )
    final_probe_tab = probe_tab_state()
    if final_probe_tab["selected"] != ["sites"]:
        raise AssertionError(f"无偏好非法页签参数未回退站点清单: {final_probe_tab}")

    # 单条添加 + 400 错误提示
    probe_page.locator("[data-site-probe-add-trigger]").click()
    probe_page.wait_for_selector(".site-probe-add-modal", timeout=10_000)
    add_modal = probe_page.locator(".site-probe-add-modal")
    add_modal.locator("#site-probe-host").fill("Example.COM")
    add_modal.locator("#site-probe-note").fill("主站")
    add_modal.get_by_role("button", name="添加站点", exact=True).click()
    probe_page.wait_for_selector(".site-probe-add-modal", state="detached", timeout=5_000)
    probe_page.wait_for_selector('[data-site-row="example.com"]', timeout=5_000)
    example_row = probe_page.locator('[data-site-row="example.com"]')
    if "主站" not in example_row.inner_text() or "手动" not in example_row.inner_text():
        raise AssertionError(f"新增站点行内容异常: {example_row.inner_text()}")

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
    probe_page.wait_for_selector(".site-probe-add-modal", state="detached", timeout=5_000)

    # 批量导入（粘贴 + CSV 文件）
    probe_page.locator("[data-site-probe-add-trigger]").click()
    probe_page.wait_for_selector(".site-probe-add-modal", timeout=10_000)
    add_modal = probe_page.locator(".site-probe-add-modal")
    add_modal.get_by_role("tab", name="批量导入").click()
    add_modal.locator("#site-probe-bulk-content").fill(
        "example.com\nshop.example.net\ndown.example.org\ndns.example.org\n"
        "probe.example.org\nbad host\n"
    )
    add_modal.get_by_role("button", name="开始导入", exact=True).click()
    add_modal.locator("[data-site-probe-import-result]").wait_for(timeout=5_000)
    import_text = add_modal.locator("[data-site-probe-import-result]").inner_text()
    if "新增 4" not in import_text or "已存在 1" not in import_text or "无效 1" not in import_text:
        raise AssertionError(f"批量导入统计异常: {import_text}")
    if "bad host" not in import_text:
        raise AssertionError("批量导入未展示无效条目")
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
    probe_page.wait_for_selector(".site-probe-add-modal", state="detached", timeout=5_000)
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 6", timeout=10_000
    )
    if probe_page.locator(".site-probe-metric.is-ok strong").inner_text() != "0":
        raise AssertionError("初始正常计数应为 0")
    if probe_page.locator(".site-probe-metric.is-issues strong").inner_text() != "0":
        raise AssertionError("初始需要关注计数应为 0")
    if (
        probe_page.locator("[data-site-probe-metric]").count() != 10
        or probe_page.locator("[data-site-probe-summary]").count() != 0
        or probe_page.locator(".site-probe-summary-counts").count() != 0
        or probe_page.locator(
            ".site-probe-verdict-chips, [data-verdict-chip]"
        ).count() != 0
        or probe_page.locator("[data-site-probe-run-all]").inner_text().strip()
        != "立即拨测全部启用"
    ):
        raise AssertionError("拨测概览应由 10 张 KPI 卡唯一展示计数并移除独立状态按钮行")
    filter_cards = probe_page.locator("button[data-site-probe-metric]").evaluate_all(
        "(els) => els.map((el) => [el.getAttribute('data-site-probe-metric'), el.getAttribute('aria-pressed')])"
    )
    expected_filter_cards = {
        "total",
        "issues",
        "untested",
        "ok",
        "suspected_suspended",
        "dns_error",
        "web_unreachable",
        "http_status_error",
        "probe_error",
    }
    if (
        {key for key, _ in filter_cards} != expected_filter_cards
        or any(pressed not in {"true", "false"} for _, pressed in filter_cards)
        or probe_page.locator('[data-site-probe-metric="enabled"]').evaluate(
            "(el) => el.tagName"
        )
        != "DIV"
    ):
        raise AssertionError(f"KPI 可筛选卡片集合或已启用只读状态异常: {filter_cards}")
    metric_tops = probe_page.locator("[data-site-probe-metric]").evaluate_all(
        "(els) => [...new Set(els.map((el) => Math.round(el.getBoundingClientRect().top)))]"
    )
    if len(metric_tops) != 1:
        raise AssertionError(f"1440 下 10 张 KPI 卡应单行展示: {metric_tops}")
    if probe_page.locator(
        '.site-probe-metric.is-http-status-error span'
    ).inner_text().strip() != "HTTP 状态异常":
        raise AssertionError("HTTP 状态异常 KPI 卡片文案异常")
    kpi_head = probe_page.locator("[data-site-probe-kpi-head]")
    kpi_head_text = " ".join(kpi_head.inner_text().split()) if kpi_head.count() == 1 else ""
    if (
        kpi_head.count() != 1
        or "站点最近结论" not in kpi_head_text
        or "本轮未完成站点沿用上次结论" not in kpi_head_text
    ):
        raise AssertionError(f"KPI 最近结论口径标注异常: {kpi_head_text!r}")
    schedule_card = probe_page.locator("[data-site-probe-schedule]")
    run_all_button = probe_page.locator("[data-site-probe-run-all]")
    if schedule_card.count() != 1 or run_all_button.count() != 1:
        raise AssertionError("概览缺少自动拨测卡片或立即拨测按钮")
    if schedule_card.locator("[data-site-probe-run-all]").count() != 1:
        raise AssertionError("立即拨测按钮应位于自动拨测卡片内（每 x 分钟旁）")
    if schedule_card.get_attribute("data-schedule-enabled") != "false":
        raise AssertionError("自动拨测默认应关闭")
    if probe_page.locator("[data-site-probe-schedule-switch]").is_checked():
        raise AssertionError("概览自动拨测开关默认应未勾选")
    if probe_page.locator("[data-site-probe-schedule-state]").inner_text().strip() != "已关闭":
        raise AssertionError("自动拨测状态胶囊默认应为已关闭")
    schedule_text = schedule_card.inner_text()
    if (
        "自动拨测" not in schedule_text
        or "每 60 分钟" not in schedule_text
        or "尚未拨测" not in schedule_text
        or "未开启" not in schedule_text
        or "开启后立即到期" not in schedule_text
    ):
        raise AssertionError(f"关闭态自动拨测卡片文案异常: {schedule_text}")
    if probe_page.locator("[data-site-probe-countdown]").count() != 0:
        raise AssertionError("关闭自动拨测时不应渲染倒计时")
    schedule_geometry = probe_page.evaluate(
        """() => {
          const pick = (selector) => {
            const el = document.querySelector(selector);
            if (!el) return null;
            const box = el.getBoundingClientRect();
            return { x: box.x, y: box.y, w: box.width, h: box.height, right: box.right, bottom: box.bottom, centerY: box.y + box.height / 2 };
          };
          return {
            overview: pick('.site-probe-overview'),
            card: pick('[data-site-probe-schedule]'),
            runAll: pick('[data-site-probe-run-all]'),
            interval: pick('.site-probe-schedule-interval'),
          };
        }"""
    )
    overview_box = schedule_geometry["overview"]
    card_box = schedule_geometry["card"]
    run_all_box = schedule_geometry["runAll"]
    interval_box = schedule_geometry["interval"]
    if (
        not overview_box
        or not card_box
        or not run_all_box
        or not interval_box
        or card_box["x"] - overview_box["x"] > 26
        or overview_box["right"] - card_box["right"] > 26
        or run_all_box["x"] < card_box["x"]
        or run_all_box["right"] > card_box["right"]
        or interval_box["right"] > run_all_box["x"] + 1
        or run_all_box["x"] - interval_box["right"] > 16
        or abs(interval_box["centerY"] - run_all_box["centerY"]) > 3
    ):
        raise AssertionError(f"1440 概览第一行左右布局失衡: {schedule_geometry}")
    if (
        probe_page.locator(".site-probe-table .row-quick-trigger svg").count() == 0
        or probe_page.locator(
            ".site-probe-table tbody .site-probe-actions"
        ).count()
        != 0
    ):
        raise AssertionError("站点行操作应收敛为单个 ⋯ 按钮且保留图标")
    assert_table_toolbar_polish(
        ".site-probe-toolbar",
        "站点清单工具栏",
        expected_search_label="搜索站点",
    )
    if "共 6 条" not in probe_page.locator(".site-probe-footer").inner_text():
        raise AssertionError(
            f"站点清单表尾应承担结果计数: {probe_page.locator('.site-probe-footer').inner_text()}"
        )
    probe_page.screenshot(path=os.path.join(shots, "site_probes_table_1440.png"))

    run_site_quick_actions_checks(ctx, new_probe_page)

    # 搜索、KPI 卡片结论筛选、生效筛选条、条件筛选与列宽/显示选项
    probe_page.get_by_label("搜索站点").fill("shop")
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 1"
        " && !!document.querySelector('[data-site-row=\"shop.example.net\"]')",
        timeout=5_000,
    )
    probe_bar = probe_page.locator(".site-probes-panel [data-active-filter-bar]")
    if (
        "搜索：shop" not in probe_bar.inner_text()
        or "筛选后 1 / 全部 6 个站点" not in probe_bar.inner_text()
        or "筛选前 6 条" not in probe_page.locator(".site-probe-footer").inner_text()
    ):
        raise AssertionError(f"搜索生效筛选条或表尾筛选前计数异常: {probe_bar.inner_text()}")
    probe_bar.get_by_role("button", name="移除筛选：搜索 shop", exact=True).click()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 6"
        " && document.querySelector('.site-probes-panel [data-active-filter-bar]') === null",
        timeout=5_000,
    )
    probe_page.locator('[data-site-probe-metric="untested"]').click()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 6"
        " && document.querySelector('[data-site-probe-metric=\"untested\"]')?.getAttribute('aria-pressed') === 'true'",
        timeout=5_000,
    )
    if (
        "结论 等于 未拨测" not in probe_bar.inner_text()
        or "筛选后 6 / 全部 6 个站点" not in probe_bar.inner_text()
        or probe_page.locator('[data-site-probe-metric="total"]').get_attribute(
            "aria-pressed"
        )
        != "false"
    ):
        raise AssertionError(f"结论卡片筛选回显异常: {probe_bar.inner_text()}")
    probe_bar.get_by_role(
        "button", name="移除筛选：结论 等于 未拨测", exact=True
    ).click()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 6"
        " && document.querySelector('[data-site-probe-metric=\"total\"]')?.getAttribute('aria-pressed') === 'true'"
        " && document.querySelector('.site-probes-panel [data-active-filter-bar]') === null",
        timeout=5_000,
    )
    probe_page.get_by_label("搜索站点").fill("no-such-probe-host")
    probe_page.wait_for_selector(".site-probes-panel .empty-state", timeout=5_000)
    probe_empty = probe_page.locator(".site-probes-panel .empty-state")
    if "清除全部筛选" not in probe_empty.inner_text():
        raise AssertionError("筛选空态缺少清除全部筛选按钮")
    probe_empty.get_by_role("button", name="清除全部筛选", exact=True).click()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 6"
        " && document.querySelector('.site-probes-panel [data-active-filter-bar]') === null"
        " && document.querySelector('input[aria-label=\"搜索站点\"]')?.value === ''",
        timeout=5_000,
    )

    probe_condition_trigger = probe_page.locator(".site-probe-toolbar .filter-trigger")
    probe_condition_trigger.click()
    probe_condition_panel = probe_page.locator(".popover-panel.filter-conditions-panel")
    probe_condition_panel.wait_for(state="visible", timeout=5_000)
    probe_condition_panel.get_by_label("第 1 条筛选值").fill("shop")
    probe_condition_panel.get_by_role("button", name="应用筛选", exact=True).click()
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
        "document.querySelectorAll('[data-site-row]').length === 6", timeout=5_000
    )

    # 选择作用域：菜单键盘、筛选保留、摘要筛选内外计数、反选本页与卡片本页全选。
    probe_scope_trigger = probe_page.locator(
        ".site-probe-toolbar [data-selection-scope-trigger]"
    )
    if (
        probe_scope_trigger.get_attribute("aria-haspopup") != "menu"
        or probe_scope_trigger.get_attribute("aria-expanded") != "false"
    ):
        raise AssertionError("拨测选择范围触发按钮可访问属性异常")
    probe_scope_trigger.click()
    probe_scope_menu = probe_page.locator(".selection-scope-popover")
    probe_scope_menu.wait_for(state="visible", timeout=5_000)
    wait_for_animations(probe_page, ".selection-scope-popover")
    probe_page.screenshot(
        path=os.path.join(shots, "probe_selection_scope_1440.png")
    )
    if probe_scope_menu.get_attribute("role") != "menu":
        raise AssertionError("拨测选择范围菜单 role 异常")
    if probe_scope_trigger.get_attribute("aria-expanded") != "true":
        raise AssertionError("拨测选择范围菜单展开态未同步")
    if (
        probe_scope_trigger.get_attribute("aria-controls")
        != probe_scope_menu.get_attribute("id")
    ):
        raise AssertionError("拨测选择范围 aria-controls 未关联菜单")
    probe_scope_text = probe_scope_menu.inner_text()
    if (
        "全选当前筛选结果（6）" not in probe_scope_text
        or "当前筛选内已选 0 条，新增选中 6 条" not in probe_scope_text
        or "反选本页（6）" not in probe_scope_text
        or "当前页已选 0 条，将选中全部 6 条" not in probe_scope_text
        or "反选当前筛选结果（6）" not in probe_scope_text
        or "当前筛选内已选 0 条，将选中全部 6 条" not in probe_scope_text
        or "全部反选（6）" not in probe_scope_text
        or "扣除已选 0 条，选中其余 6 条" not in probe_scope_text
        or "仅选当前筛选结果" in probe_scope_text
    ):
        raise AssertionError(f"拨测选择范围菜单条目异常: {probe_scope_text}")
    probe_scope_keys = [
        probe_scope_menu.locator("[data-selection-scope-action]")
        .nth(index)
        .get_attribute("data-selection-scope-action")
        for index in range(probe_scope_menu.locator("[data-selection-scope-action]").count())
    ]
    if probe_scope_keys != [
        "toggle-filtered",
        "invert-page",
        "invert-filtered",
        "invert-all-filtered",
    ]:
        raise AssertionError(f"拨测选择范围菜单顺序异常: {probe_scope_keys}")
    probe_page.wait_for_function(
        "document.activeElement?.getAttribute('data-selection-scope-action') === 'toggle-filtered'",
        timeout=2_000,
    )
    probe_page.keyboard.press("End")
    probe_page.wait_for_function(
        "document.activeElement?.getAttribute('data-selection-scope-action') === 'invert-all-filtered'",
        timeout=2_000,
    )
    probe_page.keyboard.press("Home")
    probe_page.keyboard.press("Enter")
    probe_scope_menu.wait_for(state="detached", timeout=5_000)
    if not probe_page.evaluate(
        "document.activeElement?.hasAttribute('data-selection-scope-trigger')"
    ):
        raise AssertionError("拨测选择范围菜单执行后未回焦触发按钮")
    probe_bulk = probe_page.locator(".site-probe-bulk-bar")
    probe_bulk.wait_for(timeout=5_000)
    if "已选 6 个站点" not in probe_bulk.inner_text():
        raise AssertionError(f"拨测全选当前筛选结果计数异常: {probe_bulk.inner_text()}")
    probe_bulk.get_by_role("button", name="清除选择", exact=True).click()
    probe_bulk.wait_for(state="detached", timeout=5_000)

    probe_page.locator('input[aria-label="选择 example.com"]').check()
    probe_bulk.wait_for(timeout=5_000)
    probe_page.get_by_label("搜索站点").fill("shop")
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 1",
        timeout=5_000,
    )
    probe_bulk_text = probe_bulk.inner_text()
    if (
        "已选 1 个站点" not in probe_bulk_text
        or "（当前筛选内 0 · 筛选外 1）" not in probe_bulk_text
        or "反选当前页（1）" not in probe_bulk_text
    ):
        raise AssertionError(f"拨测筛选保留选择摘要异常: {probe_bulk_text}")
    probe_page.screenshot(
        path=os.path.join(shots, "probe_selection_bulk_filtered_1440.png")
    )
    probe_scope_trigger.click()
    probe_scope_menu = probe_page.locator(".selection-scope-popover")
    probe_scope_menu.wait_for(state="visible", timeout=5_000)
    probe_scope_menu.locator(
        '[data-selection-scope-action="only-filtered"]'
    ).click()
    probe_scope_menu.wait_for(state="detached", timeout=5_000)
    if "（当前筛选内 1 · 筛选外 0）" not in probe_bulk.inner_text():
        raise AssertionError("拨测仅选当前筛选结果后摘要异常")
    probe_page.get_by_label("搜索站点").fill("")
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 6",
        timeout=5_000,
    )
    probe_bulk.locator("[data-site-probe-invert-page]").click()
    if "已选 5 个站点" not in probe_bulk.inner_text():
        raise AssertionError(f"拨测反选本页计数异常: {probe_bulk.inner_text()}")
    probe_bulk.get_by_role("button", name="清除选择", exact=True).click()
    probe_bulk.wait_for(state="detached", timeout=5_000)

    probe_page.get_by_role("button", name="卡片视图", exact=True).click()
    probe_page.wait_for_selector(".site-probe-cards .zone-card", timeout=5_000)
    card_more = open_probe_more(probe_page)
    card_select_page = card_more.locator("[data-site-probe-card-select-page]")
    if "选择本页全部 6 个站点" not in card_select_page.inner_text():
        raise AssertionError("拨测卡片本页全选入口文案异常")
    card_select_page.click()
    wait_probe_more_closed(probe_page, card_more)
    probe_bulk.wait_for(timeout=5_000)
    if "已选 6 个站点" not in probe_bulk.inner_text():
        raise AssertionError("拨测卡片本页全选未生效")
    card_more = open_probe_more(probe_page)
    card_select_page = card_more.locator("[data-site-probe-card-select-page]")
    if "取消本页已选 6 个站点" not in card_select_page.inner_text():
        raise AssertionError("拨测卡片本页取消文案异常")
    card_select_page.click()
    wait_probe_more_closed(probe_page, card_more)
    probe_bulk.wait_for(state="detached", timeout=5_000)
    probe_page.get_by_role("button", name="表格视图", exact=True).click()
    probe_page.wait_for_selector('[data-site-row="example.com"]', timeout=5_000)

    probe_page.locator('.col-resizer[data-column="host"]').focus()
    probe_page.keyboard.press("ArrowRight")
    wait_for_layout(probe_page)
    stored_widths = probe_page.evaluate(
        "JSON.parse(localStorage.getItem('cf-site-probes-cols') || '{}')"
    )
    if (stored_widths.get("widths") or {}).get("host", 0) < 186:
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
            if (r.right > b.right + 1 || r.bottom > b.bottom + 1) bad.push(`resizer:${index}`);
          });
          document.querySelectorAll('.site-probe-table tbody td').forEach((td, index) => {
            const box = td.getBoundingClientRect();
            const children = td.querySelectorAll('.site-probe-host-cell, .site-probe-verdict-cell, .site-probe-failure-cell, .site-probe-value, .site-probe-state-tag, .row-quick-trigger');
            children.forEach((child) => {
              const r = child.getBoundingClientRect();
              if (r.right > box.right + 1) bad.push(`cell:${index}`);
            });
            td.querySelectorAll('.row-quick-trigger').forEach((btn) => {
              if (btn.scrollWidth > btn.clientWidth + 1) bad.push(`btn:${btn.textContent.trim()}`);
            });
          });
          return bad;
        }"""
    )
    if layout_issues:
        raise AssertionError(f"拨测表格单元格越界: {layout_issues[:6]}")
    assert_table_baseline(probe_page, ".site-probe-table")

    probe_display_trigger = probe_page.locator(".site-probe-toolbar [data-table-display-trigger]")
    probe_display_trigger.click()
    probe_panel = probe_page.locator(".popover-panel.display-panel")
    probe_panel.wait_for(state="visible", timeout=5_000)
    if [
        text.strip() for text in probe_panel.locator('[role="tab"]').all_inner_texts()
    ] != ["显示列", "列顺序", "列宽"]:
        raise AssertionError("拨测表显示选项页签异常")
    egress_header = probe_page.locator(
        ".site-probe-table thead th .th-label", has_text="生效出口"
    )
    if egress_header.count() != 1:
        raise AssertionError("缺少生效出口列")
    if probe_page.locator(
        ".site-probe-table thead th .th-label", has_text="判定标准"
    ).count() != 1:
        raise AssertionError("缺少判定标准列")
    home_checkbox = probe_panel.locator(".display-item", has_text="首页").locator(
        "input[type=checkbox]"
    )
    home_checkbox.uncheck()
    probe_page.wait_for_function(
        "() => !Array.from(document.querySelectorAll('.site-probe-table thead th .th-label')).some((el) => el.textContent?.includes('首页'))",
        timeout=5_000,
    )
    if json.loads(probe_page.evaluate("localStorage.getItem('cf-site-probes-cols')"))["columns"].get("home") is not False:
        raise AssertionError("拨测表列隐藏未持久化")
    home_checkbox.check()
    probe_page.wait_for_function(
        "() => Array.from(document.querySelectorAll('.site-probe-table thead th .th-label')).some((el) => el.textContent?.includes('首页'))",
        timeout=5_000,
    )
    probe_panel.get_by_role("tab", name="列宽", exact=True).click()
    probe_default_store = json.loads(
        probe_page.evaluate("localStorage.getItem('cf-site-probes-cols')")
    )
    probe_default_widths = probe_default_store["widths"]
    probe_fit_all = probe_panel.locator("[data-display-fit-all]")
    probe_fit_reason = probe_panel.locator(
        '[data-display-fit-column="reason"]'
    )
    if probe_fit_all.is_disabled() or probe_fit_reason.is_disabled():
        raise AssertionError("拨测表表格视图下最适合列宽入口不应禁用")
    probe_fit_reason.click()
    wait_for_layout(probe_page)
    probe_fitted_reason = json.loads(
        probe_page.evaluate("localStorage.getItem('cf-site-probes-cols')")
    )["widths"]["reason"]
    probe_reason_header = probe_page.locator(
        '.site-probe-table thead th[data-column-key="reason"]'
    )
    if (
        round(probe_reason_header.bounding_box()["width"]) != probe_fitted_reason
        or not (120 <= probe_fitted_reason <= 360)
        or f"{probe_fitted_reason}px"
        not in probe_panel.locator('[data-display-width-key="reason"]').inner_text()
        or "已按当前页内容将“原因”列宽设为"
        not in probe_panel.locator('[role="status"]').inner_text()
    ):
        raise AssertionError(
            f"拨测表单列最适合列宽结果异常: {probe_fitted_reason}"
        )
    probe_panel.get_by_role("button", name="恢复默认列宽", exact=True).click()
    wait_for_layout(probe_page)
    if (
        abs(probe_reason_header.bounding_box()["width"] - 160) > 1
        or not probe_panel.get_by_role(
            "button", name="恢复默认列宽", exact=True
        ).is_disabled()
    ):
        raise AssertionError("拨测表恢复默认列宽后原因列未回到默认 160")
    probe_fit_all.click()
    wait_for_layout(probe_page)
    probe_all_store = json.loads(
        probe_page.evaluate("localStorage.getItem('cf-site-probes-cols')")
    )["widths"]
    probe_visible_headers = probe_page.locator(
        ".site-probe-table thead th[data-column-key]"
    ).evaluate_all(
        "(els) => Object.fromEntries(els.map((el) => [el.dataset.columnKey, Math.round(el.getBoundingClientRect().width)]))"
    )
    if (
        probe_all_store["reason"] != probe_fitted_reason
        or probe_all_store == probe_default_widths
        or any(
            probe_all_store.get(key) != width
            for key, width in probe_visible_headers.items()
        )
        or f"已按当前页内容自适应 {len(probe_visible_headers)} 个可见列"
        not in probe_panel.locator('[role="status"]').inner_text()
    ):
        raise AssertionError(
            f"拨测表全部自适应结果异常: store={probe_all_store}, rendered={probe_visible_headers}"
        )
    probe_panel.get_by_role("button", name="恢复默认列宽", exact=True).click()
    wait_for_layout(probe_page)
    probe_panel.get_by_role("tab", name="列顺序", exact=True).click()
    probe_panel.get_by_role("button", name="下移站点", exact=True).click()
    probe_order_keys = probe_page.locator(
        ".site-probe-table thead th[data-column-key]"
    ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
    if probe_order_keys[:2] != ["verdict", "host"]:
        raise AssertionError(f"拨测表列顺序调整异常: {probe_order_keys}")
    probe_panel.get_by_role("button", name="恢复默认列顺序", exact=True).click()
    wait_for_layout(probe_page)
    probe_panel.get_by_role("button", name="完成", exact=True).click()
    probe_panel.wait_for(state="detached", timeout=5_000)

    # 旧列偏好迁移：新增的独立列插入到语义锚点之后，已有列顺序与宽度保留
    probe_page.evaluate(
        """() => localStorage.setItem('cf-site-probes-cols', JSON.stringify({
          columns: { dns: true },
          columnOrder: ['host', 'verdict', 'dns', 'robots', 'home', 'elapsed', 'egress', 'failures'],
          widths: { host: 204 },
        }))"""
    )
    probe_page.reload(wait_until="domcontentloaded")
    probe_page.wait_for_selector('[data-site-row="example.com"]', timeout=10_000)
    migrated_order = probe_page.locator(
        ".site-probe-table thead th[data-column-key]"
    ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
    expected_migrated_order = [
        "host",
        "verdict",
        "reason",
        "last_checked",
        "dns",
        "robots",
        "home",
        "elapsed",
        "egress",
        "mode",
        "standard",
        "failures",
        "enabled",
        "source",
        "note",
    ]
    if migrated_order != expected_migrated_order:
        raise AssertionError(f"旧列偏好迁移顺序异常: {migrated_order}")
    migrated_widths = probe_page.evaluate(
        "JSON.parse(localStorage.getItem('cf-site-probes-cols') || '{}').widths"
    )
    if migrated_widths.get("host") != 204:
        raise AssertionError(f"旧列偏好宽度未保留: {migrated_widths}")
    probe_page.evaluate("localStorage.removeItem('cf-site-probes-cols')")
    probe_page.reload(wait_until="domcontentloaded")
    probe_page.wait_for_selector('[data-site-row="example.com"]', timeout=10_000)

    # 表格 / 卡片手动切换（持久化）、卡片简洁/详细密度与列偏好
    timer.mark("站点清单：卡片密度、单行工具栏与摘要抽屉。")
    probe_page.evaluate("localStorage.removeItem('cf-site-probes-card-display-mode')")
    probe_page.get_by_role("button", name="卡片视图", exact=True).click()
    probe_page.wait_for_selector(".site-probe-cards .zone-card", timeout=5_000)
    if probe_page.locator(".site-probe-table-wrap").count() != 0:
        raise AssertionError("卡片视图不应挂载表格 DOM")
    probe_card_grid = probe_page.locator(".zones-card-grid.site-probe-cards")
    if probe_card_grid.get_attribute("data-card-display-mode") != "compact":
        raise AssertionError("卡片默认应为简洁模式")
    example_card = probe_page.locator('[data-site-card="example.com"]')
    if example_card.get_attribute("data-display-mode") != "compact":
        raise AssertionError("卡片缺少简洁显示模式标记")
    if probe_card_labels(probe_page, "example.com") != ["原因", "最近拨测"]:
        raise AssertionError(
            f"简洁卡片摘要字段异常: {probe_card_labels(probe_page, 'example.com')}"
        )
    compact_text = example_card.inner_text()
    if (
        "未拨测" not in compact_text
        or "原因" not in compact_text
        or "最近拨测" not in compact_text
        or "来源" in compact_text
        or "备注" in compact_text
        or "原始状态" in compact_text
    ):
        raise AssertionError(f"简洁卡片字段拆分或状态异常: {compact_text[:300]}")
    if (
        example_card.locator(".zone-card-expand").count() != 1
        or not example_card.locator(".zone-card-expand").is_visible()
    ):
        raise AssertionError("简洁卡片缺少“更多字段与操作”入口")
    card_x_positions = probe_page.locator("[data-site-card]").evaluate_all(
        "(els) => [...new Set(els.map((el) => Math.round(el.getBoundingClientRect().left)))]"
    )
    if len(card_x_positions) < 2:
        raise AssertionError(f"1440 卡片视图应多列网格: {card_x_positions}")
    probe_page.screenshot(path=os.path.join(shots, "site_probes_cards_1440.png"))

    probe_more = open_probe_more(probe_page)
    section_labels = [
        text.strip()
        for text in probe_more.locator(".toolbar-sheet-section-label").all_inner_texts()
    ]
    if "排序" not in section_labels or "卡片显示" not in section_labels:
        raise AssertionError(f"卡片视图更多操作缺少排序/卡片显示分区: {section_labels}")
    if "列表视图" in section_labels:
        raise AssertionError("宽档行内视图切换不应在更多操作重复")
    card_display = probe_more.locator('[aria-label="卡片显示模式"]')
    if (
        card_display.get_by_role("button", name="简洁", exact=True).get_attribute(
            "aria-pressed"
        )
        != "true"
    ):
        raise AssertionError("卡片显示分区默认未选中简洁")
    card_display.get_by_role("button", name="详细", exact=True).click()
    wait_probe_more_closed(probe_page, probe_more)
    probe_page.wait_for_function(
        "document.activeElement?.hasAttribute('data-toolbar-more-trigger') === true",
        timeout=5_000,
    )
    if probe_page.evaluate("localStorage.getItem('cf-site-probes-card-display-mode')") != "detailed":
        raise AssertionError("卡片详细密度未持久化")
    if example_card.get_attribute("data-display-mode") != "detailed":
        raise AssertionError("卡片未切换到详细密度")
    expected_detailed_labels = [
        "拨测状态",
        "原因",
        "最近拨测",
        "耗时",
        "DNS 解析",
        "探测路径",
        "首页（可选）",
        "生效出口",
        "探测方式",
        "判定标准",
        "连续异常",
        "自动拨测",
        "来源",
        "备注",
        "原始状态",
    ]
    if probe_card_labels(probe_page, "example.com") != expected_detailed_labels:
        raise AssertionError(
            f"详细卡片字段顺序异常: {probe_card_labels(probe_page, 'example.com')}"
        )
    detailed_text = example_card.inner_text()
    if "来源" not in detailed_text or "备注" not in detailed_text or "untested" not in detailed_text:
        raise AssertionError(f"详细卡片缺少全部业务字段或原始状态: {detailed_text[:300]}")
    if example_card.locator(".zone-card-expand").count() != 0:
        raise AssertionError("详细卡片不应显示展开入口")

    probe_display_trigger = probe_page.locator(".site-probe-toolbar [data-table-display-trigger]")
    probe_display_trigger.click()
    probe_panel = probe_page.locator(".popover-panel.display-panel")
    probe_panel.wait_for(state="visible", timeout=5_000)
    for label in ("原因", "来源"):
        probe_panel.locator(".display-item", has_text=label).locator(
            "input[type=checkbox]"
        ).uncheck()
    probe_panel.get_by_role("button", name="完成", exact=True).click()
    probe_panel.wait_for(state="detached", timeout=5_000)
    if probe_card_labels(probe_page, "example.com") != expected_detailed_labels:
        raise AssertionError("详细卡片不应受显示选项列显隐影响")
    probe_more = open_probe_more(probe_page)
    probe_more.locator('[aria-label="卡片显示模式"]').get_by_role(
        "button", name="简洁", exact=True
    ).click()
    wait_probe_more_closed(probe_page, probe_more)
    if probe_page.evaluate("localStorage.getItem('cf-site-probes-card-display-mode')") != "compact":
        raise AssertionError("卡片简洁密度未持久化")
    if probe_card_labels(probe_page, "example.com") != ["最近拨测"]:
        raise AssertionError(
            f"简洁卡片未遵循显示选项列显隐: {probe_card_labels(probe_page, 'example.com')}"
        )
    probe_display_trigger.click()
    probe_panel = probe_page.locator(".popover-panel.display-panel")
    probe_panel.wait_for(state="visible", timeout=5_000)
    for label in ("原因", "来源"):
        probe_panel.locator(".display-item", has_text=label).locator(
            "input[type=checkbox]"
        ).check()
    probe_panel.get_by_role("button", name="完成", exact=True).click()
    probe_panel.wait_for(state="detached", timeout=5_000)
    if probe_card_labels(probe_page, "example.com") != ["原因", "最近拨测"]:
        raise AssertionError("恢复列显隐后简洁卡片摘要字段未恢复")

    # 摘要抽屉由简洁卡“更多字段与操作”打开（宽屏非模态覆盖层），再切回表格。
    example_card.locator(".zone-card-expand").click()
    probe_drawer = probe_page.locator(".side-summary-drawer")
    probe_drawer.wait_for(state="visible", timeout=5_000)
    wait_for_animations(probe_page, ".side-summary-drawer")
    if probe_drawer.locator("h2").inner_text().strip() != "example.com":
        raise AssertionError("简洁卡更多字段入口未打开站点摘要")
    probe_page.keyboard.press("Escape")
    probe_drawer.wait_for(state="detached", timeout=5_000)
    wait_for_layout(probe_page)
    if not probe_page.evaluate(
        "document.activeElement?.classList.contains('zone-card-expand') && document.activeElement?.closest('[data-site-card]')?.getAttribute('data-site-card') === 'example.com'"
    ):
        raise AssertionError("摘要 Esc 关闭后未回焦卡片展开按钮")
    probe_page.get_by_role("button", name="表格视图", exact=True).click()
    probe_page.wait_for_selector(".site-probe-table-wrap", timeout=5_000)
    probe_page.wait_for_selector('[data-site-row="example.com"]', timeout=5_000)

    # 表格宽屏摘要抽屉：形态、字段顺序/隐藏列、动作、切换不重挂载与两级交接。
    layout_before = probe_page.evaluate(
        """() => ({
          main: document.querySelector('.main')?.getBoundingClientRect().width || 0,
          bodyClass: document.body.className,
        })"""
    )
    probe_page.locator('[data-site-row="example.com"] td').nth(1).click()
    probe_drawer = probe_page.locator(".side-summary-drawer")
    probe_drawer.wait_for(state="visible", timeout=5_000)
    wait_for_animations(probe_page, ".side-summary-drawer")
    drawer_metrics = probe_page.evaluate(
        """() => {
          const drawer = document.querySelector('.side-summary-drawer');
          if (!drawer) return { error: 'missing-drawer' };
          const style = getComputedStyle(drawer);
          const box = drawer.getBoundingClientRect();
          const active = document.activeElement;
          return {
            role: drawer.getAttribute('role'),
            modal: drawer.getAttribute('aria-modal'),
            kind: drawer.getAttribute('data-summary-kind'),
            site: drawer.getAttribute('data-site-summary-site'),
            presentation: drawer.getAttribute('data-presentation'),
            position: style.position,
            top: box.top,
            right: document.documentElement.clientWidth - box.right,
            width: box.width,
            boxShadow: style.boxShadow,
            borderLeftWidth: style.borderLeftWidth,
            overflowX: document.documentElement.scrollWidth - window.innerWidth,
            activeInside: Boolean(active && drawer.contains(active)),
            mainWidth: document.querySelector('.main').getBoundingClientRect().width,
            bodyClass: document.body.className,
            backdropCount: document.querySelectorAll('.modal-backdrop').length,
          };
        }"""
    )
    if drawer_metrics.get("error"):
        raise AssertionError(f"站点摘要抽屉未挂载: {drawer_metrics}")
    if (
        drawer_metrics["role"] != "dialog"
        or drawer_metrics["modal"] != "false"
        or drawer_metrics["kind"] != "site"
        or drawer_metrics["site"] != "example.com"
        or drawer_metrics["presentation"] != "overlay"
        or drawer_metrics["position"] != "fixed"
        or abs(drawer_metrics["top"] - 56) > 1
        or drawer_metrics["right"] < -1
        or drawer_metrics["right"] > 16
        or not (300 <= drawer_metrics["width"] <= 360)
        or drawer_metrics["boxShadow"] == "none"
        or drawer_metrics["borderLeftWidth"] != "1px"
        or drawer_metrics["activeInside"]
        or abs(drawer_metrics["mainWidth"] - layout_before["main"]) > 1
        or drawer_metrics["bodyClass"] != layout_before["bodyClass"]
        or drawer_metrics["backdropCount"] != 0
        or drawer_metrics["overflowX"] > 1
    ):
        raise AssertionError(f"宽屏站点摘要抽屉形态异常: {drawer_metrics}")
    if probe_drawer.locator("h2").inner_text().strip() != "example.com":
        raise AssertionError("摘要标题应为主机名")
    if "未拨测" not in probe_drawer.locator(".side-summary-badges").inner_text():
        raise AssertionError("摘要顶部缺少状态徽标")
    expected_summary_keys = [
        "reason",
        "last_checked",
        "elapsed",
        "dns",
        "robots",
        "home",
        "egress",
        "mode",
        "standard",
        "failures",
        "enabled",
        "source",
        "note",
    ]
    summary_keys = [
        probe_drawer.locator("[data-summary-field]").nth(index).get_attribute("data-summary-field")
        for index in range(probe_drawer.locator("[data-summary-field]").count())
    ]
    if summary_keys != expected_summary_keys:
        raise AssertionError(f"摘要字段未按可见列顺序生成: {summary_keys}")
    for key in ("detail", "run", "open-site", "remove"):
        if probe_drawer.locator(f'[data-summary-action="{key}"]').count() != 1:
            raise AssertionError(f"摘要缺少动作: {key}")
    detail_action = probe_drawer.locator('[data-summary-action="detail"]')
    open_action = probe_drawer.locator('[data-summary-action="open-site"]')
    remove_action = probe_drawer.locator('[data-summary-action="remove"]')
    if (
        "查看完整详情" not in detail_action.inner_text()
        or "primary" not in (detail_action.get_attribute("class") or "")
        or "立即拨测" not in probe_drawer.locator('[data-summary-action="run"]').inner_text()
        or open_action.get_attribute("href") != "https://example.com/"
        or open_action.get_attribute("target") != "_blank"
        or "noopener" not in (open_action.get_attribute("rel") or "")
        or "noreferrer" not in (open_action.get_attribute("rel") or "")
        or "danger-text" not in (remove_action.get_attribute("class") or "")
    ):
        raise AssertionError("摘要动作属性或文案异常")
    if probe_page.locator('[data-site-row="example.com"]').get_attribute("data-active") != "true":
        raise AssertionError("摘要打开后当前行缺少活动标识")
    active_marker = probe_page.evaluate(
        "getComputedStyle(document.querySelector('[data-site-row=\"example.com\"] td')).boxShadow"
    )
    if active_marker in {"", "none"}:
        raise AssertionError(f"摘要活动行缺少视觉强调: {active_marker!r}")
    probe_page.screenshot(path=os.path.join(shots, "site_probes_summary_drawer_1440.png"))
    probe_drawer.locator('[data-summary-field="reason"]').click()
    if probe_drawer.count() != 1:
        raise AssertionError("点击摘要内部不应关闭抽屉")

    # 切换另一行不重挂载；Esc 回焦当前行主机名按钮。
    probe_page.evaluate(
        "window.__probeSummaryNode = document.querySelector('.side-summary-drawer'); true"
    )
    probe_page.locator('[data-site-row="shop.example.net"] td').nth(1).click()
    probe_page.wait_for_function(
        "document.querySelector('.side-summary-drawer h2')?.textContent?.trim() === 'shop.example.net'",
        timeout=5_000,
    )
    if not probe_page.evaluate(
        "document.querySelector('.side-summary-drawer') === window.__probeSummaryNode"
    ):
        raise AssertionError("切换另一行不应重新挂载摘要抽屉")
    if probe_page.locator('[data-site-row="shop.example.net"]').get_attribute("data-active") != "true":
        raise AssertionError("切换摘要后新行缺少活动标识")
    if probe_page.locator('[data-site-row="example.com"]').get_attribute("data-active") is not None:
        raise AssertionError("切换摘要后旧行仍保留活动标识")
    probe_page.keyboard.press("Escape")
    probe_drawer.wait_for(state="detached", timeout=5_000)
    wait_for_layout(probe_page)
    if not probe_page.evaluate(
        "document.activeElement?.classList.contains('site-probe-host-button') && document.activeElement?.closest('[data-site-row]')?.getAttribute('data-site-row') === 'shop.example.net'"
    ):
        raise AssertionError("Esc 关闭摘要后未回焦当前行主机名按钮")

    # 宽屏点外关闭不抢焦点；点击勾选框与文本选择不触发摘要。
    probe_page.locator('[data-site-row="example.com"] .site-probe-host-button').click()
    probe_drawer.wait_for(state="visible", timeout=5_000)
    probe_search_input = probe_page.get_by_label("搜索站点", exact=True)
    probe_search_input.click()
    probe_drawer.wait_for(state="detached", timeout=5_000)
    if not probe_page.evaluate(
        "document.activeElement?.getAttribute('aria-label') === '搜索站点'"
    ):
        raise AssertionError("宽屏点外关闭摘要不应抢走搜索框焦点")
    probe_page.locator('[data-site-row="example.com"] .check-cell input').check()
    probe_page.wait_for_selector(".site-probe-bulk-bar", timeout=5_000)
    if probe_page.locator(".side-summary-drawer").count() != 0:
        raise AssertionError("点击勾选框不应触发摘要抽屉")
    probe_page.locator('[data-site-row="example.com"] .check-cell input').uncheck()
    probe_page.wait_for_selector(".site-probe-bulk-bar", state="detached", timeout=5_000)
    probe_page.evaluate(
        """() => {
          const el = document.querySelector('[data-site-row="example.com"] .site-probe-host-button');
          const range = document.createRange();
          range.selectNodeContents(el);
          const selection = window.getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
        }"""
    )
    probe_page.locator('[data-site-row="example.com"] td').nth(1).evaluate(
        "el => el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))"
    )
    probe_page.wait_for_timeout(80)
    if probe_page.locator(".side-summary-drawer").count() != 0:
        raise AssertionError("存在文本选区时点击行不应触发摘要抽屉")
    probe_page.evaluate("window.getSelection().removeAllRanges()")

    # 摘要字段遵循隐藏列：隐藏“备注”后摘要不出现该字段。
    probe_display_trigger.click()
    probe_panel = probe_page.locator(".popover-panel.display-panel")
    probe_panel.wait_for(state="visible", timeout=5_000)
    probe_panel.locator(".display-item", has_text="备注").locator(
        "input[type=checkbox]"
    ).uncheck()
    probe_panel.get_by_role("button", name="完成", exact=True).click()
    probe_panel.wait_for(state="detached", timeout=5_000)
    probe_page.locator('[data-site-row="example.com"] .site-probe-host-button').click()
    probe_drawer.wait_for(state="visible", timeout=5_000)
    if probe_drawer.locator('[data-summary-field="note"]').count() != 0:
        raise AssertionError("摘要不应展示被隐藏的列")
    probe_drawer.locator(".side-summary-close").click()
    probe_drawer.wait_for(state="detached", timeout=5_000)
    wait_for_layout(probe_page)
    probe_display_trigger.click()
    probe_panel = probe_page.locator(".popover-panel.display-panel")
    probe_panel.wait_for(state="visible", timeout=5_000)
    probe_panel.locator(".display-item", has_text="备注").locator(
        "input[type=checkbox]"
    ).check()
    probe_panel.get_by_role("button", name="完成", exact=True).click()
    probe_panel.wait_for(state="detached", timeout=5_000)

    # 两级交接：先退出摘要再打开完整详情，不叠层；关闭后回焦原触发元素。
    probe_page.locator('[data-site-row="example.com"] .site-probe-host-button').click()
    probe_drawer.wait_for(state="visible", timeout=5_000)
    probe_page.evaluate(
        """() => {
          window.__probeLayerOverlap = false;
          window.__probeLayerObserver?.disconnect();
          const check = () => {
            if (
              document.querySelector('.side-summary-drawer') &&
              document.querySelector('.site-probe-detail-modal')
            ) {
              window.__probeLayerOverlap = true;
            }
          };
          window.__probeLayerObserver = new MutationObserver(check);
          window.__probeLayerObserver.observe(document.body, {
            childList: true,
            subtree: true,
          });
          check();
        }"""
    )
    probe_drawer.locator('[data-summary-action="detail"]').click()
    probe_page.wait_for_selector(".site-probe-detail-modal", timeout=10_000)
    probe_drawer.wait_for(state="detached", timeout=5_000)
    if probe_page.evaluate("window.__probeLayerOverlap === true"):
        raise AssertionError("摘要与完整详情弹窗不应叠层挂载")
    detail_modal = probe_page.locator(".site-probe-detail-modal")
    if "生效测量条件" not in detail_modal.inner_text():
        raise AssertionError("摘要查看完整详情未打开站点详情弹窗")
    detail_modal.locator("header button[aria-label='关闭']").click()
    probe_page.wait_for_selector(".site-probe-detail-modal", state="detached", timeout=5_000)
    probe_page.wait_for_function(
        "document.activeElement?.classList.contains('site-probe-host-button') && document.activeElement?.closest('[data-site-row]')?.getAttribute('data-site-row') === 'example.com'",
        timeout=5_000,
    )

    # 摘要“移出清单”先退出摘要再打开确认弹窗；取消后回焦原触发元素。
    probe_page.locator('[data-site-row="example.com"] .site-probe-host-button').click()
    probe_drawer.wait_for(state="visible", timeout=5_000)
    probe_page.evaluate(
        """() => {
          window.__probeLayerOverlap = false;
          window.__probeLayerObserver?.disconnect();
          const check = () => {
            if (
              document.querySelector('.side-summary-drawer') &&
              document.querySelector('.site-probe-remove-modal')
            ) {
              window.__probeLayerOverlap = true;
            }
          };
          window.__probeLayerObserver = new MutationObserver(check);
          window.__probeLayerObserver.observe(document.body, {
            childList: true,
            subtree: true,
          });
          check();
        }"""
    )
    probe_drawer.locator('[data-summary-action="remove"]').click()
    remove_modal = probe_page.locator(".site-probe-remove-modal")
    remove_modal.wait_for(timeout=10_000)
    probe_drawer.wait_for(state="detached", timeout=5_000)
    if probe_page.evaluate("window.__probeLayerOverlap === true"):
        raise AssertionError("摘要与移除确认弹窗不应叠层挂载")
    remove_modal.get_by_role("button", name="取消", exact=True).click()
    probe_page.wait_for_selector(".site-probe-remove-modal", state="detached", timeout=5_000)
    probe_page.wait_for_function(
        "document.activeElement?.classList.contains('site-probe-host-button') && document.activeElement?.closest('[data-site-row]')?.getAttribute('data-site-row') === 'example.com'",
        timeout=5_000,
    )

    # 站点详情：阶段信息、单站覆盖、暂停与手动拨测入口
    click_site_row_action(probe_page, "example.com", "detail")
    probe_page.wait_for_selector(".site-probe-detail-modal", timeout=10_000)
    detail_modal = probe_page.locator(".site-probe-detail-modal")
    detail_text = detail_modal.inner_text()
    if "生效测量条件" not in detail_text or "Cloudflare DoH" not in detail_text:
        raise AssertionError("站点详情缺少测量条件")
    if "暂无拨测历史" not in detail_text:
        raise AssertionError("站点详情缺少空历史提示")
    open_link = detail_modal.locator("[data-site-probe-open-site]")
    if (
        open_link.get_attribute("href") != "https://example.com/"
        or open_link.get_attribute("target") != "_blank"
        or "noopener" not in (open_link.get_attribute("rel") or "")
        or "noreferrer" not in (open_link.get_attribute("rel") or "")
    ):
        raise AssertionError("站点详情缺少新标签打开网站外链")
    table_open_link = probe_page.locator(
        '.site-probe-table [data-site-probe-open-site="example.com"]'
    )
    if (
        table_open_link.get_attribute("href") != "https://example.com/"
        or table_open_link.get_attribute("target") != "_blank"
    ):
        raise AssertionError("站点清单缺少新标签打开网站外链")
    if (
        detail_modal.locator("#site-probe-detail-standard").input_value()
        != "inherit"
        or "判定标准：非 5xx HTTP 响应（宽泛）" not in detail_text
        or "结果判定标准：—" not in detail_text
    ):
        raise AssertionError("站点详情默认判定标准或测量条件展示异常")
    detail_modal.locator("#site-probe-detail-note").fill("=1+1 主站")
    detail_modal.locator("#site-probe-detail-mode").select_option("minimal")
    detail_modal.locator("#site-probe-detail-standard").select_option(
        "http_200"
    )
    detail_modal.locator("#site-probe-detail-path").fill("healthz")
    detail_modal.get_by_role("button", name="保存修改", exact=True).click()
    detail_modal.locator(".inline-warning").wait_for(timeout=5_000)
    if "探测路径必须以单个 / 开头" not in detail_modal.locator(".inline-warning").inner_text():
        raise AssertionError("站点探测路径缺少前端格式校验")
    example_site = next(
        item for item in site_probe_state["items"] if item["host"] == "example.com"
    )
    if example_site.get("probe_path_override"):
        raise AssertionError("非法探测路径不应保存")
    detail_modal.locator("#site-probe-detail-path").fill("/healthz")
    detail_modal.get_by_role("button", name="保存修改", exact=True).click()
    detail_modal.locator(".inline-success").wait_for(timeout=5_000)
    if (
        example_site["note"] != "=1+1 主站"
        or example_site["probe_mode_override"] != "minimal"
        or example_site["probe_path_override"] != "/healthz"
        or example_site["ok_standard_override"] != "http_200"
    ):
        raise AssertionError(f"单站设置未保存: {example_site}")
    detail_saved_text = detail_modal.inner_text()
    if (
        "判定标准：仅 HTTP 200（严格）" not in detail_saved_text
        or "仅 HTTP 200（严格）" not in detail_saved_text
    ):
        raise AssertionError("站点详情未回显判定标准覆盖")
    # 无启用代理时单站代理覆盖被拒绝
    detail_modal.locator("#site-probe-detail-egress").select_option("proxy")
    detail_modal.get_by_role("button", name="保存修改", exact=True).click()
    detail_modal.locator(".inline-warning").wait_for(timeout=5_000)
    if "没有启用的拨测代理" not in detail_modal.locator(".inline-warning").inner_text():
        raise AssertionError("单站代理覆盖缺少无代理提示")
    if example_site["egress_override"] != "inherit":
        raise AssertionError("无代理时单站代理覆盖不应保存")
    detail_modal.locator("header button[aria-label='关闭']").click()
    probe_page.wait_for_selector(".site-probe-detail-modal", state="detached", timeout=5_000)

    # 暂停 file.example.com（参与自动拨测），稍后验证仍可手动单站拨测
    click_site_row_action(probe_page, "file.example.com", "detail")
    probe_page.wait_for_selector(".site-probe-detail-modal", timeout=10_000)
    detail_modal = probe_page.locator(".site-probe-detail-modal")
    detail_modal.locator(".switch-row .switch").click()
    detail_modal.get_by_role("button", name="保存修改", exact=True).click()
    detail_modal.locator(".inline-success").wait_for(timeout=5_000)
    detail_modal.locator("header button[aria-label='关闭']").click()
    probe_page.wait_for_selector(".site-probe-detail-modal", state="detached", timeout=5_000)
    file_site = next(
        item for item in site_probe_state["items"] if item["host"] == "file.example.com"
    )
    if file_site["enabled"]:
        raise AssertionError("暂停参与自动拨测未保存")
    if "已暂停" not in probe_page.locator('[data-site-row="file.example.com"]').inner_text():
        raise AssertionError("暂停站点未显示暂停状态")

    # 出口配置：独立页签、发现/凭据脱敏/测试/校验/保存
    timer.mark("出口配置：发现/添加/测试/校验/保存。")
    probe_page.locator('[data-site-probe-tab="egress"]').click()
    probe_page.wait_for_selector(".site-probe-egress-panel", timeout=10_000)
    egress_panel = probe_page.locator(".site-probe-egress-panel")
    if "不混入 Cloudflare API" not in egress_panel.inner_text():
        raise AssertionError("出口配置未强调独立于 Cloudflare API")
    if egress_panel.locator("[data-site-probe-default-egress]").input_value() != "direct":
        raise AssertionError("默认出口默认应为直连")
    collapsed_box = egress_panel.locator("[data-site-probe-proxy-collapsed]")
    if not collapsed_box.is_visible() or "当前使用直连" not in collapsed_box.inner_text():
        raise AssertionError("直连且无单站覆盖时未折叠代理配置")
    probe_page.wait_for_function(
        """() => {
          const panel = document.querySelector('.site-probe-egress-panel');
          return panel && panel.innerText.includes('当前直连，不经过代理池');
        }""",
        timeout=8_000,
    )
    if "当前直连，不经过代理池" not in egress_panel.inner_text():
        raise AssertionError("直连时默认出口提示仍暗示启用代理")
    if egress_panel.locator("[data-site-probe-proxy-discover]").count() != 0:
        raise AssertionError("直连折叠状态不应渲染代理配置控件")
    egress_panel.locator("[data-site-probe-proxy-expand]").click()
    egress_panel.locator("[data-site-probe-proxy-section]").wait_for(timeout=5_000)
    egress_panel.locator("[data-site-probe-proxy-collapse]").click()
    collapsed_box.wait_for(timeout=5_000)
    if egress_panel.locator("[data-site-probe-proxy-section]").count() != 0:
        raise AssertionError("点击收起后代理配置未折叠")
    egress_panel.locator("[data-site-probe-default-egress]").select_option("proxy")
    egress_panel.locator("[data-site-probe-proxy-section]").wait_for(timeout=5_000)
    if egress_panel.locator("[data-site-probe-proxy-presets]").count() != 0:
        raise AssertionError("出口配置不应保留本地端口快捷按钮")
    if egress_panel.get_by_role("button", name="mihomo 7890", exact=True).count() != 0:
        raise AssertionError("出口配置不应显示本地端口快捷按钮")
    if "结果缓存在当前浏览器" not in egress_panel.inner_text():
        raise AssertionError("出口配置未说明发现结果缓存在浏览器")
    verify_toggle = egress_panel.locator("[data-site-probe-proxy-verify]")
    if verify_toggle.is_checked():
        raise AssertionError("发现时 DoH 验证开关默认应关闭")
    if not egress_panel.locator("[data-site-probe-egress-save] svg").count():
        raise AssertionError("保存出口配置按钮缺少图标")
    egress_panel.locator("[data-site-probe-egress-save]").click()
    save_warning = egress_panel.get_by_role("alert").filter(
        has_text="默认出口选择拨测代理池时至少需要一个启用的拨测代理"
    )
    save_warning.wait_for(timeout=5_000)
    if "至少需要一个启用的拨测代理" not in save_warning.inner_text():
        raise AssertionError("默认出口代理校验提示缺失")
    if site_probe_state["settings"]["egress_mode"] != "direct":
        raise AssertionError("无代理时默认出口不应保存")

    egress_panel.locator("[data-site-probe-proxy-discover]").click()
    egress_panel.locator("[data-site-probe-discovered]").wait_for(timeout=5_000)
    discovered_box = egress_panel.locator("[data-site-probe-discovered]")
    discovered_text = discovered_box.inner_text()
    if (
        "发现的本机代理" not in discovered_text
        or "发现 4 个本机候选（未验证可用性，按可用处理）" not in discovered_text
        or "更新时间：" not in discovered_text
        or "刚刚" not in discovered_text
        or "未验证（按可用处理）" not in discovered_text
        or "可用 18ms" in discovered_text
    ):
        raise AssertionError(f"本机代理默认发现摘要异常: {discovered_text}")
    if not any(
        method == "GET" and path == "/api/v1/site-probes/proxy/discover"
        for method, path, _payload in site_probe_state["requests"]
    ):
        raise AssertionError("未调用本机代理发现接口")
    verify_toggle.check()
    egress_panel.locator("[data-site-probe-proxy-discover]").click()
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-discovered]')?.textContent?.includes('已检查 6 个候选端口')",
        timeout=5_000,
    )
    discovered_box = egress_panel.locator("[data-site-probe-discovered]")
    discovered_text = discovered_box.inner_text()
    if (
        "跳过 2 个不可用或非 HTTP 端口" not in discovered_text
        or "更新时间：" not in discovered_text
        or "可用 18ms" not in discovered_text
    ):
        raise AssertionError(f"本机代理 DoH 验证摘要异常: {discovered_text}")
    if sum(
        1
        for method, path, _payload in site_probe_state["requests"]
        if method == "GET" and path == "/api/v1/site-probes/proxy/discover"
    ) < 2:
        raise AssertionError("未重新调用本机代理发现接口")

    # 发现结果缓存：刷新后恢复候选、验证开关与更新时间，不自动重扫。
    cached_discovery = probe_page.evaluate(
        "() => JSON.parse(localStorage.getItem('cf-site-probes-proxy-discovery') || 'null')"
    )
    if (
        not cached_discovery
        or len(cached_discovery.get("candidates") or []) != 4
        or not cached_discovery.get("verified")
        or not cached_discovery.get("verifyConnectivity")
        or not cached_discovery.get("checkedAt")
    ):
        raise AssertionError(f"发现结果未写入浏览器缓存: {cached_discovery}")
    discover_calls_before = sum(
        1
        for method, path, _payload in site_probe_state["requests"]
        if method == "GET" and path == "/api/v1/site-probes/proxy/discover"
    )
    probe_page.reload(wait_until="domcontentloaded")
    probe_page.wait_for_selector("[data-site-probes-page]", timeout=10_000)
    probe_page.locator('[data-site-probe-tab="egress"]').click()
    probe_page.wait_for_selector(".site-probe-egress-panel", timeout=10_000)
    egress_panel = probe_page.locator(".site-probe-egress-panel")
    egress_panel.locator("[data-site-probe-default-egress]").select_option("proxy")
    probe_page.wait_for_selector("[data-site-probe-proxy-section]", timeout=5_000)
    verify_toggle = egress_panel.locator("[data-site-probe-proxy-verify]")
    if not verify_toggle.is_checked():
        raise AssertionError("刷新后未恢复缓存扫描的 DoH 验证开关")
    discovered_box = egress_panel.locator("[data-site-probe-discovered]")
    discovered_box.wait_for(timeout=5_000)
    restored_text = discovered_box.inner_text()
    if (
        "已检查 6 个候选端口" not in restored_text
        or "更新时间：" not in restored_text
        or "刚刚" not in restored_text
        or "Clash Verge 运行时 API · mixed-port" not in restored_text
    ):
        raise AssertionError(f"刷新后未恢复缓存发现结果: {restored_text}")
    discover_calls_after = sum(
        1
        for method, path, _payload in site_probe_state["requests"]
        if method == "GET" and path == "/api/v1/site-probes/proxy/discover"
    )
    if discover_calls_after != discover_calls_before:
        raise AssertionError("刷新恢复缓存时不应自动重新扫描本机代理")
    # 重新扫描失败时保留上次缓存并提示。
    expected_resource_errors["remaining"] += 1
    site_probe_state["discover_fail_remaining"] = 1
    egress_panel.locator("[data-site-probe-proxy-discover]").click()
    egress_panel.locator(".inline-warning").filter(
        has_text="发现本机代理失败"
    ).wait_for(timeout=5_000)
    if "Clash Verge 运行时 API · mixed-port" not in egress_panel.locator(
        "[data-site-probe-discovered]"
    ).inner_text():
        raise AssertionError("发现失败时不应清空上次缓存结果")
    instance_select = egress_panel.locator("[data-site-probe-discovered-group]")
    port_select = egress_panel.locator("[data-site-probe-discovered-url]")
    instance_options = [
        text.strip() for text in instance_select.locator("option").all_inner_texts()
    ]
    if (
        len(instance_options) != 2
        or not any("Clash Verge" in text and "3 个端口" in text for text in instance_options)
        or not any("xray.exe" in text and "1 个端口" in text for text in instance_options)
    ):
        raise AssertionError(f"发现结果未按代理实例分组: {instance_options}")
    port_options = [
        text.strip() for text in port_select.locator("option").all_inner_texts()
    ]
    if (
        len(port_options) != 3
        or "运行时 API · mixed-port" not in port_options[0]
        or "crawler-us" not in port_options[1]
        or "crawler-jp" not in port_options[2]
    ):
        raise AssertionError(f"发现结果未按监听端口展示: {port_options}")
    if (
        instance_select.input_value() != "Clash Verge"
        or port_select.input_value() != "http://127.0.0.1:7897"
    ):
        raise AssertionError("发现结果默认选择异常")
    if "Clash Verge 运行时 API · mixed-port" not in discovered_text:
        raise AssertionError(f"发现候选详情缺少标签: {discovered_text}")
    # 切换代理实例：端口下拉随之收窄到该实例的入口
    instance_select.select_option("xray.exe")
    if (
        port_select.input_value() != "http://127.0.0.1:10808"
        or not port_select.is_disabled()
    ):
        raise AssertionError("切换代理实例后端口下拉异常")
    if "xray.exe · 本机监听端口" not in egress_panel.locator(
        ".site-probe-discovered-selected"
    ).inner_text():
        raise AssertionError("切换实例后候选详情未更新")
    instance_select.select_option("Clash Verge")
    if port_select.input_value() != "http://127.0.0.1:7897":
        raise AssertionError("切回代理实例后默认端口异常")
    port_select.select_option("http://127.0.0.1:7881")
    if "crawler-us" not in egress_panel.locator(
        ".site-probe-discovered-selected"
    ).inner_text():
        raise AssertionError("切换监听端口后候选详情未更新")
    port_select.select_option("http://127.0.0.1:7897")
    if egress_panel.locator("[data-add-discovered-proxy] svg").count() == 0:
        raise AssertionError("发现候选添加按钮缺少图标")
    egress_panel.locator("[data-add-discovered-proxy]").click()
    if egress_panel.locator("[data-proxy-row]").count() != 1:
        raise AssertionError("添加发现代理后列表未更新")
    if not egress_panel.locator("[data-add-discovered-proxy]").is_disabled():
        raise AssertionError("已添加发现候选未禁用")
    if "已添加" not in (
        port_select.locator('option[value="http://127.0.0.1:7897"]').text_content()
        or ""
    ):
        raise AssertionError("已添加端口未在端口下拉中标记")
    egress_panel.locator("#site-probe-proxy-add-url").fill(
        "http://user:secret@127.0.0.1:7890"
    )
    egress_panel.locator(".site-probe-proxy-add-row").get_by_role(
        "button", name="添加", exact=True
    ).click()
    if egress_panel.locator("[data-proxy-row]").count() != 2:
        raise AssertionError("添加带凭据代理后列表数量不符")
    if "secret" in egress_panel.inner_text():
        raise AssertionError("出口配置泄露代理凭据")
    if "http://127.0.0.1:7890" not in egress_panel.inner_text():
        raise AssertionError("代理地址未脱敏展示")
    egress_headers = [
        text.strip()
        for text in egress_panel.locator(".proxy-table thead th").all_inner_texts()
    ]
    if egress_headers != ["", "代理", "启用", "可用性", "操作"]:
        raise AssertionError(f"拨测代理表头异常: {egress_headers}")
    # 逐条检查：只锁当前条目，显示加载动画，其他操作保持可用。
    hold_paths.add("/api/v1/site-probes/proxy/test")
    egress_rows = egress_panel.locator("[data-proxy-row]")
    egress_rows.nth(0).locator("[data-proxy-test]").click()
    probe_page.wait_for_selector(
        ".site-probe-egress-panel .proxy-availability.is-testing .spin",
        timeout=5_000,
    )
    if egress_rows.nth(1).locator("[data-proxy-test]").is_disabled():
        raise AssertionError("拨测代理检查中不应锁定其他条目的检查按钮")
    if egress_rows.nth(1).locator(".switch input").is_disabled():
        raise AssertionError("拨测代理检查中不应锁定其他条目的开关")
    if egress_panel.locator("#site-probe-proxy-add-url").is_disabled():
        raise AssertionError("拨测代理检查中不应锁定新增输入框")
    if egress_panel.locator("[data-site-probe-egress-save]").is_disabled():
        raise AssertionError("拨测代理检查中不应锁定保存按钮")
    if egress_panel.locator("[data-site-probe-default-egress]").is_disabled():
        raise AssertionError("拨测代理检查中不应锁定默认出口选择")
    if egress_panel.locator("[data-site-probe-proxy-discover]").is_disabled():
        raise AssertionError("拨测代理检查中不应锁定发现本机代理")
    held_probe_test = held_routes.get("/api/v1/site-probes/proxy/test") or []
    if len(held_probe_test) != 1:
        raise AssertionError(f"拨测代理逐条检查请求数量异常: {len(held_probe_test)}")
    probe_test_payload = json.loads(held_probe_test[0].request.post_data or "{}")
    if (
        len(probe_test_payload.get("entries") or []) != 1
        or probe_test_payload["entries"][0].get("url")
        != "http://127.0.0.1:7897"
        or probe_test_payload.get("doh_provider") != "cloudflare"
    ):
        raise AssertionError(f"拨测代理逐条检查请求内容异常: {probe_test_payload}")
    held_routes.pop("/api/v1/site-probes/proxy/test", None)
    hold_paths.discard("/api/v1/site-probes/proxy/test")
    held_probe_test[0].fulfill(
        status=200,
        content_type="application/json",
        body=json.dumps(
            {
                "results": [
                    {
                        "index": 0,
                        "id": "",
                        "ok": True,
                        "elapsed_ms": 18,
                        "error": "",
                    }
                ],
                "checked_at": datetime.now(timezone.utc).isoformat(
                    timespec="milliseconds"
                ),
            }
        ),
    )
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-egress-panel .proxy-table tbody tr .proxy-availability.is-ok')?.textContent?.includes('可用 · 18ms')",
        timeout=5_000,
    )
    if "未测试" not in egress_rows.nth(1).locator(".proxy-availability").inner_text():
        raise AssertionError("未检查的拨测代理行不应写入测试结果")
    if "上次测试：" not in egress_panel.inner_text() or "刚刚" not in egress_panel.inner_text():
        raise AssertionError("代理测试结果未显示上次测试时间")
    egress_panel.locator("[data-proxy-select-all]").check()
    if "已选 2 项" not in egress_panel.locator("[data-proxy-batch-bar]").inner_text():
        raise AssertionError("拨测代理批量选择计数异常")
    egress_panel.locator("[data-proxy-batch-disable]").click()
    if egress_panel.locator(".proxy-table tbody tr .switch input:checked").count() != 0:
        raise AssertionError("批量停用拨测代理失败")
    egress_panel.locator("[data-proxy-batch-enable]").click()
    if egress_panel.locator(".proxy-table tbody tr .switch input:checked").count() != 2:
        raise AssertionError("批量启用拨测代理失败")
    probe_test_posts_before = sum(
        1
        for method, path, _payload in site_probe_state["requests"]
        if method == "POST" and path == "/api/v1/site-probes/proxy/test"
    )
    egress_panel.locator("[data-proxy-batch-test]").click()
    deadline = time.time() + 5
    while time.time() < deadline:
        current_test_posts = sum(
            1
            for method, path, _payload in site_probe_state["requests"]
            if method == "POST" and path == "/api/v1/site-probes/proxy/test"
        )
        if current_test_posts >= probe_test_posts_before + 2 and (
            egress_panel.locator(".proxy-table tbody tr .proxy-availability.is-ok").count()
            == 2
        ):
            break
        probe_page.wait_for_timeout(30)
    else:
        raise AssertionError("拨测代理批量测试未完成")
    egress_panel.locator("[data-proxy-batch-clear]").click()
    if "未选择代理" not in egress_panel.locator("[data-proxy-batch-bar]").inner_text():
        raise AssertionError("清除拨测代理选择失败")
    # 全部停用时拒绝保存
    for index in range(2):
        egress_panel.locator(".proxy-table tbody tr .switch").nth(index).click()
    egress_panel.locator("[data-site-probe-egress-save]").click()
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-egress-panel .inline-warning')?.textContent?.includes('至少需要一个启用的拨测代理')",
        timeout=5_000,
    )
    for index in range(2):
        egress_panel.locator(".proxy-table tbody tr .switch").nth(index).click()
    egress_panel.locator("[data-site-probe-proxy-test]").wait_for(timeout=5_000)
    egress_panel.locator("[data-site-probe-egress-save]").click()
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-egress-panel .button.primary')?.textContent?.includes('保存出口配置') && !document.querySelector('.site-probe-egress-panel .button.primary')?.disabled",
        timeout=5_000,
    )
    deadline = time.time() + 5
    while time.time() < deadline and (
        site_probe_state["settings"]["egress_mode"] != "proxy"
        or len(site_probe_state["proxies"]) != 2
    ):
        probe_page.wait_for_timeout(30)
    if site_probe_state["settings"]["egress_mode"] != "proxy" or len(site_probe_state["proxies"]) != 2:
        raise AssertionError("出口配置未保存到 mock 状态")
    if "secret" in egress_panel.inner_text():
        raise AssertionError("保存后出口配置泄露代理凭据")

    # 拨测设置弹窗：不再混入出口/代理
    timer.mark("拨测设置：定时、默认探测方式与 DoH；出口配置不混入。")
    probe_page.locator("[data-site-probe-settings-trigger]").click()
    probe_page.wait_for_selector(".site-probe-settings-modal", timeout=10_000)
    settings_modal = probe_page.locator(".site-probe-settings-modal")
    if settings_modal.locator(".proxy-table").count() != 0:
        raise AssertionError("拨测设置弹窗不应包含代理列表")
    if "出口配置" not in settings_modal.inner_text():
        raise AssertionError("拨测设置弹窗未说明出口配置独立入口")
    if settings_modal.get_by_label("启用定时自动拨测").is_checked():
        raise AssertionError("定时拨测默认应关闭")
    if settings_modal.get_by_label("定时间隔（分钟）").input_value() != "60":
        raise AssertionError("定时间隔默认应为 60")
    if settings_modal.get_by_label("默认探测方式").input_value() != "minimal":
        raise AssertionError("默认探测方式应为快速 minimal")
    if settings_modal.get_by_label("默认正常判定标准").input_value() != "any_http":
        raise AssertionError("默认判定标准应为 any_http")
    if settings_modal.get_by_label("每轮并发数").input_value() != "32":
        raise AssertionError("每轮并发默认应为 32")
    if settings_modal.get_by_label("单站手动并发数").input_value() != "4":
        raise AssertionError("单站并发默认应为 4")
    if settings_modal.get_by_label("DoH 主解析器").input_value() != "cloudflare":
        raise AssertionError("DoH 默认应为 cloudflare")
    settings_modal.get_by_label("定时间隔（分钟）").fill("4")
    settings_modal.get_by_role("button", name="保存设置", exact=True).click()
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-settings-modal')?.textContent?.includes('定时间隔需为 5 到 1440')",
        timeout=5_000,
    )
    settings_modal.get_by_label("定时间隔（分钟）").fill("15")
    settings_modal.get_by_label("每轮并发数").fill("0")
    settings_modal.get_by_role("button", name="保存设置", exact=True).click()
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-settings-modal')?.textContent?.includes('每轮并发数需为 1 到 200')",
        timeout=5_000,
    )
    settings_modal.get_by_label("每轮并发数").fill("48")
    settings_modal.get_by_label("单站手动并发数").fill("33")
    settings_modal.get_by_role("button", name="保存设置", exact=True).click()
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-settings-modal')?.textContent?.includes('单站并发数需为 1 到 32')",
        timeout=5_000,
    )
    settings_modal.get_by_label("单站手动并发数").fill("6")
    settings_modal.get_by_label("默认探测方式").select_option("standard")
    settings_modal.get_by_label("默认正常判定标准").select_option("http_200")
    settings_modal.get_by_label("DoH 主解析器").select_option("google")
    settings_modal.locator(".switch-row .switch").click()
    settings_modal.get_by_role("button", name="保存设置", exact=True).click()
    probe_page.wait_for_selector(".site-probe-settings-modal", state="detached", timeout=5_000)
    probe_page.locator('[data-site-probe-tab="sites"]').click()
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-schedule]')?.textContent?.includes('每 15 分钟')"
        " && document.querySelector('[data-site-probe-schedule-switch]')?.checked === true"
        " && !!document.querySelector('[data-site-probe-countdown]')",
        timeout=5_000,
    )
    status_text = probe_page.locator(".site-probe-overview").inner_text()
    if (
        "含首页正文（GET 前 64KB）" not in status_text
        or "默认判定标准：仅 HTTP 200（严格）" not in status_text
        or "走拨测代理池（2/2 启用）" not in status_text
        or "每轮并发：48" not in status_text
        or "单站并发：6" not in status_text
    ):
        raise AssertionError(f"拨测摘要未显示探测方式、标准、并发或代理状态: {status_text}")
    if "secret" in status_text:
        raise AssertionError("拨测摘要泄露代理凭据")
    saved_settings = site_probe_state["settings"]
    if (
        not saved_settings["schedule_enabled"]
        or saved_settings["schedule_interval_minutes"] != 15
        or saved_settings["doh_provider"] != "google"
        or saved_settings["probe_mode"] != "standard"
        or saved_settings["ok_standard"] != "http_200"
        or saved_settings["probe_concurrency"] != 48
        or saved_settings["single_probe_concurrency"] != 6
        or saved_settings["egress_mode"] != "proxy"
    ):
        raise AssertionError(f"拨测设置未保存: {saved_settings}")

    timer.mark("概览自动拨测开关：开关切换、上次/下次与倒计时、失败重试与到期态。")
    schedule_card = probe_page.locator("[data-site-probe-schedule]")
    schedule_switch = schedule_card.locator(".site-probe-schedule-switch .switch")
    schedule_checkbox = probe_page.locator("[data-site-probe-schedule-switch]")
    next_probe = probe_page.locator("[data-site-probe-next-probe]")
    if (
        schedule_card.get_attribute("data-schedule-enabled") != "true"
        or not schedule_checkbox.is_checked()
        or probe_page.locator("[data-site-probe-schedule-state]").inner_text().strip()
        != "已开启"
    ):
        raise AssertionError("设置弹窗开启自动拨测后概览卡片未同步")
    if next_probe.get_attribute("data-next-state") != "countdown":
        raise AssertionError(
            f"开启自动拨测后应显示下次倒计时: {next_probe.get_attribute('data-next-state')}"
        )
    first_countdown = probe_page.locator("[data-site-probe-countdown]").inner_text().strip()
    first_clock = first_countdown.split(" ", 1)[-1]
    if (
        not first_countdown.startswith("倒计时 ")
        or len(first_clock) != 8
        or first_clock.count(":") != 2
        or not all(part.isdigit() for part in first_clock.split(":"))
    ):
        raise AssertionError(f"倒计时格式异常: {first_countdown}")
    probe_page.wait_for_timeout(1350)
    second_countdown = probe_page.locator("[data-site-probe-countdown]").inner_text().strip()
    if second_countdown == first_countdown or "倒计时 " not in second_countdown:
        raise AssertionError(
            f"倒计时未按秒刷新: {first_countdown} -> {second_countdown}"
        )

    # 关闭开关：直接 PUT settings 仅改 schedule_enabled，移除倒计时
    schedule_switch.click()
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-schedule]')?.getAttribute('data-schedule-enabled') === 'false'"
        " && document.querySelector('[data-site-probe-schedule-switch]')?.checked === false"
        " && !document.querySelector('[data-site-probe-countdown]')",
        timeout=5_000,
    )
    if site_probe_state["settings"]["schedule_enabled"]:
        raise AssertionError("概览开关关闭未保存 schedule_enabled")
    if (
        site_probe_state["settings"]["schedule_interval_minutes"] != 15
        or site_probe_state["settings"]["probe_concurrency"] != 48
        or site_probe_state["settings"]["single_probe_concurrency"] != 6
    ):
        raise AssertionError("概览开关不应改写其他设置")
    if (
        "已关闭" not in probe_page.locator("[data-site-probe-schedule]").inner_text()
        or "未开启" not in next_probe.inner_text()
        or "开启后立即到期" not in next_probe.inner_text()
    ):
        raise AssertionError("关闭态下次拨测文案异常")

    # 再次开启 + 失败注入 + 就地重试
    schedule_switch.click()
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-schedule]')?.getAttribute('data-schedule-enabled') === 'true'"
        " && !!document.querySelector('[data-site-probe-countdown]')",
        timeout=5_000,
    )
    site_probe_state["schedule_fail_remaining"] = 1
    expected_resource_errors["remaining"] += 1
    schedule_switch.click()
    probe_page.wait_for_selector("[data-site-probe-schedule-error]", timeout=5_000)
    error_text = probe_page.locator("[data-site-probe-schedule-error]").inner_text()
    if "模拟自动拨测切换失败" not in error_text:
        raise AssertionError(f"开关失败未就地显示服务端错误: {error_text}")
    if (
        not schedule_checkbox.is_checked()
        or schedule_card.get_attribute("data-schedule-enabled") != "true"
        or not site_probe_state["settings"]["schedule_enabled"]
    ):
        raise AssertionError("开关保存失败不应改变已生效状态")
    probe_page.locator("[data-site-probe-schedule-error] button").click()
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-schedule]')?.getAttribute('data-schedule-enabled') === 'false'"
        " && document.querySelector('[data-site-probe-schedule-switch]')?.checked === false"
        " && !document.querySelector('[data-site-probe-schedule-error]')"
        " && !document.querySelector('[data-site-probe-countdown]')",
        timeout=5_000,
    )
    if site_probe_state["settings"]["schedule_enabled"]:
        raise AssertionError("开关失败后重试未按目标状态关闭")
    schedule_switch.click()
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-schedule]')?.getAttribute('data-schedule-enabled') === 'true'"
        " && !!document.querySelector('[data-site-probe-countdown]')",
        timeout=5_000,
    )

    # 到期态：next_run_at 已到点显示即将开始，概览刷新后恢复下一轮倒计时
    site_probe_state["next_run_at_override"] = (
        datetime.now(timezone.utc) - timedelta(seconds=5)
    ).isoformat(timespec="milliseconds")
    probe_page.reload(wait_until="domcontentloaded")
    probe_page.wait_for_selector(".site-probe-overview", timeout=10_000)
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-schedule]')?.getAttribute('data-schedule-enabled') === 'true'"
        " && document.querySelector('[data-site-probe-next-probe]')?.getAttribute('data-next-state') === 'due'"
        " && document.querySelector('[data-site-probe-countdown]')?.textContent?.includes('即将开始')",
        timeout=5_000,
    )
    site_probe_state["next_run_at_override"] = None
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-next-probe]')?.getAttribute('data-next-state') === 'countdown'"
        " && document.querySelector('[data-site-probe-countdown]')?.textContent?.startsWith('倒计时 ')",
        timeout=8_000,
    )

    # 正常轮次：暂停站点不参与全部启用，单站覆盖生效
    timer.mark("正常轮次：进度、调度、结论、筛选、排序与最新 CSV 导出。")
    site_probe_state["run_scenario"] = "normal"
    probe_page.locator('[data-site-probe-tab="sites"]').click()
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
        "file.example.com": "untested",
    }
    for host, verdict in expected_verdicts.items():
        attr = probe_page.locator(f'[data-site-row="{host}"]').get_attribute(
            "data-site-verdict"
        )
        if attr != verdict:
            raise AssertionError(f"{host} 结论异常: {attr} != {verdict}")
    expected_headers = [
        "站点",
        "拨测状态",
        "原因",
        "最近拨测",
        "耗时",
        "DNS 解析",
        "探测路径",
        "首页（可选）",
        "生效出口",
        "探测方式",
        "判定标准",
        "连续异常",
        "自动拨测",
        "来源",
        "备注",
    ]
    probe_headers = [
        text.strip()
        for text in probe_page.locator(
            ".site-probe-table thead th .th-label"
        ).all_inner_texts()
    ]
    if probe_headers[: len(expected_headers)] != expected_headers:
        raise AssertionError(f"站点表列定义或顺序异常: {probe_headers}")
    example_row = probe_page.locator('[data-site-row="example.com"]')
    if example_row.get_attribute("data-site-status") != "ok":
        raise AssertionError("正常站点行缺少 data-site-status=ok")
    if example_row.locator(".site-probe-host-cell").inner_text().strip() != "example.com":
        raise AssertionError(
            f"站点列不应混入备注/来源等字段: {example_row.locator('.site-probe-host-cell').inner_text()!r}"
        )
    example_cells = probe_page.evaluate(
        """(host) => {
          const row = document.querySelector(`[data-site-row="${host}"]`);
          const headers = [...document.querySelectorAll('.site-probe-table thead th')]
            .map((th) => th.querySelector('.th-label')?.textContent?.trim() || '');
          const cells = [...row.querySelectorAll('td')].map((td) => td.innerText.trim());
          const out = {};
          headers.forEach((label, index) => {
            if (label) out[label] = cells[index];
          });
          return out;
        }""",
        "example.com",
    )
    if (
        example_cells.get("拨测状态") != "正常"
        or "探测路径可达" not in example_cells.get("原因", "")
        or example_cells.get("备注") != "=1+1 主站"
        or example_cells.get("来源") != "手动"
        or example_cells.get("自动拨测") != "启用"
        or example_cells.get("判定标准") != "仅 HTTP 200（严格）"
        or example_cells.get("最近拨测") not in {"刚刚", "1 分钟前"}
    ):
        raise AssertionError(f"站点行独立字段展示异常: {example_cells}")
    last_checked_title = probe_page.evaluate(
        """() => [...document.querySelectorAll('.site-probe-table thead th')]
          .findIndex((th) => th.querySelector('.th-label')?.textContent?.trim() === '最近拨测')"""
    )
    example_last_cell = example_row.locator("td").nth(last_checked_title)
    if "·" not in (example_last_cell.get_attribute("title") or ""):
        raise AssertionError("最近拨测缺少绝对时间与方式提示")
    if probe_page.locator(".site-probe-metric.is-ok strong").inner_text() != "1":
        raise AssertionError("正常计数应为 1")
    if probe_page.locator(".site-probe-metric.is-suspected strong").inner_text() != "1":
        raise AssertionError("疑似停止解析计数应为 1")
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-last-probe]')?.getAttribute('data-last-probe-state') === 'present'"
        " && document.querySelector('[data-site-probe-last-probe]')?.textContent?.includes('手动')",
        timeout=10_000,
    )
    last_probe = probe_page.locator("[data-site-probe-last-probe]")
    last_probe_text = last_probe.inner_text()
    last_probe_title = last_probe.get_attribute("title") or ""
    if (
        "上次拨测" not in last_probe_text
        or "尚未拨测" in last_probe_text
        or "拨测完成" not in last_probe_title
        or "5 项" not in last_probe_title
    ):
        raise AssertionError(
            f"正常轮次完成后上次拨测摘要异常: text={last_probe_text!r} title={last_probe_title!r}"
        )
    if "连续异常 1 次" not in probe_page.locator(
        '[data-site-row="shop.example.net"]'
    ).inner_text():
        raise AssertionError("连续异常计数缺失")
    run_panel = probe_page.locator("[data-site-probe-run]")
    run_panel_text = run_panel.inner_text()
    if "拨测完成" not in run_panel_text:
        raise AssertionError("轮次完成态文案缺失")
    if probe_page.locator(".site-probe-overview").count() != 1 or not probe_page.evaluate(
        "document.querySelector('[data-site-probe-run]')?.closest('[data-site-probe-overview]') !== null"
    ):
        raise AssertionError("运行进度未合并进唯一的概览卡片")
    if (
        "本轮结果" in run_panel_text
        or "并发：" in run_panel_text
        or "DoH：" in run_panel_text
        or probe_page.locator(".site-probe-run-panel .site-probe-run-counts").count() != 0
    ):
        raise AssertionError(f"运行进度仍含重复参数或本轮结果计数: {run_panel_text[:300]}")
    status_lines = probe_page.locator("[data-site-probe-status-lines]")
    status_lines_text = status_lines.inner_text()
    if (
        status_lines.get_attribute("data-status-scope") != "run"
        or "本轮探测方式：进阶：含首页正文（GET 前 64KB）" not in status_lines_text
        or "本轮判定标准：仅 HTTP 200（严格）" not in status_lines_text
        or "本轮出口：走拨测代理" not in status_lines_text
        or "本轮并发：48" not in status_lines_text
        or "本轮 DoH：Google DoH" not in status_lines_text
        or "默认出口" in status_lines_text
        or "默认探测方式" in status_lines_text
    ):
        raise AssertionError(f"概览状态行未显示本轮冻结参数: {status_lines_text[:300]}")
    if "重试失败/未完成（1）" not in run_panel_text:
        raise AssertionError(f"运行面板缺少可重试数量: {run_panel_text}")
    first_run_id = site_probe_state["latest_run"]["run_id"]
    first_run = site_probe_state["runs"][first_run_id]["snapshot"]
    if first_run["total"] != 5 or first_run["trigger"] != "manual":
        raise AssertionError(f"第一轮范围异常: total={first_run['total']}")
    by_host = {item["host"]: item for item in first_run["items"]}
    if "file.example.com" in by_host:
        raise AssertionError("暂停站点不应参与全部启用轮次")
    if by_host["example.com"]["probe_mode"] != "minimal":
        raise AssertionError("单站探测方式覆盖未在轮次生效")
    if by_host["example.com"]["probe_path"] != "/healthz":
        raise AssertionError("单站探测路径覆盖未在轮次生效")
    if first_run.get("concurrency") != 48:
        raise AssertionError("轮次并发未冻结")
    if (
        first_run.get("ok_standard") != "http_200"
        or by_host["example.com"]["ok_standard"] != "http_200"
        or by_host["shop.example.net"]["ok_standard"] != "http_200"
    ):
        raise AssertionError("轮次判定标准未冻结")
    done_live = probe_page.locator('[data-site-probe-run-live="batch"]')
    if done_live.count() != 1:
        raise AssertionError("终态运行面板缺少本轮实时汇总")
    done_live_attrs = {
        key: int(done_live.get_attribute(f"data-live-{key}") or "-1")
        for key in ("pending", "running", "done", "cancelled", "total")
    }
    if done_live_attrs != {
        "pending": 0,
        "running": 0,
        "done": first_run["total"],
        "cancelled": 0,
        "total": first_run["total"],
    }:
        raise AssertionError(f"终态本轮实时计数异常: {done_live_attrs}")
    if "本轮已出结果" not in done_live.inner_text():
        raise AssertionError("终态运行面板缺少本轮已出结果摘要")
    probe_page.screenshot(path=os.path.join(shots, "site_probes_run_done_1440.png"))

    # 结论卡片筛选、单一结论条件源、生效筛选条与仅看异常
    probe_page.locator('[data-site-probe-metric="suspected_suspended"]').click()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 1"
        " && !!document.querySelector('[data-site-row=\"shop.example.net\"]')"
        " && document.querySelector('[data-site-probe-metric=\"suspected_suspended\"]')?.getAttribute('aria-pressed') === 'true'",
        timeout=5_000,
    )
    probe_bar = probe_page.locator(".site-probes-panel [data-active-filter-bar]")
    if (
        "结论 等于 疑似停止解析" not in probe_bar.inner_text()
        or "筛选后 1 / 全部 6 个站点" not in probe_bar.inner_text()
        or "筛选前 6 条" not in probe_page.locator(".site-probe-footer").inner_text()
        or probe_page.locator('[data-site-probe-metric="total"]').get_attribute(
            "aria-pressed"
        )
        != "false"
    ):
        raise AssertionError(f"结论卡片筛选回显异常: {probe_bar.inner_text()}")
    probe_page.locator(".site-probe-toolbar .filter-trigger").click()
    probe_panel = probe_page.locator(".popover-panel.filter-conditions-panel")
    probe_panel.wait_for(state="visible", timeout=5_000)
    probe_verdict_row = probe_panel.locator(".filter-condition-row").first
    if (
        probe_verdict_row.locator(".filter-condition-field").input_value()
        != "verdict"
        or probe_verdict_row.locator(".filter-condition-value").input_value()
        != "suspected_suspended"
    ):
        raise AssertionError("条件面板结论行未与 KPI 卡片结论筛选同步")
    probe_panel.get_by_role("button", name="添加条件", exact=True).click()
    probe_verdict_dup = probe_panel.locator(".filter-condition-row").nth(1)
    if not probe_verdict_dup.locator(
        '.filter-condition-field option[value="verdict"]'
    ).evaluate("(el) => el.disabled"):
        raise AssertionError("条件面板应限制只保留一条结论条件行")
    probe_panel.get_by_role("button", name="关闭筛选", exact=True).click()
    probe_panel.wait_for(state="detached", timeout=5_000)
    probe_page.locator('[data-site-probe-metric="total"]').click()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 6"
        " && document.querySelector('[data-site-probe-metric=\"total\"]')?.getAttribute('aria-pressed') === 'true'"
        " && document.querySelector('.site-probes-panel [data-active-filter-bar]') === null",
        timeout=5_000,
    )
    probe_more = open_probe_more(probe_page)
    only_issues_action = probe_more.locator("[data-site-probe-only-issues]")
    if only_issues_action.get_attribute("aria-pressed") != "false":
        raise AssertionError("仅看异常动作初始应未开启")
    only_issues_action.click()
    wait_probe_more_closed(probe_page, probe_more)
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 4"
        " && document.querySelector('[data-site-probe-metric=\"issues\"]')?.getAttribute('aria-pressed') === 'true'",
        timeout=5_000,
    )
    if (
        "仅看异常" not in probe_bar.inner_text()
        or "筛选后 4 / 全部 6 个站点" not in probe_bar.inner_text()
    ):
        raise AssertionError(f"仅看异常筛选条异常: {probe_bar.inner_text()}")
    probe_page.locator('[data-site-probe-metric="issues"]').click()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 6"
        " && document.querySelector('[data-site-probe-metric=\"issues\"]')?.getAttribute('aria-pressed') === 'false'",
        timeout=5_000,
    )
    probe_more = open_probe_more(probe_page)
    if probe_more.locator("[data-site-probe-only-issues]").get_attribute("aria-pressed") != "false":
        raise AssertionError("需要关注卡片与仅看异常动作状态未同步")
    probe_page.keyboard.press("Escape")
    wait_probe_more_closed(probe_page, probe_more)

    # 表头排序与重置
    site_header_button = probe_page.locator(
        ".site-probe-table thead th button", has_text="站点"
    ).first
    site_header_button.click()
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row]')?.getAttribute('data-site-row') === 'dns.example.org'",
        timeout=5_000,
    )
    site_header_button.click()
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row]')?.getAttribute('data-site-row') === 'shop.example.net'",
        timeout=5_000,
    )
    probe_more = open_probe_more(probe_page)
    if probe_more.locator('select[aria-label="排序"]').count() != 1:
        raise AssertionError("表格视图更多操作缺少排序下拉")
    probe_more.get_by_role("button", name="重置排序", exact=True).click()
    wait_probe_more_closed(probe_page, probe_more)
    wait_for_layout(probe_page)

    # 最新结果 CSV：文件名含来源与时间、BOM、公式注入防护
    probe_more = open_probe_more(probe_page)
    with probe_page.expect_download() as probe_download_info:
        probe_more.locator("[data-site-probe-export]").click()
    wait_probe_more_closed(probe_page, probe_more)
    probe_download = probe_download_info.value
    if not probe_download.suggested_filename.startswith(
        "site_probe_latest_"
    ) or not probe_download.suggested_filename.endswith(".csv"):
        raise AssertionError(f"拨测最新导出文件名异常: {probe_download.suggested_filename}")
    probe_csv_path = probe_download.path()
    with open(probe_csv_path, encoding="utf-8-sig", newline="") as csv_handle:
        exported_rows = list(csv.DictReader(csv_handle))
    if len(exported_rows) != 6:
        raise AssertionError(f"拨测导出条数异常: {len(exported_rows)}")
    exported_shop = next(row for row in exported_rows if row["host"] == "shop.example.net")
    if exported_shop["verdict"] != "疑似停止解析":
        raise AssertionError(f"拨测导出结论异常: {exported_shop}")
    if "domain is parked" not in exported_shop["reasons"]:
        raise AssertionError("拨测导出缺少原因摘要")
    exported_example = next(row for row in exported_rows if row["host"] == "example.com")
    if exported_example["note"] != "'=1+1 主站":
        raise AssertionError(f"CSV 公式注入防护未生效: {exported_example['note']!r}")
    if (
        exported_example["effective_probe_mode"] != "minimal"
        or exported_example["probe_path_override"] != "/healthz"
        or exported_example["effective_probe_path"] != "/healthz"
        or exported_example["ok_standard"] != "http_200"
        or exported_example["ok_standard_override"] != "http_200"
        or exported_example["effective_ok_standard"] != "http_200"
    ):
        raise AssertionError("最新导出缺少站点路径、探测方式或判定标准字段")
    if exported_example["source"] != "manual":
        raise AssertionError("最新导出缺少来源字段")
    if (
        exported_example["total_elapsed_ms"] != "18"
        or exported_example["dns_elapsed_ms"] != ""
        or exported_example["robots_elapsed_ms"] != "18"
        or "DNS 未查询" not in exported_example["timing_summary"]
    ):
        raise AssertionError(f"最新导出缺少耗时字段: {exported_example}")
    if "耗时" not in probe_page.locator(".site-probe-table thead").inner_text():
        raise AssertionError("站点清单表头缺少耗时列")

    # 最近拨测显示相对时间：超过 1 分钟显示“N 分钟前”，悬停保留绝对时间
    example_state = next(
        item for item in site_probe_state["items"] if item["host"] == "example.com"
    )
    example_state["latest_result"]["checked_at"] = (
        datetime.now(timezone.utc) - timedelta(minutes=6)
    ).isoformat(timespec="milliseconds")
    probe_more = open_probe_more(probe_page)
    probe_more.get_by_role("button", name="刷新站点列表", exact=True).click()
    wait_probe_more_closed(probe_page, probe_more)
    probe_page.wait_for_function(
        "() => /\\d+ 分钟前/.test(document.querySelector('[data-site-row=\"example.com\"]')?.innerText || '')",
        timeout=5_000,
    )
    example_last_cell = probe_page.locator('[data-site-row="example.com"] td').nth(
        last_checked_title
    )
    if "分钟前" not in example_last_cell.inner_text():
        raise AssertionError("最近拨测未显示分钟级相对时间")

    # 站点详情：最近历史、测量条件；暂停站点仍可手动单站拨测
    click_site_row_action(probe_page, "shop.example.net", "detail")
    probe_page.wait_for_selector(".site-probe-detail-modal", timeout=10_000)
    detail_modal = probe_page.locator(".site-probe-detail-modal")
    detail_modal.locator(".site-probe-history-table tbody tr").first.wait_for(timeout=5_000)
    history_text = detail_modal.inner_text()
    if (
        "疑似停止解析" not in history_text
        or "domain is parked" not in history_text
        or "含首页正文（GET 前 64KB）" not in history_text
        or "耗时" not in history_text
        or "180 毫秒" not in history_text
    ):
        raise AssertionError(f"站点详情历史异常: {history_text[:300]}")
    probe_page.screenshot(path=os.path.join(shots, "site_probes_history_1440.png"))
    detail_modal.locator("header button[aria-label='关闭']").click()
    probe_page.wait_for_selector(".site-probe-detail-modal", state="detached", timeout=5_000)

    site_probe_state["run_scenario"] = "fail"
    click_site_row_action(probe_page, "file.example.com", "run")
    probe_page.wait_for_function(
        "document.querySelector('.toast')?.textContent?.includes('单站拨测失败：测试轮次执行异常')",
        timeout=10_000,
    )
    if probe_page.locator(".site-probe-run-panel").count() != 0:
        raise AssertionError("单站拨测失败时不应显示页面运行面板")
    site_probe_state["run_scenario"] = "single_delayed"
    probe_page.locator('[data-site-row="file.example.com"] .site-probe-host-button').click()
    probe_drawer = probe_page.locator(".side-summary-drawer")
    probe_drawer.wait_for(state="visible", timeout=5_000)
    probe_drawer.locator('[data-summary-action="run"]').click()
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"file.example.com\"]')?.getAttribute('data-site-status') === 'running'",
        timeout=10_000,
    )
    if probe_drawer.count() != 1:
        raise AssertionError("摘要内立即拨测应保持摘要打开")
    if "正在拨测" not in probe_drawer.locator(".side-summary-badges").inner_text():
        raise AssertionError("摘要状态徽标未随实时拨测状态更新")
    if not probe_drawer.locator('[data-summary-action="run"]').is_disabled():
        raise AssertionError("摘要内立即拨测在占用中应禁用")
    if probe_page.locator(".site-probe-run-panel").count() != 0:
        raise AssertionError("单站手动拨测不应显示页面运行面板")
    if probe_page.locator(".toast", has_text="已开始拨测").count() != 0:
        raise AssertionError("单站手动拨测不应弹出开始通知")
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"file.example.com\"]')?.getAttribute('data-site-verdict') === 'ok'",
        timeout=10_000,
    )
    probe_page.wait_for_function(
        "document.querySelector('.side-summary-drawer .side-summary-badges')?.textContent?.includes('正常') === true",
        timeout=5_000,
    )
    probe_drawer.locator(".side-summary-close").click()
    probe_drawer.wait_for(state="detached", timeout=5_000)
    wait_for_layout(probe_page)
    if not probe_page.evaluate(
        "document.activeElement?.classList.contains('site-probe-host-button') && document.activeElement?.closest('[data-site-row]')?.getAttribute('data-site-row') === 'file.example.com'"
    ):
        raise AssertionError("摘要关闭后未回焦站点主机名按钮")
    if probe_page.locator(".site-probe-run-panel").count() != 0:
        raise AssertionError("单站手动拨测完成后不应补出运行面板")
    single_run_id = site_probe_state["latest_run"]["run_id"]
    if site_probe_state["runs"][single_run_id]["snapshot"]["total"] != 1:
        raise AssertionError("单站手动拨测应仅包含 1 个站点")

    # 移出站点：行快捷操作确认取消；摘要“移出清单”先退出摘要再确认，移除后焦点回退。
    click_site_row_action(probe_page, "file.example.com", "remove")
    remove_modal = probe_page.locator(".site-probe-remove-modal")
    remove_modal.wait_for(timeout=10_000)
    if "轮次项快照" not in remove_modal.inner_text():
        raise AssertionError("移除确认缺少轮次快照保留说明")
    remove_modal.get_by_role("button", name="取消", exact=True).click()
    probe_page.wait_for_selector(".site-probe-remove-modal", state="detached", timeout=5_000)
    probe_page.locator('[data-site-row="file.example.com"] .site-probe-host-button').click()
    probe_drawer.wait_for(state="visible", timeout=5_000)
    probe_page.evaluate(
        """() => {
          window.__probeLayerOverlap = false;
          window.__probeLayerObserver?.disconnect();
          const check = () => {
            if (
              document.querySelector('.side-summary-drawer') &&
              document.querySelector('.site-probe-remove-modal')
            ) {
              window.__probeLayerOverlap = true;
            }
          };
          window.__probeLayerObserver = new MutationObserver(check);
          window.__probeLayerObserver.observe(document.body, {
            childList: true,
            subtree: true,
          });
          check();
        }"""
    )
    probe_drawer.locator('[data-summary-action="remove"]').click()
    remove_modal.wait_for(timeout=10_000)
    probe_drawer.wait_for(state="detached", timeout=5_000)
    if probe_page.evaluate("window.__probeLayerOverlap === true"):
        raise AssertionError("摘要移出确认不应与摘要叠层")
    remove_modal.get_by_role("button", name="移出 1 个站点", exact=True).click()
    probe_page.wait_for_selector(".site-probe-remove-modal", state="detached", timeout=5_000)
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"file.example.com\"]') === null",
        timeout=10_000,
    )
    probe_page.wait_for_function(
        "() => { const active = document.activeElement; return Boolean(active && active !== document.body && active.isConnected && active.getClientRects().length > 0); }",
        timeout=5_000,
    )
    if not probe_page.evaluate(
        "document.activeElement?.classList.contains('site-probe-host-button') || document.activeElement?.hasAttribute('data-focus-fallback')"
    ):
        raise AssertionError("移出站点后焦点未回退到剩余站点或回退按钮")

    # 拨测记录：筛选、搜索、删除站点后快照、重试（冻结参数）、导出
    timer.mark("拨测记录：列表筛选/搜索、详情导出、重试与冻结参数。")
    # 切换出口为直连，验证重试仍沿用旧轮次冻结的代理与 DoH
    probe_page.locator('[data-site-probe-tab="egress"]').click()
    probe_page.wait_for_selector(".site-probe-egress-panel", timeout=10_000)
    egress_panel = probe_page.locator(".site-probe-egress-panel")
    egress_panel.locator("[data-site-probe-default-egress]").select_option("direct")
    egress_panel.locator("[data-site-probe-egress-save]").click()
    deadline = time.time() + 5
    while time.time() < deadline and site_probe_state["settings"]["egress_mode"] != "direct":
        probe_page.wait_for_timeout(30)
    if site_probe_state["settings"]["egress_mode"] != "direct":
        raise AssertionError("切换默认出口直连未保存")
    # 新开页面首次进入记录页签并挂起列表请求，验证同表头同列宽的结构化加载骨架。
    skeleton_page = browser.new_page(viewport={"width": 1440, "height": 900})
    try:
        skeleton_page.route("**/api/v1/**", api)
        hold_paths.add("/api/v1/site-probes/runs")
        skeleton_page.goto(base + "/probes?tab=runs", wait_until="domcontentloaded")
        skeleton = skeleton_page.locator(
            ".site-probe-runs-panel .site-probe-runs-table.zones-skeleton-table"
        )
        skeleton.wait_for(state="visible", timeout=10_000)
        skeleton_labels = [
            text.strip()
            for text in skeleton.locator("thead th .th-label").all_text_contents()
        ]
        if (
            "开始时间" not in skeleton_labels
            or "状态" not in skeleton_labels
            or skeleton.locator("thead .th-sort").count() != 0
            or skeleton.locator("thead .col-resizer").count() != 0
            or skeleton.locator("tbody tr").count() != 5
            or skeleton.locator("tbody button").count() != 0
        ):
            raise AssertionError(f"拨测记录加载骨架异常: labels={skeleton_labels}")
        deadline = time.time() + 5
        while time.time() < deadline and not held_routes.get("/api/v1/site-probes/runs"):
            skeleton_page.wait_for_timeout(30)
        if not held_routes.get("/api/v1/site-probes/runs"):
            raise AssertionError("拨测记录列表请求未挂起")
        release_held("/api/v1/site-probes/runs", probe_runs_payload())
        skeleton_page.locator(
            f'.site-probe-runs-panel [data-run-row="{first_run_id}"]'
        ).wait_for(timeout=10_000)
    finally:
        skeleton_page.close()
    probe_page.locator('[data-site-probe-tab="runs"]').click()
    runs_panel = probe_page.locator(".site-probe-runs-panel")
    runs_table = runs_panel.locator(".site-probe-runs-table")
    runs_panel.locator(f'[data-run-row="{first_run_id}"]').wait_for(timeout=10_000)
    if "可重试 1" not in runs_panel.locator(f'[data-run-row="{first_run_id}"]').inner_text():
        raise AssertionError("拨测记录未显示可重试数量")
    if "轮次记录" not in runs_panel.inner_text() and "拨测记录" not in runs_panel.inner_text():
        raise AssertionError("拨测记录页内容异常")
    assert_table_baseline(probe_page, ".site-probe-runs-table")
    assert_table_toolbar_polish(
        ".site-probe-runs-toolbar",
        "拨测记录工具栏",
        expected_search_label="搜索记录",
    )
    if "共 " not in runs_panel.locator(".site-probe-runs-footer").inner_text():
        raise AssertionError(
            f"拨测记录表尾应承担结果计数: {runs_panel.locator('.site-probe-runs-footer').inner_text()}"
        )
    shared_info = probe_page.evaluate(
        """() => {
          const table = document.querySelector('.site-probe-runs-panel table.site-probe-runs-table');
          if (!table) return { error: 'missing-table' };
          const ths = [...table.querySelectorAll('thead th')];
          const dataThs = ths.filter((th) => th.hasAttribute('data-column-key'));
          const rows = [...table.querySelectorAll('tbody tr')];
          const firstRow = rows[0];
          const firstDataTd = firstRow
            ? [...firstRow.querySelectorAll('td')].find(
                (td) => !td.classList.contains('filler-cell') && !td.classList.contains('sticky-action')
              )
            : null;
          const actionHeader = ths[ths.length - 1];
          const actionWidths = rows.map((row) => {
            const cell = row.querySelector('td.sticky-action');
            return cell ? Math.round(cell.getBoundingClientRect().width) : 0;
          });
          return {
            tableClass: table.className,
            labels: dataThs.map((th) => th.querySelector('.th-label')?.textContent?.trim() || th.textContent.trim()),
            sortButtonCount: table.querySelectorAll('thead .th-sort').length,
            sortHeaders: dataThs.map((th) => ({
              key: th.dataset.columnKey,
              hasSort: Boolean(th.querySelector('.th-sort')),
              ariaSort: th.getAttribute('aria-sort'),
            })),
            resizerCount: table.querySelectorAll('thead .col-resizer').length,
            columnKeyCount: table.querySelectorAll('colgroup col[data-column-key]').length,
            fillerBodyCount: table.querySelectorAll('tbody td.filler-cell').length,
            trailingColumnCount: table.querySelectorAll('colgroup col:not([data-column-key])').length,
            actionHeaderText: actionHeader ? actionHeader.textContent.trim() : '',
            actionHeaderPosition: actionHeader ? getComputedStyle(actionHeader).position : '',
            actionCellPositions: rows.map((row) => getComputedStyle(row.querySelector('td.sticky-action')).position),
            actionWidths,
            rowHeights: rows.map((row) => Math.round(row.getBoundingClientRect().height)),
            dataCellWhiteSpace: firstDataTd ? getComputedStyle(firstDataTd).whiteSpace : '',
            dataCellTextOverflow: firstDataTd ? getComputedStyle(firstDataTd).textOverflow : '',
            firstCellTitle: firstDataTd ? firstDataTd.getAttribute('title') : null,
            startedSort: dataThs.find((th) => th.dataset.columnKey === 'started_at')?.getAttribute('aria-sort'),
            toolbarSelectCount: document.querySelectorAll('.site-probe-runs-toolbar select').length,
          };
        }"""
    )
    expected_run_headers = [
        "开始时间",
        "结束时间",
        "触发",
        "重试来源",
        "状态",
        "范围",
        "目标数",
        "正常",
        "疑似停止解析",
        "解析异常",
        "无法访问",
        "HTTP 状态异常",
        "探测失败",
        "出口",
        "出口覆盖",
        "探测方式",
        "判定标准",
        "并发",
        "DoH",
        "耗时",
        "可重试",
    ]
    sort_headers = shared_info.get("sortHeaders", [])
    if (
        shared_info.get("error")
        or "records-table" not in shared_info.get("tableClass", "")
        or shared_info.get("labels") != expected_run_headers
        or shared_info.get("sortButtonCount") != len(expected_run_headers)
        or any(not header.get("hasSort") for header in sort_headers)
        or any(header.get("ariaSort") is None for header in sort_headers)
        or any(
            header.get("ariaSort") != "none"
            for header in sort_headers
            if header.get("key") != "started_at"
        )
        or not any(
            header.get("key") == "started_at"
            and header.get("ariaSort") == "descending"
            for header in sort_headers
        )
        or shared_info.get("resizerCount") != len(expected_run_headers)
        or shared_info.get("columnKeyCount") != len(expected_run_headers)
        or shared_info.get("fillerBodyCount") != len(shared_info.get("rowHeights", []))
        or shared_info.get("trailingColumnCount") != 2
        or shared_info.get("actionHeaderText") != "操作"
        or shared_info.get("actionHeaderPosition") != "sticky"
        or any(position != "sticky" for position in shared_info.get("actionCellPositions", []))
        or any(abs(width - 196) > 1.5 for width in shared_info.get("actionWidths", []))
        or any(abs(height - 44) > 1.5 for height in shared_info.get("rowHeights", []))
        or shared_info.get("dataCellWhiteSpace") != "nowrap"
        or shared_info.get("dataCellTextOverflow") != "ellipsis"
        or not shared_info.get("firstCellTitle")
        or shared_info.get("startedSort") != "descending"
        or shared_info.get("toolbarSelectCount") != 0
    ):
        raise AssertionError(f"拨测记录表共享基线与单字段列异常: {shared_info}")
    first_run_buttons = [
        text.strip()
        for text in runs_panel.locator(
            f'[data-run-row="{first_run_id}"] .site-probe-actions button'
        ).all_text_contents()
    ]
    if first_run_buttons != ["详情", "重试"]:
        raise AssertionError(f"拨测记录行操作按钮异常: {first_run_buttons}")

    def sort_run_ids(sort_field: str, order: str) -> list[str]:
        summaries = probe_run_summaries()
        if sort_field == "started_at":
            if order == "asc":
                summaries.sort(
                    key=lambda item: (item["started_at"], item["run_id"])
                )
        else:
            summaries.sort(
                key=lambda item: probe_run_sort_value(item, sort_field),
                reverse=order == "desc",
            )
        return [item["run_id"] for item in summaries]

    def wait_run_order(expected_ids: list[str]) -> None:
        probe_page.wait_for_function(
            "(ids) => JSON.stringify([...document.querySelectorAll('.site-probe-runs-panel [data-run-row]')].map((el) => el.dataset.runRow)) === JSON.stringify(ids)",
            arg=expected_ids,
            timeout=5_000,
        )

    with probe_page.expect_request(
        lambda req: "/api/v1/site-probes/runs?" in req.url
        and "sort=started_at" in req.url
        and "order=asc" in req.url
    ):
        runs_table.locator(
            'th[data-column-key="started_at"] .th-sort'
        ).click()
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-runs-panel th[data-column-key=\"started_at\"]')?.getAttribute('aria-sort') === 'ascending'",
        timeout=5_000,
    )
    wait_run_order(sort_run_ids("started_at", "asc"))

    elapsed_header = runs_table.locator('th[data-column-key="elapsed_ms"]')
    with probe_page.expect_request(
        lambda req: "/api/v1/site-probes/runs?" in req.url
        and "sort=elapsed_ms" in req.url
        and "order=asc" in req.url
    ):
        elapsed_header.locator(".th-sort").click()
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-runs-panel th[data-column-key=\"elapsed_ms\"]')?.getAttribute('aria-sort') === 'ascending'",
        timeout=5_000,
    )
    wait_run_order(sort_run_ids("elapsed_ms", "asc"))
    with probe_page.expect_request(
        lambda req: "/api/v1/site-probes/runs?" in req.url
        and "sort=elapsed_ms" in req.url
        and "order=desc" in req.url
    ):
        elapsed_header.locator(".th-sort").click()
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-runs-panel th[data-column-key=\"elapsed_ms\"]')?.getAttribute('aria-sort') === 'descending'",
        timeout=5_000,
    )
    wait_run_order(sort_run_ids("elapsed_ms", "desc"))

    ok_header = runs_table.locator('th[data-column-key="ok"]')
    with probe_page.expect_request(
        lambda req: "/api/v1/site-probes/runs?" in req.url
        and "sort=ok" in req.url
        and "order=asc" in req.url
    ):
        ok_header.locator(".th-sort").click()
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-runs-panel th[data-column-key=\"ok\"]')?.getAttribute('aria-sort') === 'ascending'",
        timeout=5_000,
    )
    wait_run_order(sort_run_ids("ok", "asc"))
    with probe_page.expect_request(
        lambda req: "/api/v1/site-probes/runs?" in req.url
        and "sort=ok" in req.url
        and "order=desc" in req.url
    ):
        ok_header.locator(".th-sort").click()
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-runs-panel th[data-column-key=\"ok\"]')?.getAttribute('aria-sort') === 'descending'",
        timeout=5_000,
    )
    wait_run_order(sort_run_ids("ok", "desc"))

    reset_sort_button = runs_panel.get_by_role("button", name="重置排序")
    if reset_sort_button.count() != 1:
        raise AssertionError("非默认排序时应显示重置排序按钮")
    reset_sort_button.click()
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-runs-panel th[data-column-key=\"started_at\"]')?.getAttribute('aria-sort') === 'descending'",
        timeout=5_000,
    )
    wait_run_order(sort_run_ids("started_at", "desc"))
    if runs_panel.get_by_role("button", name="重置排序").count() != 0:
        raise AssertionError("恢复默认排序后重置排序按钮应隐藏")

    started_resizer = runs_table.locator('.col-resizer[data-column="started_at"]')
    started_resizer.focus()
    probe_page.keyboard.press("ArrowRight")
    wait_for_layout(probe_page)
    probe_page.wait_for_function(
        "JSON.parse(localStorage.getItem('cf-site-probe-runs-cols') || '{}').widths?.started_at === 140",
        timeout=5_000,
    )
    resized_store = json.loads(
        probe_page.evaluate("localStorage.getItem('cf-site-probe-runs-cols')")
    )
    if (
        resized_store["widths"]["started_at"] != 140
        or resized_store["widths"]["finished_at"] != 132
    ):
        raise AssertionError(f"拨测记录表列宽键盘调整异常: {resized_store}")
    started_resizer.focus()
    probe_page.keyboard.press("Enter")
    wait_for_layout(probe_page)
    probe_page.wait_for_function(
        "JSON.parse(localStorage.getItem('cf-site-probe-runs-cols') || '{}').widths?.started_at === 132",
        timeout=5_000,
    )

    display_trigger = runs_panel.locator("[data-table-display-trigger]")
    display_trigger.click()
    display_panel = probe_page.locator(".popover-panel.display-panel")
    display_panel.wait_for(state="visible", timeout=5_000)
    if [
        text.strip() for text in display_panel.locator("[role=tab]").all_text_contents()
    ] != ["显示列", "列顺序", "列宽"]:
        raise AssertionError("拨测记录表显示选项页签异常")
    end_checkbox = display_panel.locator(
        ".display-item", has_text="结束时间"
    ).locator("input[type=checkbox]")
    end_checkbox.uncheck()
    probe_page.wait_for_function(
        "() => !Array.from(document.querySelectorAll('.site-probe-runs-panel thead th .th-label')).some((el) => el.textContent?.trim() === '结束时间')"
        " && JSON.parse(localStorage.getItem('cf-site-probe-runs-cols') || '{}').columns?.finished_at === false",
        timeout=5_000,
    )
    end_checkbox.check()
    probe_page.wait_for_function(
        "() => Array.from(document.querySelectorAll('.site-probe-runs-panel thead th .th-label')).some((el) => el.textContent?.trim() === '结束时间')",
        timeout=5_000,
    )
    display_panel.get_by_role("tab", name="列宽", exact=True).click()
    display_panel.locator('[data-display-fit-column="probe_mode"]').click()
    wait_for_layout(probe_page)
    probe_page.wait_for_function(
        "document.querySelector('.display-panel [role=status]')?.textContent?.includes('探测方式')",
        timeout=5_000,
    )
    fitted_store = json.loads(
        probe_page.evaluate("localStorage.getItem('cf-site-probe-runs-cols')")
    )
    fitted_width = fitted_store["widths"]["probe_mode"]
    fitted_header = runs_table.locator(
        'thead th[data-column-key="probe_mode"]'
    )
    if (
        abs(round(fitted_header.bounding_box()["width"]) - fitted_width) > 1
        or not (120 <= fitted_width <= 340)
        or f"{fitted_width}px"
        not in display_panel.locator('[data-display-width-key="probe_mode"]').inner_text()
        or "已按当前页内容将“探测方式”列宽设为"
        not in display_panel.locator("[role=status]").inner_text()
    ):
        raise AssertionError(f"拨测记录表单列最适合列宽异常: {fitted_width}")
    display_panel.get_by_role("button", name="恢复默认列宽", exact=True).click()
    wait_for_layout(probe_page)
    if (
        abs(fitted_header.bounding_box()["width"] - 176) > 1
        or not display_panel.get_by_role(
            "button", name="恢复默认列宽", exact=True
        ).is_disabled()
    ):
        raise AssertionError("拨测记录表恢复默认列宽失败")
    display_panel.get_by_role("tab", name="列顺序", exact=True).click()
    display_panel.get_by_role("button", name="下移开始时间", exact=True).click()
    wait_for_layout(probe_page)
    order_keys = runs_table.locator(
        "thead th[data-column-key]"
    ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
    if order_keys[:2] != ["finished_at", "started_at"]:
        raise AssertionError(f"拨测记录表列顺序调整异常: {order_keys}")
    display_panel.get_by_role("button", name="恢复默认列顺序", exact=True).click()
    wait_for_layout(probe_page)
    default_order_keys = runs_table.locator(
        "thead th[data-column-key]"
    ).evaluate_all("(els) => els.map((el) => el.dataset.columnKey)")
    if default_order_keys[:2] != ["started_at", "finished_at"]:
        raise AssertionError(f"拨测记录表列顺序恢复异常: {default_order_keys}")
    display_panel.get_by_role("button", name="完成", exact=True).click()
    display_panel.wait_for(state="detached", timeout=5_000)

    runs_panel.locator("[data-table-display-trigger]").click()
    display_panel = probe_page.locator(".popover-panel.display-panel")
    display_panel.wait_for(state="visible", timeout=5_000)
    display_panel.locator(
        ".display-item", has_text="结束时间"
    ).locator("input[type=checkbox]").uncheck()
    probe_page.wait_for_function(
        "JSON.parse(localStorage.getItem('cf-site-probe-runs-cols') || '{}').columns?.finished_at === false",
        timeout=5_000,
    )
    display_panel.get_by_role("button", name="完成", exact=True).click()
    display_panel.wait_for(state="detached", timeout=5_000)
    probe_page.reload(wait_until="domcontentloaded")
    runs_panel = probe_page.locator(".site-probe-runs-panel")
    runs_table = runs_panel.locator(".site-probe-runs-table")
    runs_table.locator(f'[data-run-row="{first_run_id}"]').wait_for(timeout=10_000)
    if runs_table.locator("thead th .th-label", has_text="结束时间").count() != 0:
        raise AssertionError("隐藏列刷新后未保持")
    runs_panel.locator("[data-table-display-trigger]").click()
    display_panel = probe_page.locator(".popover-panel.display-panel")
    display_panel.wait_for(state="visible", timeout=5_000)
    restored_checkbox = display_panel.locator(
        ".display-item", has_text="结束时间"
    ).locator("input[type=checkbox]")
    if restored_checkbox.is_checked():
        raise AssertionError("隐藏列刷新后勾选状态未保持")
    restored_checkbox.check()
    probe_page.wait_for_function(
        "() => Array.from(document.querySelectorAll('.site-probe-runs-panel thead th .th-label')).some((el) => el.textContent?.trim() === '结束时间')",
        timeout=5_000,
    )
    display_panel.get_by_role("button", name="完成", exact=True).click()
    display_panel.wait_for(state="detached", timeout=5_000)

    run_total = len(probe_run_summaries())
    runs_panel.get_by_label("搜索拨测记录").fill("shop.example.net")
    probe_page.wait_for_function(
        f"document.querySelectorAll('.site-probe-runs-panel [data-run-row]').length === 1 && !!document.querySelector('.site-probe-runs-panel [data-run-row=\"{first_run_id}\"]')",
        timeout=5_000,
    )
    runs_bar = runs_panel.locator("[data-active-filter-bar]")
    if (
        "搜索：shop.example.net" not in runs_bar.inner_text()
        or f"筛选后 1 / 全部 {run_total} 条记录" not in runs_bar.inner_text()
        or f"筛选前 {run_total} 条"
        not in runs_panel.locator(".site-probe-runs-footer").inner_text()
    ):
        raise AssertionError(
            f"拨测记录搜索筛选条或表尾计数异常: {runs_bar.inner_text()}"
        )
    runs_bar.get_by_role(
        "button", name="移除筛选：搜索 shop.example.net", exact=True
    ).click()
    probe_page.wait_for_function(
        "document.querySelectorAll('.site-probe-runs-panel [data-run-row]').length >= 2 && !document.querySelector('.site-probe-runs-panel [data-active-filter-bar]')",
        timeout=5_000,
    )
    runs_panel.locator(".site-probe-runs-toolbar .filter-trigger").click()
    runs_filter_panel = probe_page.locator(".popover-panel.filter-conditions-panel")
    runs_filter_panel.wait_for(state="visible", timeout=5_000)
    condition_row = runs_filter_panel.locator(".filter-condition-row").first
    if (
        condition_row.locator(".filter-condition-field").input_value() != "status"
        or condition_row.locator(".filter-condition-operator").input_value() != "equals"
    ):
        raise AssertionError("拨测记录条件筛选字段或操作符异常")
    condition_row.locator(".filter-condition-value").select_option("interrupted")
    runs_filter_panel.get_by_role("button", name="应用筛选", exact=True).click()
    runs_filter_panel.wait_for(state="detached", timeout=5_000)
    probe_page.wait_for_function(
        "document.querySelector('.site-probe-runs-panel')?.textContent?.includes('没有匹配的拨测记录')",
        timeout=5_000,
    )
    runs_bar = runs_panel.locator("[data-active-filter-bar]")
    if (
        "状态 等于 已中断" not in runs_bar.inner_text()
        or f"筛选后 0 / 全部 {run_total} 条记录" not in runs_bar.inner_text()
        or runs_panel.locator(".site-probe-runs-toolbar .filter-trigger-count")
        .inner_text()
        .strip()
        != "1"
    ):
        raise AssertionError(f"拨测记录状态筛选筛选条异常: {runs_bar.inner_text()}")
    runs_empty = runs_panel.locator(".empty-state")
    if "清除全部筛选" not in runs_empty.inner_text():
        raise AssertionError("拨测记录无匹配空态缺少清除全部筛选按钮")
    runs_empty.get_by_role("button", name="清除全部筛选", exact=True).click()
    probe_page.wait_for_function(
        "document.querySelectorAll('.site-probe-runs-panel [data-run-row]').length >= 2 && !document.querySelector('.site-probe-runs-panel [data-active-filter-bar]')",
        timeout=5_000,
    )
    if runs_panel.locator(".site-probe-runs-toolbar .filter-trigger-count").count() != 0:
        raise AssertionError("清除筛选后条件计数不应残留")
    runs_panel.locator(f'[data-run-open="{single_run_id}"]').wait_for(timeout=5_000)

    runs_panel.get_by_label("搜索拨测记录").fill(single_run_id)
    probe_page.wait_for_function(
        f"document.querySelectorAll('.site-probe-runs-panel [data-run-row]').length === 1 && !!document.querySelector('.site-probe-runs-panel [data-run-row=\"{single_run_id}\"]')",
        timeout=5_000,
    )
    runs_panel.get_by_role("button", name="清空记录搜索", exact=True).click()
    probe_page.wait_for_function(
        "document.querySelectorAll('.site-probe-runs-panel [data-run-row]').length >= 2",
        timeout=5_000,
    )

    site_probe_state["runs_list_fail_remaining"] = 2
    expected_resource_errors["remaining"] += 2
    runs_panel.get_by_role("button", name="刷新拨测记录", exact=True).click()
    refresh_error = runs_panel.locator(".error-inline")
    refresh_error.wait_for(state="visible", timeout=5_000)
    if (
        "刷新拨测记录失败，显示上次结果" not in refresh_error.inner_text()
        or "模拟读取拨测记录失败" not in refresh_error.inner_text()
        or runs_panel.locator(f'[data-run-row="{first_run_id}"]').count() != 1
    ):
        raise AssertionError(
            f"拨测记录刷新失败提示或旧结果保留异常: {refresh_error.inner_text()}"
        )
    refresh_error.get_by_role("button", name="重试", exact=True).click()
    refresh_error.wait_for(state="detached", timeout=5_000)
    if runs_panel.locator(f'[data-run-row="{first_run_id}"]').count() != 1:
        raise AssertionError("拨测记录重试成功后记录丢失")

    site_probe_state["runs_list_fail_remaining"] = 2
    runs_error_page = browser.new_page(viewport={"width": 1440, "height": 900})
    try:
        runs_error_page.route("**/api/v1/**", api)
        runs_error_page.goto(base + "/probes?tab=runs", wait_until="domcontentloaded")
        runs_error_panel = runs_error_page.locator(".site-probe-runs-panel")
        runs_error_panel.wait_for(timeout=10_000)
        error_empty = runs_error_panel.locator(".empty-state")
        error_empty.wait_for(timeout=10_000)
        error_empty_text = error_empty.inner_text()
        if (
            "拨测记录加载失败" not in error_empty_text
            or "模拟读取拨测记录失败" not in error_empty_text
        ):
            raise AssertionError(f"拨测记录首次加载失败空态异常: {error_empty_text}")
        error_empty.get_by_role("button", name="重试", exact=True).click()
        runs_error_panel.locator(f'[data-run-row="{first_run_id}"]').wait_for(
            timeout=10_000
        )
    finally:
        runs_error_page.close()
    site_probe_state["runs_list_fail_remaining"] = 0

    # 删除站点后，单站轮次详情仍保留 file.example.com
    runs_panel.locator(f'[data-run-open="{single_run_id}"]').click()
    probe_page.wait_for_selector(".site-probe-run-detail-modal", timeout=10_000)
    run_detail = probe_page.locator(".site-probe-run-detail-modal")
    run_detail.locator('[data-run-item="file.example.com"]').wait_for(timeout=5_000)
    run_detail.locator("header button[aria-label='关闭']").click()
    probe_page.wait_for_selector(".site-probe-run-detail-modal", state="detached", timeout=5_000)

    # 打开首轮详情：元信息、筛选、导出全部/所选、重试
    run_detail_host_default_width = None
    run_detail_host_persisted_width = None
    runs_panel.locator(f'[data-run-open="{first_run_id}"]').click()
    probe_page.wait_for_selector(".site-probe-run-detail-modal", timeout=10_000)
    run_detail = probe_page.locator(".site-probe-run-detail-modal")
    run_detail.locator(".site-probe-dialog-loading").wait_for(
        state="detached", timeout=10_000
    )
    detail_text = run_detail.inner_text()
    if (
        "拨测记录详情" not in detail_text
        or "重试失败/未完成（1）" not in detail_text
        or "基准判定标准" not in detail_text
        or "仅 HTTP 200（严格）" not in detail_text
        or "HTTP 状态异常 0" not in detail_text
    ):
        raise AssertionError(f"轮次详情缺少元信息、判定标准或重试入口: {detail_text[:300]}")
    if "判定标准" not in run_detail.locator(
        ".site-probe-run-items-table thead"
    ).inner_text():
        raise AssertionError("轮次详情逐项表缺少判定标准列")
    if run_detail.locator("[data-run-item]").count() != 5:
        raise AssertionError("轮次详情项数量异常")
    assert_run_detail_table_baseline(run_detail)

    # 最小列宽下表头文案/排序图标与把手仍不重叠、单元格不越界
    run_detail_resizers = run_detail.locator(
        ".site-probe-run-items-table thead .col-resizer"
    )
    if run_detail_resizers.count() != 6:
        raise AssertionError("轮次详情表缺少 6 个共享列宽把手")
    for index in range(run_detail_resizers.count()):
        run_detail_resizers.nth(index).focus()
        probe_page.keyboard.press("Home")
    wait_for_layout(probe_page)
    assert_run_detail_table_baseline(
        run_detail, label="轮次详情逐项表（最小列宽）"
    )
    for index in range(run_detail_resizers.count()):
        run_detail_resizers.nth(index).focus()
        probe_page.keyboard.press("Enter")
    wait_for_layout(probe_page)

    def run_detail_col_widths() -> dict[str, float]:
        return probe_page.evaluate(
            """() => Object.fromEntries(
              [...document.querySelectorAll(
                '.site-probe-run-detail-modal .site-probe-run-items-table colgroup col[data-column-key]'
              )].map((col) => [col.dataset.columnKey, parseFloat(col.style.width)])
            )"""
        )

    def run_detail_stored_widths() -> dict[str, float]:
        raw = probe_page.evaluate(
            "JSON.parse(localStorage.getItem('cf-site-probe-run-items-cols') || '{}')"
        )
        return (raw or {}).get("widths") or {}

    base_widths = run_detail_col_widths()
    run_detail_host_default_width = base_widths.get("host")
    host_resizer = run_detail.locator(
        '.site-probe-run-items-table .col-resizer[data-column="host"]'
    )
    host_resizer.focus()
    probe_page.keyboard.press("ArrowRight")
    wait_for_layout(probe_page)
    widened_widths = run_detail_col_widths()
    if abs(widened_widths["host"] - base_widths["host"] - 8) > 0.5:
        raise AssertionError(
            f"轮次详情列宽键盘调整异常: {base_widths} -> {widened_widths}"
        )
    changed_cols = [
        key
        for key, value in widened_widths.items()
        if key != "host" and abs(value - base_widths[key]) > 0.1
    ]
    if changed_cols:
        raise AssertionError(f"轮次详情列宽调整改动了非目标列: {changed_cols}")
    stored_widened = run_detail_stored_widths()
    if abs(stored_widened.get("host", 0) - widened_widths["host"]) > 0.5:
        raise AssertionError(
            f"轮次详情列宽未写入 localStorage: {stored_widened} / {widened_widths}"
        )
    host_resizer.focus()
    probe_page.keyboard.press("Enter")
    wait_for_layout(probe_page)
    restored_widths = run_detail_col_widths()
    if abs(restored_widths["host"] - base_widths["host"]) > 0.5:
        raise AssertionError(
            f"轮次详情 Enter 恢复默认列宽失败: {restored_widths} / {base_widths}"
        )
    host_resizer.dblclick()
    wait_for_layout(probe_page)
    fitted_widths = run_detail_col_widths()
    fitted_host_width = fitted_widths["host"]
    if not (120 <= fitted_host_width <= 420):
        raise AssertionError(f"轮次详情列宽自适应结果超出范围: {fitted_host_width}")
    stored_fitted = run_detail_stored_widths()
    if abs(stored_fitted.get("host", 0) - fitted_host_width) > 0.5:
        raise AssertionError(
            f"轮次详情列宽自适应未写入 localStorage: {stored_fitted} / {fitted_widths}"
        )
    if run_detail_aria_sort()["序号"] != "ascending":
        raise AssertionError("轮次详情列宽双击自适应误触了排序")
    run_detail_host_persisted_width = fitted_host_width

    # 表头排序：默认序号升序、两态切换、重置与勾选/序号稳定
    initial_hosts = [item["host"] for item in first_run["items"]]
    if run_detail_host_order() != initial_hosts:
        raise AssertionError("轮次详情默认顺序未按原始运行项排列")
    original_index_by_host = {
        item["host"]: index for index, item in enumerate(first_run["items"])
    }
    initial_seqs = probe_page.evaluate(
        """() => Object.fromEntries(
          [...document.querySelectorAll(
            '.site-probe-run-detail-modal .site-probe-run-items-table tbody tr[data-run-item]'
          )].map((row) => [
            row.getAttribute('data-run-item'),
            Number(row.children[1]?.textContent?.trim()),
          ])
        )"""
    )
    if any(
        initial_seqs.get(host) != index + 1
        for host, index in original_index_by_host.items()
    ):
        raise AssertionError(f"轮次详情逐项序号异常: {initial_seqs}")

    def click_run_detail_sort(label_text: str) -> None:
        button = run_detail.locator(
            ".site-probe-run-items-table thead .th-sort", has_text=label_text
        ).first
        button.click()

    selected_host = "probe.example.org"
    run_detail.locator(
        f'input[aria-label="选择轮次项 {selected_host}"]'
    ).check()
    click_run_detail_sort("站点")
    hosts_asc = sorted(initial_hosts, key=str.lower)
    wait_run_detail_host_order(hosts_asc)
    aria = run_detail_aria_sort()
    if aria["站点"] != "ascending" or aria["序号"] != "none":
        raise AssertionError(f"轮次详情站点升序 aria-sort 异常: {aria}")
    if run_detail.locator("[data-run-sort-reset]").count() != 1:
        raise AssertionError("轮次详情非默认排序未显示重置排序按钮")
    assert_table_toolbar_polish(
        ".site-probe-run-toolbar",
        "轮次详情工具栏（排序中）",
        expected_search_label="搜索轮次项",
        expect_result_count=True,
    )
    if not run_detail.locator(
        f'input[aria-label="选择轮次项 {selected_host}"]'
    ).is_checked():
        raise AssertionError("轮次详情排序后勾选状态丢失")
    sorted_seqs = probe_page.evaluate(
        """() => Object.fromEntries(
          [...document.querySelectorAll(
            '.site-probe-run-detail-modal .site-probe-run-items-table tbody tr[data-run-item]'
          )].map((row) => [
            row.getAttribute('data-run-item'),
            Number(row.children[1]?.textContent?.trim()),
          ])
        )"""
    )
    if any(
        sorted_seqs.get(host) != index + 1
        for host, index in original_index_by_host.items()
    ):
        raise AssertionError(f"轮次详情排序后序号被改写: {sorted_seqs}")
    click_run_detail_sort("站点")
    hosts_desc = list(reversed(hosts_asc))
    wait_run_detail_host_order(hosts_desc)
    aria = run_detail_aria_sort()
    if aria["站点"] != "descending":
        raise AssertionError(f"轮次详情站点降序 aria-sort 异常: {aria}")
    run_detail.locator("[data-run-sort-reset]").click()
    wait_run_detail_host_order(initial_hosts)
    aria = run_detail_aria_sort()
    if aria["序号"] != "ascending" or aria["站点"] != "none":
        raise AssertionError(f"轮次详情重置排序后 aria-sort 异常: {aria}")
    if run_detail.locator("[data-run-sort-reset]").count() != 0:
        raise AssertionError("轮次详情重置排序后仍显示重置排序按钮")
    run_detail.locator(
        f'input[aria-label="选择轮次项 {selected_host}"]'
    ).uncheck()

    for label_text in ("状态", "结论与原因", "生效出口 / 方式 / 判定标准"):
        click_run_detail_sort(label_text)
        aria = run_detail_aria_sort()
        if aria[label_text] != "ascending" or aria["序号"] != "none":
            raise AssertionError(f"轮次详情 {label_text} 升序 aria-sort 异常: {aria}")
        run_detail.locator("[data-run-sort-reset]").click()
        wait_run_detail_host_order(initial_hosts)
    click_run_detail_sort("序号")
    if run_detail_aria_sort()["序号"] != "descending":
        raise AssertionError("轮次详情序号列无法切换降序")
    run_detail.locator("[data-run-sort-reset]").click()
    wait_run_detail_host_order(initial_hosts)

    def run_item_elapsed_ms(item: dict) -> float | None:
        result = item.get("result")
        if not result:
            return None
        elapsed = result.get("elapsed_ms")
        if isinstance(elapsed, (int, float)):
            return float(elapsed)
        total = 0.0
        dns = result.get("dns") or {}
        if dns.get("status") != "skipped":
            total += float(dns.get("elapsed_ms") or 0)
        robots = result.get("robots") or {}
        if not robots.get("skipped"):
            total += float(robots.get("elapsed_ms") or 0)
        home = result.get("home") or {}
        if not home.get("skipped"):
            total += float(home.get("elapsed_ms") or 0)
        return total

    elapsed_defined = [
        (index, item["host"], run_item_elapsed_ms(item))
        for index, item in enumerate(first_run["items"])
        if run_item_elapsed_ms(item) is not None
    ]
    elapsed_missing = [
        item["host"]
        for item in first_run["items"]
        if run_item_elapsed_ms(item) is None
    ]
    elapsed_asc_hosts = [
        host
        for _, host, _ in sorted(elapsed_defined, key=lambda row: (row[2], row[0]))
    ] + elapsed_missing
    elapsed_desc_hosts = [
        host
        for _, host, _ in sorted(
            elapsed_defined, key=lambda row: (-row[2], row[0])
        )
    ] + elapsed_missing
    click_run_detail_sort("耗时")
    wait_run_detail_host_order(elapsed_asc_hosts)
    if run_detail_aria_sort()["耗时"] != "ascending":
        raise AssertionError("轮次详情耗时升序 aria-sort 异常")
    click_run_detail_sort("耗时")
    wait_run_detail_host_order(elapsed_desc_hosts)
    if run_detail_aria_sort()["耗时"] != "descending":
        raise AssertionError("轮次详情耗时降序 aria-sort 异常")
    run_detail.locator("[data-run-sort-reset]").click()
    wait_run_detail_host_order(initial_hosts)

    run_detail.get_by_label("搜索轮次项").fill("probe")
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-run-item]').length === 1", timeout=5_000
    )
    run_detail.get_by_label("轮次项类型筛选").select_option("retryable")
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-run-item]').length === 1", timeout=5_000
    )
    run_detail.locator('input[aria-label="选择轮次项 probe.example.org"]').check()
    with probe_page.expect_download() as selected_download_info:
        run_detail.locator("[data-run-export-selected]").click()
    selected_download = selected_download_info.value
    if (
        f"site_probe_run_{first_run_id}_selected_" not in selected_download.suggested_filename
        or not selected_download.suggested_filename.endswith(".csv")
    ):
        raise AssertionError(f"轮次所选导出文件名异常: {selected_download.suggested_filename}")
    with open(selected_download.path(), encoding="utf-8-sig", newline="") as fh:
        selected_rows = list(csv.DictReader(fh))
    if len(selected_rows) != 1 or selected_rows[0]["host"] != "probe.example.org":
        raise AssertionError(f"轮次所选导出内容异常: {selected_rows}")
    if (
        "total_elapsed_ms" not in selected_rows[0]
        or "timing_summary" not in selected_rows[0]
        or selected_rows[0]["total_elapsed_ms"] != "42"
        or selected_rows[0].get("ok_standard") != "http_200"
    ):
        raise AssertionError(f"轮次导出缺少耗时或判定标准字段: {selected_rows[0]}")
    if "耗时" not in run_detail.locator(
        ".site-probe-run-items-table thead"
    ).inner_text():
        raise AssertionError("轮次详情表头缺少耗时列")
    run_detail.get_by_label("搜索轮次项").fill("")
    run_detail.get_by_label("轮次项类型筛选").select_option("all")
    with probe_page.expect_download() as all_download_info:
        run_detail.locator("[data-run-export-all]").click()
    all_download = all_download_info.value
    if f"site_probe_run_{first_run_id}_all_" not in all_download.suggested_filename:
        raise AssertionError(f"轮次全部导出文件名异常: {all_download.suggested_filename}")
    with open(all_download.path(), encoding="utf-8-sig", newline="") as fh:
        all_rows = list(csv.DictReader(fh))
    if len(all_rows) != 5:
        raise AssertionError(f"轮次全部导出条数异常: {len(all_rows)}")

    # 弹窗窄屏：弹窗不超视口、表格仅容器内横滚、页面无横向溢出且表头仍吸顶
    for mobile_width in (390, 320):
        probe_page.set_viewport_size({"width": mobile_width, "height": 900})
        wait_for_layout(probe_page)
        mobile_overflow = probe_page.evaluate(
            "document.documentElement.scrollWidth - window.innerWidth"
        )
        if mobile_overflow > 1:
            raise AssertionError(
                f"{mobile_width} 轮次详情弹窗页面横向溢出 {mobile_overflow}px"
            )
        mobile_layout = probe_page.evaluate(
            """() => {
              const modal = document.querySelector('.site-probe-run-detail-modal');
              const wrap = document.querySelector(
                '.site-probe-run-detail-modal .site-probe-run-items-wrap'
              );
              const table = wrap?.querySelector('table.site-probe-run-items-table');
              if (!modal || !wrap || !table) return { error: 'missing' };
              const modalBox = modal.getBoundingClientRect();
              wrap.scrollTop = 40;
              const wrapBox = wrap.getBoundingClientRect();
              const header = table.querySelector('thead th');
              const headerBox = header?.getBoundingClientRect();
              return {
                modalLeft: modalBox.left,
                modalRight: modalBox.right,
                wrapClientWidth: wrap.clientWidth,
                wrapScrollWidth: wrap.scrollWidth,
                tableWidth: table.getBoundingClientRect().width,
                headerTop: headerBox?.top,
                wrapTop: wrapBox.top,
                headerVisible: Boolean(headerBox && headerBox.height > 0),
              };
            }"""
        )
        if mobile_layout.get("error"):
            raise AssertionError(f"{mobile_width} 轮次详情布局缺失: {mobile_layout}")
        if (
            mobile_layout["modalLeft"] < -1
            or mobile_layout["modalRight"] > mobile_width + 1
            or mobile_layout["wrapScrollWidth"] <= mobile_layout["wrapClientWidth"]
            or mobile_layout["tableWidth"] <= mobile_layout["wrapClientWidth"]
            or not mobile_layout["headerVisible"]
            or abs(mobile_layout["headerTop"] - mobile_layout["wrapTop"]) > 3
        ):
            raise AssertionError(
                f"{mobile_width} 轮次详情弹窗/表格横滚/吸顶异常: {mobile_layout}"
            )
        probe_page.evaluate(
            """() => {
              const wrap = document.querySelector(
                '.site-probe-run-detail-modal .site-probe-run-items-wrap'
              );
              if (wrap) wrap.scrollTop = 0;
            }"""
        )
    probe_page.set_viewport_size({"width": 1440, "height": 1000})
    wait_for_layout(probe_page)

    run_detail.locator("[data-run-retry]").click()
    probe_page.wait_for_selector(".site-probe-run-detail-modal", state="detached", timeout=5_000)
    # 单目标重试进入 single 通道：站点行内反馈，不显示运行面板与开始通知
    if probe_page.locator(".site-probe-run-panel").count() != 0:
        raise AssertionError("单目标重试不应显示页面运行面板")
    if probe_page.locator(".toast", has_text="已创建重试轮次").count() != 0:
        raise AssertionError("单目标重试不应弹出开始通知")
    deadline = time.time() + 10
    while time.time() < deadline:
        latest = site_probe_state["latest_run"]
        if (
            latest
            and latest.get("retry_of") == first_run_id
            and latest.get("status") in {"done", "failed", "cancelled", "interrupted"}
        ):
            break
        probe_page.wait_for_timeout(50)
    retry_run_id = site_probe_state["latest_run"]["run_id"]
    retry_snapshot = site_probe_state["runs"][retry_run_id]["snapshot"]
    if (
        retry_snapshot["retry_of"] != first_run_id
        or retry_snapshot["total"] != 1
        or retry_snapshot.get("lane") != "single"
    ):
        raise AssertionError(f"重试轮次未关联原轮次、通道或数量异常: {retry_snapshot}")
    if (
        retry_snapshot["items"][0]["host"] != "probe.example.org"
        or retry_snapshot["egress_mode"] != "proxy"
        or retry_snapshot["doh_provider"] != "google"
        or retry_snapshot["items"][0]["probe_mode"] != "standard"
    ):
        raise AssertionError(f"重试未沿用冻结参数: {retry_snapshot}")
    if probe_page.locator(".site-probe-run-panel").count() != 0:
        raise AssertionError("单目标重试完成后不应补出运行面板")
    old_run_after = site_probe_state["runs"][first_run_id]["snapshot"]
    if old_run_after["status"] != "done" or old_run_after["total"] != 5:
        raise AssertionError("重试后旧轮次快照被修改")

    # 活动轮次等待态：等待拨测中带点状动画；取消后回到最近结论
    timer.mark("实时拨测状态：等待拨测动画、正在拨测与逐项完成回写。")
    site_probe_state["run_scenario"] = "waiting"
    probe_page.locator("[data-site-probe-run-all]").click()
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="running"]', timeout=10_000
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"shop.example.net\"]')?.getAttribute('data-site-status') === 'pending'",
        timeout=8_000,
    )
    waiting_row = probe_page.locator('[data-site-row="shop.example.net"]')
    if "等待拨测中" not in waiting_row.inner_text():
        raise AssertionError("等待拨测状态文案缺失")
    if waiting_row.locator(".site-probe-status-dots").count() != 1:
        raise AssertionError("等待拨测状态缺少点状动画容器")
    dot_animation = probe_page.evaluate(
        """() => {
          const dot = document.querySelector('[data-site-row="shop.example.net"] .site-probe-status-dots i');
          return dot ? getComputedStyle(dot).animationName : '';
        }"""
    )
    if dot_animation in {"", "none"}:
        raise AssertionError(f"等待拨测状态未应用动画: {dot_animation!r}")
    probe_page.get_by_role("button", name="取消本轮", exact=True).click()
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="cancelled"]', timeout=10_000
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"shop.example.net\"]')?.getAttribute('data-site-status') === 'suspected_suspended'",
        timeout=8_000,
    )
    probe_page.locator("[data-site-probe-run] .site-probe-run-actions button", has_text="关闭").last.click()
    probe_page.wait_for_selector("[data-site-probe-run]", state="detached", timeout=5_000)

    # 取消进行中的轮次 -> 保留已完成结果 -> 查看记录 -> 重试未完成项
    timer.mark("取消轮次与重试未完成项。")
    site_probe_state["run_scenario"] = "hold"
    probe_page.locator('[data-site-probe-tab="sites"]').click()
    probe_page.locator("[data-site-probe-run-all]").click()
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="running"]', timeout=10_000
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-run]')?.textContent?.includes('当前处理')",
        timeout=8_000,
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"shop.example.net\"]')?.getAttribute('data-site-status') === 'running'",
        timeout=8_000,
    )
    running_row = probe_page.locator('[data-site-row="shop.example.net"]')
    if "正在拨测" not in running_row.inner_text():
        raise AssertionError("正在拨测状态文案缺失")
    if running_row.locator(".site-probe-verdict .spin").count() != 1:
        raise AssertionError("正在拨测状态缺少旋转加载动画")
    if (
        probe_page.locator('[data-site-row="example.com"]').get_attribute(
            "data-site-status"
        )
        != "ok"
    ):
        raise AssertionError("活动轮次已完成项未实时显示正常状态")
    if "刚刚" not in probe_page.locator('[data-site-row="example.com"]').inner_text():
        raise AssertionError("活动轮次已完成项未实时更新最近拨测时间")
    cancel_run_id = site_probe_state["active_run_id"]
    if not cancel_run_id:
        raise AssertionError("运行中轮次未记录 active_run_id")
    # 刷新页面从活动快照恢复运行进度
    probe_page.reload(wait_until="domcontentloaded")
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="running"]', timeout=10_000
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-run]')?.textContent?.includes('当前处理')",
        timeout=8_000,
    )
    probe_page.get_by_role("button", name="取消本轮", exact=True).click()
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="cancelled"]', timeout=10_000
    )
    cancelled_text = probe_page.locator("[data-site-probe-run]").inner_text()
    if "取消" not in cancelled_text or "重试失败/未完成（4）" not in cancelled_text:
        raise AssertionError(f"取消轮次面板异常: {cancelled_text[:300]}")
    cancelled_run = site_probe_state["runs"][cancel_run_id]["snapshot"]
    if cancelled_run["status"] != "cancelled" or cancelled_run["processed"] != 1:
        raise AssertionError("取消轮次未保留已完成结果")
    cancelled_items = {item["host"]: item for item in cancelled_run["items"]}
    if cancelled_items["example.com"]["status"] != "done":
        raise AssertionError("取消轮次已完成项状态异常")
    cancelled_host = next(
        host for host, item in cancelled_items.items() if item["status"] == "cancelled"
    )
    if cancelled_items[cancelled_host]["incomplete_reason"] != "已取消，未执行":
        raise AssertionError("取消轮次未完成项缺少原因")
    if site_probe_state["active_run_id"] is not None:
        raise AssertionError("取消后 active_run_id 未清空")
    probe_page.screenshot(path=os.path.join(shots, "site_probes_cancelled_1440.png"))
    probe_page.locator("[data-site-probe-run-view]").click()
    probe_page.wait_for_selector(".site-probe-run-detail-modal", timeout=10_000)
    run_detail = probe_page.locator(".site-probe-run-detail-modal")
    run_detail.locator('[data-run-item-status="cancelled"]').first.wait_for(timeout=5_000)
    if "已取消，未执行" not in run_detail.inner_text():
        raise AssertionError("取消轮次详情缺少未完成原因")
    wait_for_layout(probe_page)
    assert_run_detail_table_baseline(run_detail, label="取消轮次详情逐项表")
    if (
        run_detail_host_persisted_width is not None
        and run_detail_host_default_width is not None
    ):
        reopened_widths = run_detail_col_widths()
        if abs(reopened_widths.get("host", 0) - run_detail_host_persisted_width) > 0.5:
            raise AssertionError(
                f"轮次详情重开后列宽未保持: {reopened_widths} / {run_detail_host_persisted_width}"
            )
        stored_reopened = run_detail_stored_widths()
        if abs(stored_reopened.get("host", 0) - run_detail_host_persisted_width) > 0.5:
            raise AssertionError(
                f"轮次详情重开后存储列宽异常: {stored_reopened}"
            )
        reopened_host_resizer = run_detail.locator(
            '.site-probe-run-items-table .col-resizer[data-column="host"]'
        )
        reopened_host_resizer.focus()
        probe_page.keyboard.press("Enter")
        wait_for_layout(probe_page)
        restored_reopened = run_detail_col_widths()
        if abs(restored_reopened.get("host", 0) - run_detail_host_default_width) > 0.5:
            raise AssertionError(
                f"轮次详情 Enter 恢复默认列宽失败: {restored_reopened} / {run_detail_host_default_width}"
            )
    assert_table_toolbar_polish(
        ".site-probe-run-toolbar",
        "轮次详情工具栏",
        expected_search_label="搜索轮次项",
        expect_result_count=True,
    )
    run_detail.get_by_label("轮次项类型筛选").select_option("unfinished")
    if run_detail.locator("[data-run-item]").count() != 4:
        raise AssertionError("取消轮次未完成项筛选数量异常")
    run_detail.locator("[data-run-retry]").click()
    probe_page.wait_for_selector(".site-probe-run-detail-modal", state="detached", timeout=5_000)
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="done"]', timeout=10_000
    )
    cancel_retry_id = site_probe_state["latest_run"]["run_id"]
    cancel_retry = site_probe_state["runs"][cancel_retry_id]["snapshot"]
    if cancel_retry["retry_of"] != cancel_run_id or cancel_retry["total"] != 4:
        raise AssertionError(f"取消轮次重试异常: {cancel_retry}")

    # 已中断轮次（模拟服务重启恢复）：列表可见、详情原因正确、可重试
    timer.mark("已中断轮次：列表、详情与服务重启原因。")
    probe_page.locator("[data-site-probe-run] .site-probe-run-actions button", has_text="关闭").last.click()
    probe_page.wait_for_selector("[data-site-probe-run]", state="detached", timeout=5_000)
    now_iso = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    done_result = copy.deepcopy(first_run["items"][0]["result"])
    done_result["run_id"] = "sp-interrupted-001"
    done_result["trigger"] = "scheduled"
    interrupted_snapshot = {
        "run_id": "sp-interrupted-001",
        "trigger": "scheduled",
        "status": "interrupted",
        "scope": "all",
        "lane": "batch",
        "egress_mode": "direct",
        "egress_override": "inherit",
        "retry_of": "",
        "doh_provider": "cloudflare",
        "probe_mode": "head",
        "concurrency": 4,
        "total": 2,
        "processed": 1,
        "counts": site_probe_state["runs"][first_run_id]["snapshot"]["counts"].copy(),
        "retryable_count": 1,
        "current_hosts": [],
        "items": [
            {
                "site_id": first_run["items"][0]["site_id"],
                "host": first_run["items"][0]["host"],
                "status": "done",
                "verdict": "ok",
                "result": done_result,
                "egress_mode": "direct",
                "probe_mode": "head",
                "probe_path": "/robots.txt",
                "incomplete_reason": "",
                "retryable": False,
            },
            {
                "site_id": None,
                "host": "interrupted.example.com",
                "status": "cancelled",
                "verdict": "",
                "result": None,
                "egress_mode": "direct",
                "probe_mode": "head",
                "probe_path": "/robots.txt",
                "incomplete_reason": "服务重启中断，未执行",
                "retryable": True,
            },
        ],
        "started_at": (
            datetime.now(timezone.utc) - timedelta(seconds=30)
        ).isoformat(timespec="milliseconds"),
        "finished_at": now_iso,
        "elapsed_ms": 5000,
        "error": "",
        "can_cancel": False,
    }
    for key, value in interrupted_snapshot["counts"].items():
        interrupted_snapshot["counts"][key] = 1 if key == "ok" else 0
    site_probe_state["runs"]["sp-interrupted-001"] = {
        "snapshot": interrupted_snapshot,
        "polls": 0,
        "scenario": "normal",
        "finalized": True,
        "run_id": "sp-interrupted-001",
        "trigger": "scheduled",
        "egress_mode": "direct",
        "egress_override": "inherit",
        "retry_of": "",
        "doh_provider": "cloudflare",
        "probe_mode": "head",
        "scope": "all",
    }
    probe_page.locator('[data-site-probe-tab="runs"]').click()
    probe_page.wait_for_selector(".site-probe-runs-panel", timeout=10_000)
    runs_panel = probe_page.locator(".site-probe-runs-panel")
    interrupted_total = len(probe_run_summaries())
    runs_panel.get_by_role("button", name="刷新拨测记录", exact=True).click()
    probe_page.wait_for_function(
        "(count) => {"
        " const panel = document.querySelector('.site-probe-runs-panel');"
        " const footer = panel?.querySelector('.site-probe-runs-footer');"
        " return !!panel?.querySelector('[data-run-row=\"sp-interrupted-001\"]')"
        " && !!footer && footer.innerText.includes(`共 ${count} 条记录`);"
        "}",
        arg=interrupted_total,
        timeout=5_000,
    )
    runs_panel.locator(".site-probe-runs-toolbar .filter-trigger").click()
    interrupted_filter = probe_page.locator(
        ".popover-panel.filter-conditions-panel"
    )
    interrupted_filter.wait_for(state="visible", timeout=5_000)
    interrupted_filter.locator(".filter-condition-value").select_option(
        "interrupted"
    )
    interrupted_filter.get_by_role("button", name="应用筛选", exact=True).click()
    interrupted_filter.wait_for(state="detached", timeout=5_000)
    runs_panel.locator('[data-run-row="sp-interrupted-001"]').wait_for(timeout=5_000)
    interrupted_bar = runs_panel.locator("[data-active-filter-bar]")
    try:
        probe_page.wait_for_function(
            "() => {"
            " const panel = document.querySelector('.site-probe-runs-panel');"
            " const bar = panel?.querySelector('[data-active-filter-bar]');"
            " const footer = panel?.querySelector('.site-probe-runs-footer');"
            " const rows = [...(panel?.querySelectorAll('[data-run-row]') || [])];"
            " return rows.length === 1 && rows[0].dataset.runRow === 'sp-interrupted-001'"
            " && !!bar && bar.innerText.includes('筛选后 1 / 全部 ')"
            " && !!footer && footer.innerText.includes('筛选前 ');"
            "}",
            timeout=5_000,
        )
    except Exception as exc:
        raise AssertionError(
            f"已中断轮次筛选未稳定: total={interrupted_total} bar={interrupted_bar.inner_text()} footer={runs_panel.locator('.site-probe-runs-footer').inner_text()}"
        ) from exc
    if (
        "状态 等于 已中断" not in interrupted_bar.inner_text()
        or f"筛选后 1 / 全部 {interrupted_total} 条记录"
        not in interrupted_bar.inner_text()
        or f"筛选前 {interrupted_total} 条"
        not in runs_panel.locator(".site-probe-runs-footer").inner_text()
    ):
        raise AssertionError(
            f"已中断轮次筛选回显异常: total={interrupted_total} bar={interrupted_bar.inner_text()} footer={runs_panel.locator('.site-probe-runs-footer').inner_text()}"
        )
    interrupted_row_text = runs_panel.locator('[data-run-row="sp-interrupted-001"]').inner_text()
    if "已中断" not in interrupted_row_text or "可重试 1" not in interrupted_row_text:
        raise AssertionError(f"已中断轮次列表行异常: {interrupted_row_text}")
    runs_panel.locator('[data-run-open="sp-interrupted-001"]').click()
    probe_page.wait_for_selector(".site-probe-run-detail-modal", timeout=10_000)
    run_detail = probe_page.locator(".site-probe-run-detail-modal")
    run_detail.locator('[data-run-detail-status="interrupted"]').wait_for(timeout=5_000)
    run_detail.locator('[data-run-item="interrupted.example.com"]').wait_for(timeout=5_000)
    if "已中断" not in run_detail.inner_text() or "服务重启中断，未执行" not in run_detail.inner_text():
        raise AssertionError("已中断轮次详情缺少原因")
    run_detail.locator("header button[aria-label='关闭']").click()
    probe_page.wait_for_selector(".site-probe-run-detail-modal", state="detached", timeout=5_000)
    runs_panel.locator(
        "[data-active-filter-bar]"
    ).get_by_role(
        "button", name="移除筛选：状态 等于 已中断", exact=True
    ).click()
    probe_page.wait_for_function(
        "!document.querySelector('.site-probe-runs-panel [data-active-filter-bar]')",
        timeout=5_000,
    )
    runs_panel.locator('[data-run-list-retry="sp-interrupted-001"]').click()
    probe_page.wait_for_selector("[data-site-probe-run]", timeout=10_000)
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="done"]', timeout=10_000
    )
    interrupted_retry = site_probe_state["latest_run"]
    if interrupted_retry["retry_of"] != "sp-interrupted-001" or interrupted_retry["total"] != 1:
        raise AssertionError(f"中断轮次重试异常: {interrupted_retry}")
    probe_page.locator("[data-site-probe-run] .site-probe-run-actions button", has_text="关闭").last.click()
    probe_page.wait_for_selector("[data-site-probe-run]", state="detached", timeout=5_000)

    # 单站独立通道：批量运行中未占用站点可单站拨测，占用主机禁用并提示
    timer.mark("单站独立通道：批量中未占用站点可单站拨测与主机级禁用。")
    probe_page.locator('[data-site-probe-tab="sites"]').click()
    probe_page.wait_for_selector('[data-site-row="example.com"]', timeout=10_000)
    probe_page.locator('input[aria-label="选择 example.com"]').check()
    probe_page.locator('input[aria-label="选择 shop.example.net"]').check()
    site_probe_state["run_scenario"] = "waiting"
    probe_page.locator("[data-site-probe-run-selected]").click()
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="running"]', timeout=10_000
    )
    batch_run_id = site_probe_state["active_run_id"]
    if not batch_run_id:
        raise AssertionError("批量轮次未记录 active_run_id")
    batch_snapshot = site_probe_state["runs"][batch_run_id]["snapshot"]
    if batch_snapshot.get("lane") != "batch" or batch_snapshot["total"] != 2:
        raise AssertionError(f"批量所选应为 batch 通道 2 项: {batch_snapshot}")
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"example.com\"]')?.getAttribute('data-site-status') === 'pending'",
        timeout=8_000,
    )
    occupied_menu = open_site_row_actions(probe_page, "example.com")
    occupied_button = occupied_menu.locator('[data-row-action="run"]')
    if not occupied_button.is_disabled():
        raise AssertionError("批量占用中的站点应立即拨测按钮应禁用")
    if occupied_button.get_attribute("title") != "该站点正在拨测中":
        raise AssertionError(
            f"占用站点按钮提示异常: {occupied_button.get_attribute('title')!r}"
        )
    if "正在拨测" not in occupied_button.inner_text():
        raise AssertionError("占用站点的立即拨测动作未显示禁用原因")
    occupied_remove = occupied_menu.locator('[data-row-action="remove"]')
    if not occupied_remove.is_disabled() or "拨测进行中" not in occupied_remove.inner_text():
        raise AssertionError("活动批量中移出清单动作应禁用并显示原因")
    probe_page.keyboard.press("Escape")
    occupied_menu.wait_for(state="detached", timeout=5_000)
    if not probe_page.locator("[data-site-probe-run-all]").is_disabled():
        raise AssertionError("活动批量期间全部启用按钮应禁用")
    # 站点详情同步按主机占用禁用
    click_site_row_action(probe_page, "example.com", "detail")
    probe_page.wait_for_selector(".site-probe-detail-modal", timeout=10_000)
    detail_modal = probe_page.locator(".site-probe-detail-modal")
    detail_run_button = detail_modal.locator("[data-site-probe-detail-run]")
    if (
        not detail_run_button.is_disabled()
        or detail_run_button.get_attribute("title") != "该站点正在拨测中"
    ):
        raise AssertionError("占用站点的详情拨测按钮应禁用并提示主机占用")
    detail_modal.locator("header button[aria-label='关闭']").click()
    probe_page.wait_for_selector(".site-probe-detail-modal", state="detached", timeout=5_000)
    # 未占用站点（down.example.org）仍可单站拨测；批量所选 1 个站点亦走 single
    unoccupied_menu = open_site_row_actions(probe_page, "down.example.org")
    unoccupied_button = unoccupied_menu.locator('[data-row-action="run"]')
    if unoccupied_button.is_disabled():
        raise AssertionError("批量未占用的站点应可单站拨测")
    probe_page.keyboard.press("Escape")
    unoccupied_menu.wait_for(state="detached", timeout=5_000)
    probe_page.locator('input[aria-label="选择 down.example.org"]').check()
    bulk_selected = probe_page.locator("[data-site-probe-run-selected]")
    if bulk_selected.is_disabled():
        raise AssertionError("批量运行中未占用站点的所选 1 项拨测应可用")
    site_probe_state["run_scenario"] = "single_delayed"
    bulk_selected.click()
    deadline = time.time() + 10
    while time.time() < deadline and not site_probe_state["active_single_run_ids"]:
        probe_page.wait_for_timeout(50)
    if not site_probe_state["active_single_run_ids"]:
        raise AssertionError("未占用站点单站拨测未创建 single 轮次")
    single_run_id = site_probe_state["active_single_run_ids"][0]
    single_snapshot = site_probe_state["runs"][single_run_id]["snapshot"]
    if single_snapshot.get("lane") != "single" or single_snapshot["total"] != 1:
        raise AssertionError(f"单站请求未进入 single 通道: {single_snapshot}")
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"down.example.org\"]')?.getAttribute('data-site-status') === 'running'",
        timeout=10_000,
    )
    if probe_page.locator("[data-site-probe-run]").count() != 1:
        raise AssertionError("单站行内拨测不应替换批量运行面板")
    if (
        probe_page.locator("[data-site-probe-run]").get_attribute("data-run-status")
        != "running"
    ):
        raise AssertionError("批量运行面板状态异常")
    single_again_menu = open_site_row_actions(probe_page, "down.example.org")
    single_button_again = single_again_menu.locator('[data-row-action="run"]')
    if not single_button_again.is_disabled():
        raise AssertionError("单站运行中的站点应立即拨测按钮禁用")
    if single_button_again.get_attribute("title") != "该站点正在拨测中":
        raise AssertionError("单站运行中的按钮提示异常")
    if "正在拨测" not in single_button_again.inner_text():
        raise AssertionError("单站运行中的站点未显示禁用原因")
    probe_page.keyboard.press("Escape")
    single_again_menu.wait_for(state="detached", timeout=5_000)
    # 已有活动批量时全部启用以批量互斥原因禁用
    all_button = probe_page.locator("[data-site-probe-run-all]")
    if (
        not all_button.is_disabled()
        or all_button.get_attribute("title") != "已有拨测轮次正在运行，请等待完成或先取消"
    ):
        raise AssertionError(
            f"活动批量时全部启用按钮提示异常: {all_button.get_attribute('title')!r}"
        )
    deadline = time.time() + 10
    while time.time() < deadline:
        snapshot = site_probe_state["runs"][single_run_id]["snapshot"]
        if snapshot["status"] == "done":
            break
        probe_page.wait_for_timeout(50)
    if site_probe_state["runs"][single_run_id]["snapshot"]["status"] != "done":
        raise AssertionError("单站拨测未完成")
    probe_page.get_by_role("button", name="取消本轮", exact=True).click()
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="cancelled"]', timeout=10_000
    )
    probe_page.locator(
        "[data-site-probe-run] .site-probe-run-actions button", has_text="关闭"
    ).last.click()
    probe_page.wait_for_selector("[data-site-probe-run]", state="detached", timeout=5_000)

    # 单站并发：排队等待拨测中、占用主机禁用；调大设置立即派发排队项
    timer.mark("单站并发：FIFO 排队等待态、主机占用与设置立即生效。")
    probe_page.locator("[data-site-probe-settings-trigger]").click()
    settings_modal = probe_page.locator(".site-probe-settings-modal")
    settings_modal.wait_for(timeout=10_000)
    settings_modal.get_by_label("单站手动并发数").fill("1")
    settings_modal.get_by_role("button", name="保存设置", exact=True).click()
    probe_page.wait_for_selector(
        ".site-probe-settings-modal", state="detached", timeout=5_000
    )
    if site_probe_state["settings"]["single_probe_concurrency"] != 1:
        raise AssertionError("单站并发设置未保存")
    site_probe_state["run_scenario"] = "running_hold"
    click_site_row_action(probe_page, "example.com", "run")
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"example.com\"]')?.getAttribute('data-site-status') === 'running'",
        timeout=10_000,
    )
    deadline = time.time() + 5
    while time.time() < deadline and len(site_probe_state["active_single_run_ids"]) < 1:
        probe_page.wait_for_timeout(50)
    first_single_id = site_probe_state["active_single_run_ids"][0]
    all_button = probe_page.locator("[data-site-probe-run-all]")
    all_title = all_button.get_attribute("title") or ""
    if (
        not all_button.is_disabled()
        or "以下启用站点正在拨测中" not in all_title
        or "example.com" not in all_title
    ):
        raise AssertionError(
            f"活动单站主机重叠时全部启用按钮应禁用并说明原因: {all_title!r}"
        )
    site_probe_state["run_scenario"] = "single_delayed"
    click_site_row_action(probe_page, "shop.example.net", "run")
    deadline = time.time() + 5
    while time.time() < deadline and len(site_probe_state["active_single_run_ids"]) < 2:
        probe_page.wait_for_timeout(50)
    if len(site_probe_state["active_single_run_ids"]) < 2:
        raise AssertionError("单站排队轮次未创建")
    second_single_id = site_probe_state["active_single_run_ids"][1]
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"shop.example.net\"]')?.getAttribute('data-site-status') === 'pending'",
        timeout=10_000,
    )
    queued_row = probe_page.locator('[data-site-row="shop.example.net"]')
    if "等待拨测中" not in queued_row.inner_text():
        raise AssertionError("排队单站未显示等待拨测中")
    queued_menu = open_site_row_actions(probe_page, "shop.example.net")
    queued_button = queued_menu.locator('[data-row-action="run"]')
    if (
        not queued_button.is_disabled()
        or queued_button.get_attribute("title") != "该站点正在拨测中"
    ):
        raise AssertionError("排队中的站点按钮应禁用并提示主机占用")
    if "正在拨测" not in queued_button.inner_text():
        raise AssertionError("排队中的站点未显示禁用原因")
    probe_page.keyboard.press("Escape")
    queued_menu.wait_for(state="detached", timeout=5_000)
    if probe_page.locator(".site-probe-run-panel").count() != 0:
        raise AssertionError("单站拨测排队不应显示页面运行面板")
    # 调大单站并发为 2：排队项立即派发并显示正在拨测
    probe_page.locator("[data-site-probe-settings-trigger]").click()
    settings_modal.wait_for(timeout=10_000)
    settings_modal.get_by_label("单站手动并发数").fill("2")
    settings_modal.get_by_role("button", name="保存设置", exact=True).click()
    probe_page.wait_for_selector(
        ".site-probe-settings-modal", state="detached", timeout=5_000
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"shop.example.net\"]')?.getAttribute('data-site-status') === 'running'",
        timeout=10_000,
    )
    # 释放在途项：两个单站依次完成，行内回到最近结论
    site_probe_state["runs"][first_single_id]["scenario"] = "normal"
    deadline = time.time() + 10
    while time.time() < deadline:
        if (
            site_probe_state["runs"][first_single_id]["snapshot"]["status"] == "done"
            and site_probe_state["runs"][second_single_id]["snapshot"]["status"] == "done"
        ):
            break
        probe_page.wait_for_timeout(50)
    if site_probe_state["active_single_run_ids"]:
        raise AssertionError("单站完成后活动单站列表未清空")
    if probe_page.locator(".site-probe-run-panel").count() != 0:
        raise AssertionError("单站拨测完成后不应出现运行面板")

    # 实时概览 KPI：活动轮次已完成项即时计入，等待/进行中保留上次结论；筛选/导出/详情同源
    timer.mark("实时概览 KPI：批量/单站实时计入、状态标识、取消/写入失败与全链路一致性。")

    def add_probe_site(host: str) -> None:
        probe_page.locator("[data-site-probe-add-trigger]").click()
        probe_page.wait_for_selector(".site-probe-add-modal", timeout=10_000)
        add_modal_live = probe_page.locator(".site-probe-add-modal")
        add_modal_live.locator("#site-probe-host").fill(host)
        add_modal_live.get_by_role("button", name="添加站点", exact=True).click()
        probe_page.wait_for_selector(
            ".site-probe-add-modal", state="detached", timeout=5_000
        )
        probe_page.wait_for_selector(f'[data-site-row="{host}"]', timeout=5_000)

    def read_live_metrics() -> dict:
        return probe_page.evaluate(
            """() => {
              const read = (key) => Number(
                document.querySelector('[data-site-probe-metric="' + key + '"] strong')?.textContent?.trim() || 'NaN'
              );
              return {
                total: read('total'),
                enabled: read('enabled'),
                issues: read('issues'),
                untested: read('untested'),
                ok: read('ok'),
                suspected: read('suspected_suspended'),
                dns: read('dns_error'),
                web: read('web_unreachable'),
                status: read('http_status_error'),
                probe: read('probe_error'),
              };
            }"""
        )

    def read_run_live_attrs(locator) -> dict:
        return {
            key: int(locator.get_attribute(f"data-live-{key}") or "-1")
            for key in ("pending", "running", "done", "cancelled", "total")
        }

    def read_live_filter_cards() -> dict:
        return probe_page.evaluate(
            """() => Object.fromEntries(
              [...document.querySelectorAll('button[data-site-probe-metric]')].map((el) => [
                el.getAttribute('data-site-probe-metric'),
                {
                  label: el.querySelector('span')?.textContent?.trim() || '',
                  hasCount: Boolean(el.querySelector('strong')),
                  count: Number(el.querySelector('strong')?.textContent?.trim() || 'NaN'),
                  pressed: el.getAttribute('aria-pressed'),
                },
              ])
            )"""
        )

    def assert_live_invariant(values: dict) -> None:
        verdict_sum = (
            values["ok"]
            + values["suspected"]
            + values["dns"]
            + values["web"]
            + values["status"]
            + values["probe"]
            + values["untested"]
        )
        issue_sum = (
            values["suspected"]
            + values["dns"]
            + values["web"]
            + values["status"]
            + values["probe"]
        )
        if values["total"] != verdict_sum or values["issues"] != issue_sum:
            raise AssertionError(f"实时 KPI 计数不变量异常: {values}")

    add_probe_site("live-a.example.test")
    add_probe_site("live-b.example.test")
    before_live = read_live_metrics()
    assert_live_invariant(before_live)
    enabled_live_total = sum(
        1 for item in site_probe_state["items"] if item["enabled"]
    )
    site_probe_state["run_scenario"] = "live_kpi"
    probe_page.locator("[data-site-probe-run-all]").click()
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="running"]', timeout=10_000
    )
    probe_page.wait_for_selector('[data-site-probe-live="batch"]', timeout=10_000)
    probe_page.wait_for_function(
        """() => {
          const read = (key) => Number(
            document.querySelector('[data-site-probe-metric="' + key + '"] strong')?.textContent?.trim() || 'NaN'
          );
          return read('untested') === %d
            && read('suspected_suspended') === %d
            && read('ok') === %d;
        }"""
        % (
            before_live["untested"] - 2,
            before_live["suspected"] + 1,
            before_live["ok"] + 1,
        ),
        timeout=10_000,
    )
    during_live = read_live_metrics()
    expected_live = dict(before_live)
    expected_live.update(
        untested=before_live["untested"] - 2,
        suspected=before_live["suspected"] + 1,
        ok=before_live["ok"] + 1,
        issues=before_live["issues"] + 1,
    )
    if during_live != expected_live:
        raise AssertionError(f"批量活动轮次 KPI 未实时同步: {during_live} != {expected_live}")
    assert_live_invariant(during_live)
    live_run_metrics = probe_page.locator('[data-site-probe-run-live="batch"]')
    if live_run_metrics.count() != 1:
        raise AssertionError("运行面板缺少本轮实时指标区")
    live_run_attrs = read_run_live_attrs(live_run_metrics)
    expected_live_run_attrs = {
        "pending": enabled_live_total - 3,
        "running": 1,
        "done": 2,
        "cancelled": 0,
        "total": enabled_live_total,
    }
    if live_run_attrs != expected_live_run_attrs:
        raise AssertionError(
            f"本轮实时进度计数异常: {live_run_attrs} != {expected_live_run_attrs}"
        )
    expected_breakdown = {
        "ok": 1,
        "suspected_suspended": 1,
        "dns_error": 0,
        "web_unreachable": 0,
        "http_status_error": 0,
        "probe_error": 0,
    }
    verdict_labels = {
        "ok": "正常",
        "suspected_suspended": "疑似停止解析",
        "dns_error": "解析异常",
        "web_unreachable": "无法访问",
        "http_status_error": "HTTP 状态异常",
        "probe_error": "探测失败",
    }
    if (
        live_run_metrics.locator('[data-run-verdict-summary="ok"] strong')
        .inner_text()
        .strip()
        != "1"
        or live_run_metrics.locator('[data-run-verdict-summary="issues"] strong')
        .inner_text()
        .strip()
        != "1"
    ):
        raise AssertionError("本轮已出结果摘要未按正常/异常汇总")
    verdict_details = live_run_metrics.locator("details[data-run-verdicts]")
    if verdict_details.count() != 1:
        raise AssertionError("本轮实时区缺少六类明细展开控件")
    verdict_title = verdict_details.get_attribute("title") or ""
    for key, expected in expected_breakdown.items():
        if f"{verdict_labels[key]} {expected}" not in verdict_title:
            raise AssertionError(
                f"六类明细悬浮说明缺少 {verdict_labels[key]} {expected}: {verdict_title!r}"
            )
    if verdict_details.get_attribute("open") is not None:
        raise AssertionError("六类明细默认应折叠")
    verdict_details.locator("summary").click()
    if verdict_details.get_attribute("open") is None:
        raise AssertionError("六类明细未展开")
    for key, expected in expected_breakdown.items():
        got = verdict_details.locator(
            f'[data-run-verdict="{key}"] dd'
        ).inner_text().strip()
        if got != str(expected):
            raise AssertionError(
                f"六类明细 {verdict_labels[key]} 计数异常: {got!r} != {expected}"
            )
    live_badge = probe_page.locator('[data-site-probe-live="batch"]')
    live_badge_text = live_badge.inner_text()
    if "实时同步中" not in live_badge_text:
        raise AssertionError(f"批量实时状态标识异常: {live_badge_text!r}")
    if "本轮已完成" in live_badge_text or "2/" in live_badge_text:
        raise AssertionError(f"批量实时状态标识不应重复进度计数: {live_badge_text!r}")
    if live_badge.get_attribute("data-live-status") != "running":
        raise AssertionError("批量实时状态标识缺少 running 状态属性")
    if (
        probe_page.locator(
            "[data-site-probe-summary], .site-probe-summary-counts"
        ).count()
        != 0
    ):
        raise AssertionError("概览顶部不应重复渲染纯文本计数行")
    if (
        probe_page.locator("[data-site-probe-run-all]").inner_text().strip()
        != "立即拨测全部启用"
    ):
        raise AssertionError("立即拨测按钮不应重复显示启用数量")
    overview = probe_page.locator("[data-site-probe-overview]")
    if overview.count() != 1:
        raise AssertionError(f"站点清单应只有一个概览卡片: {overview.count()}")
    run_panel = probe_page.locator("[data-site-probe-run]")
    if (
        run_panel.count() != 1
        or not probe_page.evaluate(
            "document.querySelector('[data-site-probe-run]')?.closest('[data-site-probe-overview]') !== null"
        )
    ):
        raise AssertionError("活动运行进度未合并进概览卡片")
    if probe_page.locator(".site-probe-run-panel .site-probe-run-counts").count() != 0:
        raise AssertionError("运行进度不应渲染旧版本轮结果计数行")
    expected_progress = f"已完成 2/{enabled_live_total}"
    run_panel_text = run_panel.inner_text()
    if (
        "本轮实时" not in run_panel_text
        or expected_progress not in run_panel_text
        or "当前处理" not in run_panel_text
    ):
        raise AssertionError(f"合并运行进度内容异常: {run_panel_text[:300]}")
    if overview.inner_text().count(expected_progress) != 1:
        raise AssertionError("概览卡片内进度计数应只出现一次")
    live_status_lines = probe_page.locator("[data-site-probe-status-lines]")
    live_status_lines_text = live_status_lines.inner_text()
    if (
        live_status_lines.get_attribute("data-status-scope") != "run"
        or "本轮出口：" not in live_status_lines_text
        or "本轮探测方式：进阶：含首页正文（GET 前 64KB）"
        not in live_status_lines_text
        or "本轮判定标准：仅 HTTP 200（严格）" not in live_status_lines_text
        or "本轮并发：48" not in live_status_lines_text
        or "本轮 DoH：Google DoH" not in live_status_lines_text
        or "默认出口" in live_status_lines_text
        or "默认探测方式" in live_status_lines_text
    ):
        raise AssertionError(
            f"活动轮次概览状态行未显示本轮冻结参数: {live_status_lines_text[:300]}"
        )
    probe_page.locator('[data-site-probe-tab="runs"]').click()
    probe_page.wait_for_selector(".site-probe-runs-panel", timeout=10_000)
    if (
        probe_page.locator("[data-site-probe-run]").count() != 0
        or probe_page.locator("[data-site-probe-overview]").count() != 0
    ):
        raise AssertionError("非站点清单页签不应显示运行进度或概览卡片")
    probe_page.locator('[data-site-probe-tab="sites"]').click()
    probe_page.wait_for_selector("[data-site-probe-overview]", timeout=10_000)
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="running"]', timeout=10_000
    )
    if not probe_page.evaluate(
        "document.querySelector('[data-site-probe-run]')?.closest('[data-site-probe-overview]') !== null"
    ):
        raise AssertionError("切回站点清单后运行进度未嵌入概览卡片")
    if probe_page.locator(
        ".site-probe-verdict-chips, [data-verdict-chip]"
    ).count() != 0:
        raise AssertionError("拨测概览不应再渲染独立结论筛选按钮行")
    live_cards = read_live_filter_cards()
    expected_live_card_labels = {
        "total": "全部站点",
        "issues": "需要关注",
        "ok": "正常",
        "suspected_suspended": "疑似停止解析",
        "dns_error": "解析异常",
        "web_unreachable": "无法访问",
        "http_status_error": "HTTP 状态异常",
        "probe_error": "探测失败",
        "untested": "未拨测",
    }
    if set(live_cards) != set(expected_live_card_labels):
        raise AssertionError(f"KPI 可筛选卡片集合异常: {live_cards}")
    for key, label in expected_live_card_labels.items():
        card_info = live_cards[key]
        if (
            card_info["label"] != label
            or not card_info["hasCount"]
            or card_info["pressed"] not in {"true", "false"}
        ):
            raise AssertionError(f"KPI 筛选卡片标签/计数/激活属性异常: {live_cards}")
    if (
        live_cards["total"]["count"] != during_live["total"]
        or live_cards["issues"]["count"] != during_live["issues"]
        or live_cards["ok"]["count"] != during_live["ok"]
        or live_cards["suspected_suspended"]["count"] != during_live["suspected"]
        or live_cards["http_status_error"]["count"] != during_live["status"]
        or live_cards["untested"]["count"] != during_live["untested"]
    ):
        raise AssertionError(f"KPI 卡片计数未按实时有效结论同步: {live_cards}")
    probe_page.screenshot(path=os.path.join(shots, "site_probes_live_kpi_1440.png"))
    probe_page.get_by_role("button", name="卡片视图", exact=True).click()
    probe_page.wait_for_selector(".site-probe-cards .zone-card", timeout=5_000)
    probe_page.set_viewport_size({"width": 390, "height": 900})
    wait_for_layout(probe_page)
    live_overflow = probe_page.evaluate(
        "document.documentElement.scrollWidth - window.innerWidth"
    )
    if live_overflow > 1:
        raise AssertionError(f"390 活动轮次实时概览页面横滚 {live_overflow}px")
    live_badge_box = probe_page.locator('[data-site-probe-live="batch"]').bounding_box()
    if (
        not live_badge_box
        or live_badge_box["x"] < 0
        or live_badge_box["x"] + live_badge_box["width"] > 390
    ):
        raise AssertionError(f"390 实时状态标识超出视口: {live_badge_box}")
    live_metrics_box = probe_page.locator(
        '[data-site-probe-run-live="batch"]'
    ).bounding_box()
    if (
        not live_metrics_box
        or live_metrics_box["x"] < 0
        or live_metrics_box["x"] + live_metrics_box["width"] > 390
    ):
        raise AssertionError(f"390 本轮实时指标超出视口: {live_metrics_box}")
    probe_page.set_viewport_size({"width": 1440, "height": 1000})
    wait_for_layout(probe_page)
    probe_page.get_by_role("button", name="表格视图", exact=True).click()
    probe_page.wait_for_selector('[data-site-row="live-a.example.test"]', timeout=5_000)
    row_status_hint = probe_page.evaluate(
        """() => {
          const row = document.querySelector('[data-site-row][data-site-status="running"]')
            || document.querySelector('[data-site-row][data-site-status="pending"]');
          if (!row) return null;
          return {
            status: row.getAttribute('data-site-status'),
            verdict: row.getAttribute('data-site-verdict') || '',
            title: row.querySelector('.site-probe-verdict')?.getAttribute('title') || '',
          };
        }"""
    )
    if not row_status_hint:
        raise AssertionError("活动轮次缺少等待/正在拨测站点行")
    hint_title = row_status_hint["title"]
    if row_status_hint["verdict"] == "untested":
        if "尚无历史结论（仍计入“未拨测”）" not in hint_title:
            raise AssertionError(f"等待/正在站点缺少未拨测口径说明: {hint_title!r}")
    elif (
        "上次结论：" not in hint_title
        or "仍计入“站点最近结论”" not in hint_title
    ):
        raise AssertionError(f"等待/正在站点缺少上次结论说明: {hint_title!r}")
    # 结论筛选、仅看异常、导出与详情均使用实时有效结论
    probe_page.locator('[data-site-probe-metric="suspected_suspended"]').click()
    probe_page.wait_for_function(
        """() => document.querySelectorAll('[data-site-row]').length === %d
          && !!document.querySelector('[data-site-row="live-a.example.test"]')
          && !document.querySelector('[data-site-row="live-b.example.test"]')
          && document.querySelector('[data-site-probe-metric="suspected_suspended"]')?.getAttribute('aria-pressed') === 'true'"""
        % during_live["suspected"],
        timeout=5_000,
    )
    live_bar = probe_page.locator(".site-probes-panel [data-active-filter-bar]")
    if (
        "结论 等于 疑似停止解析" not in live_bar.inner_text()
        or f"筛选后 {during_live['suspected']} / 全部 {during_live['total']} 个站点"
        not in live_bar.inner_text()
    ):
        raise AssertionError(f"实时结论筛选回显异常: {live_bar.inner_text()}")
    probe_page.locator('[data-site-probe-metric="total"]').click()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === %d"
        % during_live["total"],
        timeout=5_000,
    )
    probe_more = open_probe_more(probe_page)
    probe_more.locator("[data-site-probe-only-issues]").click()
    wait_probe_more_closed(probe_page, probe_more)
    probe_page.wait_for_function(
        """() => !!document.querySelector('[data-site-row="live-a.example.test"]')
          && !document.querySelector('[data-site-row="live-b.example.test"]')""",
        timeout=5_000,
    )
    probe_more = open_probe_more(probe_page)
    probe_more.locator("[data-site-probe-only-issues]").click()
    wait_probe_more_closed(probe_page, probe_more)
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === %d"
        % during_live["total"],
        timeout=5_000,
    )
    probe_more = open_probe_more(probe_page)
    with probe_page.expect_download() as live_download_info:
        probe_more.locator("[data-site-probe-export]").click()
    wait_probe_more_closed(probe_page, probe_more)
    live_download = live_download_info.value
    with open(live_download.path(), encoding="utf-8-sig", newline="") as handle:
        live_export_rows = {row["host"]: row for row in csv.DictReader(handle)}
    if (
        live_export_rows["live-a.example.test"]["verdict"] != "疑似停止解析"
        or live_export_rows["live-b.example.test"]["verdict"] != "正常"
    ):
        raise AssertionError(
            "活动轮次 CSV 导出未使用实时结论: "
            f"{live_export_rows['live-a.example.test']['verdict']!r}, "
            f"{live_export_rows['live-b.example.test']['verdict']!r}"
        )
    click_site_row_action(probe_page, "live-a.example.test", "detail")
    probe_page.wait_for_selector(".site-probe-detail-modal", timeout=10_000)
    live_detail = probe_page.locator(".site-probe-detail-modal")
    live_detail.locator("[data-site-probe-detail-live]").wait_for(timeout=5_000)
    if "疑似停止解析" not in live_detail.inner_text():
        raise AssertionError("站点详情未显示实时有效结论")
    live_detail.locator("header button[aria-label='关闭']").click()
    probe_page.wait_for_selector(
        ".site-probe-detail-modal", state="detached", timeout=5_000
    )
    # 取消后已完成项落库，KPI 保持连续且实时标识消失
    probe_page.get_by_role("button", name="取消本轮", exact=True).click()
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="cancelled"]', timeout=10_000
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-live]') === null", timeout=10_000
    )
    cancelled_live = probe_page.locator('[data-site-probe-run-live="batch"]')
    cancelled_live_attrs = read_run_live_attrs(cancelled_live)
    if cancelled_live_attrs != {
        "pending": 0,
        "running": 0,
        "done": 2,
        "cancelled": enabled_live_total - 2,
        "total": enabled_live_total,
    }:
        raise AssertionError(f"取消后本轮实时计数异常: {cancelled_live_attrs}")
    if (
        cancelled_live.locator('[data-live-phase="cancelled"] strong')
        .inner_text()
        .strip()
        != str(enabled_live_total - 2)
        or cancelled_live.locator('[data-run-verdict-summary="ok"] strong')
        .inner_text()
        .strip()
        != "1"
        or cancelled_live.locator('[data-run-verdict-summary="issues"] strong')
        .inner_text()
        .strip()
        != "1"
    ):
        raise AssertionError("取消后本轮未完成数与已完成结果展示异常")
    after_cancel_metrics = read_live_metrics()
    if after_cancel_metrics != during_live:
        raise AssertionError(
            f"取消轮次后 KPI 出现跳变: {after_cancel_metrics} != {during_live}"
        )
    assert_live_invariant(after_cancel_metrics)
    live_a_state = next(
        item for item in site_probe_state["items"] if item["host"] == "live-a.example.test"
    )
    if (
        not live_a_state.get("latest_result")
        or live_a_state["latest_result"]["verdict"] != "suspected_suspended"
    ):
        raise AssertionError("取消轮次后已完成站点结果未落库")
    probe_page.locator(
        "[data-site-probe-run] .site-probe-run-actions button", has_text="关闭"
    ).last.click()
    probe_page.wait_for_selector("[data-site-probe-run]", state="detached", timeout=5_000)
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-status-lines]')?.getAttribute('data-status-scope') === 'default'"
        " && document.querySelector('[data-site-probe-status-lines]')?.textContent?.includes('默认出口')",
        timeout=5_000,
    )

    # 单站实时 KPI：无运行面板，完成项实时计入，终态落库后保持连续
    add_probe_site("live-c.example.test")
    probe_page.wait_for_function(
        """() => Number(
          document.querySelector('[data-site-probe-metric="untested"] strong')?.textContent?.trim() || 'NaN'
        ) === %d"""
        % (after_cancel_metrics["untested"] + 1),
        timeout=10_000,
    )
    before_single_live = read_live_metrics()
    site_probe_state["run_scenario"] = "live_single_hold"
    click_site_row_action(probe_page, "live-c.example.test", "run")
    probe_page.wait_for_selector('[data-site-probe-live="single"]', timeout=10_000)
    single_live_box = probe_page.locator("[data-site-probe-single-live]")
    if single_live_box.count() != 1:
        raise AssertionError("单站活动轮次缺少概览单站实时汇总条")
    single_live_summary = single_live_box.locator(
        '[data-site-probe-run-live="single"]'
    )
    if single_live_summary.count() != 1:
        raise AssertionError("单站实时汇总条缺少实时指标区")
    single_live_text = " ".join(single_live_summary.inner_text().split())
    single_live_attrs = read_run_live_attrs(single_live_summary)
    single_live_ok = int(single_live_summary.get_attribute("data-live-ok") or "-1")
    single_live_issues = int(
        single_live_summary.get_attribute("data-live-issues") or "-1"
    )
    if (
        single_live_attrs["total"] != 1
        or single_live_attrs["pending"]
        + single_live_attrs["running"]
        + single_live_attrs["done"]
        + single_live_attrs["cancelled"]
        != 1
        or single_live_ok + single_live_issues != single_live_attrs["done"]
        or "单站拨测实时（1 项）" not in single_live_text
        or "已完成 " not in single_live_text
        or "本轮已出结果" not in single_live_text
        or f"正常 {single_live_ok}" not in single_live_text
        or f"异常 {single_live_issues}" not in single_live_text
    ):
        raise AssertionError(
            f"单站实时汇总条内容或计数异常: attrs={single_live_attrs} "
            f"ok={single_live_ok} issues={single_live_issues} text={single_live_text!r}"
        )
    single_details = single_live_summary.locator("details[data-run-verdicts]")
    if single_details.count() != 1:
        raise AssertionError("单站实时汇总缺少六类明细控件")
    single_details_title = single_details.get_attribute("title") or ""
    if (
        f"正常 {single_live_ok}" not in single_details_title
        or "疑似停止解析" not in single_details_title
        or "探测失败" not in single_details_title
    ):
        raise AssertionError(f"单站实时汇总缺少六类明细说明: {single_details_title!r}")
    probe_page.wait_for_function(
        """() => {
          const read = (key) => Number(
            document.querySelector('[data-site-probe-metric="' + key + '"] strong')?.textContent?.trim() || 'NaN'
          );
          return read('untested') === %d && read('ok') === %d;
        }"""
        % (before_single_live["untested"] - 1, before_single_live["ok"] + 1),
        timeout=10_000,
    )
    if probe_page.locator("[data-site-probe-run]").count() != 0:
        raise AssertionError("单站实时拨测不应显示页面运行面板")
    single_live_badge = probe_page.locator('[data-site-probe-live="single"]')
    single_badge_text = single_live_badge.inner_text()
    if (
        "实时同步中" not in single_badge_text
        or "单站拨测 1 项" not in single_badge_text
    ):
        raise AssertionError(f"单站实时状态标识异常: {single_badge_text!r}")
    single_live_metrics = read_live_metrics()
    expected_single_live = dict(before_single_live)
    expected_single_live.update(
        untested=before_single_live["untested"] - 1,
        ok=before_single_live["ok"] + 1,
    )
    if single_live_metrics != expected_single_live:
        raise AssertionError(
            f"单站活动轮次 KPI 未实时同步: {single_live_metrics} != {expected_single_live}"
        )
    assert_live_invariant(single_live_metrics)
    single_live_run_id = site_probe_state["active_single_run_ids"][-1]
    site_probe_state["runs"][single_live_run_id]["scenario"] = "normal"
    deadline = time.time() + 10
    while time.time() < deadline:
        if site_probe_state["runs"][single_live_run_id]["snapshot"]["status"] == "done":
            break
        probe_page.wait_for_timeout(50)
    if site_probe_state["runs"][single_live_run_id]["snapshot"]["status"] != "done":
        raise AssertionError("单站实时拨测未完成")
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-live]') === null", timeout=10_000
    )
    if probe_page.locator("[data-site-probe-single-live]").count() != 0:
        raise AssertionError("单站终态后实时汇总条未消失")
    after_single_live = read_live_metrics()
    if after_single_live != single_live_metrics:
        raise AssertionError(
            f"单站终态落库后 KPI 出现跳变: {after_single_live} != {single_live_metrics}"
        )
    assert_live_invariant(after_single_live)

    # 写入历史失败：终态快照不得把未落库完成项计入 KPI、行或筛选
    before_storage_fail = read_live_metrics()
    before_persisted_verdicts = {
        item["host"]: (
            item["latest_result"]["verdict"]
            if item.get("latest_result")
            else None
        )
        for item in site_probe_state["items"]
    }
    site_probe_state["run_scenario"] = "fail_storage"
    probe_page.locator("[data-site-probe-run-all]").click()
    probe_page.wait_for_selector(
        '[data-site-probe-run][data-run-status="failed"]', timeout=10_000
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-live]') === null", timeout=10_000
    )
    if read_live_metrics() != before_storage_fail:
        raise AssertionError("写入历史失败轮次的完成项不应计入实时 KPI")
    failed_run_text = probe_page.locator("[data-site-probe-run]").inner_text()
    if "写入轮次历史失败" not in failed_run_text:
        raise AssertionError(f"写入历史失败错误未展示: {failed_run_text[:200]}")
    failed_live = probe_page.locator('[data-site-probe-run-live="batch"]')
    failed_live_attrs = read_run_live_attrs(failed_live)
    if (
        failed_live_attrs["done"] != 1
        or failed_live_attrs["cancelled"] < 1
        or failed_live_attrs["pending"] != 0
        or failed_live_attrs["running"] != 0
        or failed_live_attrs["done"] + failed_live_attrs["cancelled"]
        != failed_live_attrs["total"]
        or failed_live.locator('[data-run-verdict-summary="issues"] strong')
        .inner_text()
        .strip()
        != "1"
    ):
        raise AssertionError(f"写入失败轮次本轮实时汇总异常: {failed_live_attrs}")
    after_persisted_verdicts = {
        item["host"]: (
            item["latest_result"]["verdict"]
            if item.get("latest_result")
            else None
        )
        for item in site_probe_state["items"]
    }
    if after_persisted_verdicts != before_persisted_verdicts:
        raise AssertionError("写入历史失败轮次不应提前写入站点最新结果")
    first_run_host = site_probe_state["items"][0]["host"]
    expected_first_attr = before_persisted_verdicts[first_run_host] or "untested"
    if (
        probe_page.locator(f'[data-site-row="{first_run_host}"]').get_attribute(
            "data-site-verdict"
        )
        != expected_first_attr
    ):
        raise AssertionError("写入历史失败轮次的未落库结果不应显示在站点行")
    probe_page.locator(
        "[data-site-probe-run] .site-probe-run-actions button", has_text="关闭"
    ).last.click()
    probe_page.wait_for_selector("[data-site-probe-run]", state="detached", timeout=5_000)

    # 严格判定标准与单站覆盖：http_200 下非 200 判 HTTP 状态异常，覆盖 any_http 后恢复正常
    if site_probe_state["settings"].get("ok_standard") != "http_200":
        raise AssertionError("前置条件：全局判定标准应为 http_200")
    add_probe_site("status.example.test")
    probe_page.wait_for_function(
        """() => !!document.querySelector('[data-site-row="status.example.test"]')"""
    )
    before_status = read_live_metrics()
    site_probe_state["run_scenario"] = "normal"
    click_site_row_action(probe_page, "status.example.test", "run")
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"status.example.test\"]')?.getAttribute('data-site-verdict') === 'http_status_error'",
        timeout=10_000,
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-live]') === null", timeout=10_000
    )
    after_status = read_live_metrics()
    expected_status = dict(before_status)
    expected_status.update(
        untested=before_status["untested"] - 1,
        status=before_status["status"] + 1,
        issues=before_status["issues"] + 1,
    )
    if after_status != expected_status:
        raise AssertionError(
            f"严格标准 HTTP 状态异常计数异常: {after_status} != {expected_status}"
        )
    assert_live_invariant(after_status)
    if "HTTP 状态异常" not in probe_page.locator(
        '[data-site-row="status.example.test"]'
    ).inner_text():
        raise AssertionError("严格标准非 200 行未显示 HTTP 状态异常")
    probe_page.locator('[data-site-probe-metric="http_status_error"]').click()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === 1"
        " && !!document.querySelector('[data-site-row=\"status.example.test\"]')"
        " && document.querySelector('[data-site-probe-metric=\"http_status_error\"]')?.getAttribute('aria-pressed') === 'true'",
        timeout=5_000,
    )
    status_bar = probe_page.locator(".site-probes-panel [data-active-filter-bar]").inner_text()
    if "结论 等于 HTTP 状态异常" not in status_bar:
        raise AssertionError(f"HTTP 状态异常卡片筛选回显异常: {status_bar}")
    probe_page.locator('[data-site-probe-metric="total"]').click()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-row]').length === %d"
        % after_status["total"],
        timeout=5_000,
    )
    status_history_fragment = "仅 HTTP 200（严格）"
    click_site_row_action(probe_page, "status.example.test", "detail")
    probe_page.wait_for_selector(".site-probe-detail-modal", timeout=10_000)
    status_detail = probe_page.locator(".site-probe-detail-modal")
    if (
        "结果判定标准：仅 HTTP 200（严格）" not in status_detail.inner_text()
        or "HTTP 404" not in status_detail.inner_text()
    ):
        raise AssertionError("站点详情未显示严格标准结果与状态码原因")
    status_detail.locator("#site-probe-detail-standard").select_option("any_http")
    status_detail.get_by_role("button", name="保存修改", exact=True).click()
    status_detail.locator(".inline-success").wait_for(timeout=5_000)
    status_detail.locator("header button[aria-label='关闭']").click()
    probe_page.wait_for_selector(
        ".site-probe-detail-modal", state="detached", timeout=5_000
    )
    if (
        next(
            item
            for item in site_probe_state["items"]
            if item["host"] == "status.example.test"
        )["ok_standard_override"]
        != "any_http"
    ):
        raise AssertionError("单站 any_http 判定标准覆盖未保存")
    site_probe_state["run_scenario"] = "normal"
    click_site_row_action(probe_page, "status.example.test", "run")
    probe_page.wait_for_function(
        "document.querySelector('[data-site-row=\"status.example.test\"]')?.getAttribute('data-site-verdict') === 'ok'",
        timeout=10_000,
    )
    probe_page.wait_for_function(
        "document.querySelector('[data-site-probe-live]') === null", timeout=10_000
    )
    after_override = read_live_metrics()
    expected_override = dict(after_status)
    expected_override.update(
        status=after_status["status"] - 1,
        ok=after_status["ok"] + 1,
        issues=after_status["issues"] - 1,
    )
    if after_override != expected_override:
        raise AssertionError(
            f"单站 any_http 覆盖后计数异常: {after_override} != {expected_override}"
        )
    assert_live_invariant(after_override)
    click_site_row_action(probe_page, "status.example.test", "detail")
    probe_page.wait_for_selector(".site-probe-detail-modal", timeout=10_000)
    status_detail = probe_page.locator(".site-probe-detail-modal")
    status_detail.locator(".site-probe-history-table tbody tr").nth(1).wait_for(
        timeout=5_000
    )
    status_history = status_detail.locator(".site-probe-history-table").inner_text()
    if (
        status_history_fragment not in status_history
        or "非 5xx HTTP 响应（宽泛）" not in status_history
    ):
        raise AssertionError(f"站点历史未保留各自结果判定标准: {status_history}")
    status_detail.locator("header button[aria-label='关闭']").click()
    probe_page.wait_for_selector(
        ".site-probe-detail-modal", state="detached", timeout=5_000
    )

    # 历史分析：口径、图表、筛选、站点明细、URL、空/错状态与响应式
    timer.mark("历史分析：口径、图表、筛选、站点明细、URL 与空错状态。")
    site_probe_state["analytics_runs"].clear()
    site_probe_state["analytics_failures"].clear()
    analytics_now = datetime.now(timezone.utc)

    def analytics_ts(seconds_ago: int) -> str:
        return (analytics_now - timedelta(seconds=seconds_ago)).isoformat(
            timespec="milliseconds"
        )

    analytics_reasons = {
        "suspected_suspended": [
            {"code": "suspected_suspended", "message": "页面命中停止解析特征"}
        ],
        "dns_error": [{"code": "dns_error", "message": "DNS 解析失败"}],
        "web_unreachable": [
            {"code": "web_unreachable", "message": "Web 探测不可达"}
        ],
        "probe_error": [{"code": "probe_error", "message": "探测请求超时"}],
    }

    def analytics_item(
        host: str,
        verdict: str,
        elapsed_ms: int = 120,
        *,
        status: str = "done",
    ) -> dict:
        return {
            "host": host,
            "site_id": None,
            "status": status,
            "verdict": verdict if status == "done" else "",
            "reasons": [
                dict(reason)
                for reason in analytics_reasons.get(verdict, [])
            ],
            "elapsed_ms": elapsed_ms if status == "done" else 0,
        }

    def seed_analytics_run(
        run_id: str,
        seconds_ago: int,
        trigger: str,
        items: list[dict],
        elapsed_ms: int,
        *,
        ok_standard: str = "any_http",
    ) -> None:
        started = analytics_now - timedelta(seconds=seconds_ago)
        finished = started + timedelta(milliseconds=elapsed_ms)
        started_iso = started.isoformat(timespec="milliseconds")
        finished_iso = finished.isoformat(timespec="milliseconds")
        counts = {
            "ok": 0,
            "suspected_suspended": 0,
            "dns_error": 0,
            "web_unreachable": 0,
            "http_status_error": 0,
            "probe_error": 0,
        }
        for item in items:
            if item["status"] == "done":
                counts[item["verdict"]] += 1
        site_probe_state["analytics_runs"].append(
            {
                "run_id": run_id,
                "trigger": trigger,
                "started_at": started_iso,
                "finished_at": finished_iso,
                "ok_standard": ok_standard,
                "elapsed_ms": elapsed_ms,
                "total": len(items),
                "counts": counts,
                "items": [
                    {
                        **item,
                        "reasons": [dict(r) for r in item["reasons"]],
                    }
                    for item in items
                ],
            }
        )
        snapshot_items: list[dict] = []
        for item in items:
            status = item["status"]
            verdict = item["verdict"]
            result = None
            if status == "done":
                result = {
                    "verdict": verdict,
                    "ok_standard": ok_standard,
                    "checked_at": finished_iso,
                    "reasons": [dict(r) for r in item["reasons"]],
                    "elapsed_ms": item["elapsed_ms"],
                    "dns": {
                        "status": (
                            "failed" if verdict == "dns_error" else "resolved"
                        ),
                        "elapsed_ms": 12,
                        "resolver": "cloudflare",
                        "addresses": (
                            [] if verdict == "dns_error" else ["93.184.216.34"]
                        ),
                        "error": "DNS 解析失败" if verdict == "dns_error" else "",
                        "skipped": False,
                    },
                    "robots": {
                        "skipped": False,
                        "elapsed_ms": max(0, item["elapsed_ms"] - 24),
                        "probe_path": "/robots.txt",
                        "reachable": verdict
                        not in {
                            "web_unreachable",
                            "probe_error",
                            "suspected_suspended",
                        },
                        "status_code": 200 if verdict == "ok" else None,
                    },
                    "home": {"skipped": True, "elapsed_ms": 0},
                }
            snapshot_items.append(
                {
                    "site_id": item["site_id"],
                    "host": item["host"],
                    "status": status,
                    "verdict": verdict,
                    "result": result,
                    "egress_mode": "direct",
                    "probe_mode": "minimal",
                    "probe_path": "/robots.txt",
                    "ok_standard": ok_standard,
                    "incomplete_reason": "",
                    "retryable": status == "done" and verdict == "probe_error",
                }
            )
        snapshot = {
            "run_id": run_id,
            "trigger": trigger,
            "status": "done",
            "scope": "all",
            "lane": "batch",
            "egress_mode": "direct",
            "egress_override": "inherit",
            "retry_of": "",
            "doh_provider": "cloudflare",
            "probe_mode": "minimal",
            "ok_standard": ok_standard,
            "concurrency": 32,
            "total": len(snapshot_items),
            "processed": len(snapshot_items),
            "counts": counts,
            "retryable_count": sum(
                1 for item in snapshot_items if item["retryable"]
            ),
            "current_hosts": [],
            "items": snapshot_items,
            "started_at": started_iso,
            "finished_at": finished_iso,
            "elapsed_ms": elapsed_ms,
            "error": "",
            "can_cancel": False,
        }
        site_probe_state["runs"][run_id] = {
            "snapshot": snapshot,
            "polls": 999,
            "scenario": "normal",
            "finalized": True,
            "run_id": run_id,
            "trigger": trigger,
            "egress_mode": "direct",
            "egress_override": "inherit",
            "retry_of": "",
            "doh_provider": "cloudflare",
            "probe_mode": "minimal",
            "ok_standard": ok_standard,
            "concurrency": 32,
            "scope": "all",
            "lane": "batch",
        }

    run_a_items = [analytics_item("example.com", "ok", 88)]
    run_a_items.insert(1, analytics_item("removed.example.test", "ok", 95))
    run_a_items.extend(
        analytics_item(f"ok-{index:02d}.example.test", "ok", 90 + index)
        for index in range(1, 49)
    )
    run_a_items.extend(
        [
            analytics_item("sus-01.example.test", "suspected_suspended", 120),
            analytics_item("sus-02.example.test", "suspected_suspended", 130),
            analytics_item("dns-01.example.test", "dns_error", 140),
            analytics_item("web-01.example.test", "web_unreachable", 150),
            analytics_item("probe-01.example.test", "probe_error", 160),
        ]
    )
    seed_analytics_run(
        "sp-analytics-03",
        600,
        "scheduled",
        run_a_items,
        8400,
        ok_standard="http_200",
    )
    seed_analytics_run(
        "sp-analytics-02",
        7200,
        "manual",
        [
            analytics_item("example.com", "ok", 70),
            analytics_item("b-ok-1.example.test", "ok", 80),
            analytics_item("b-ok-2.example.test", "ok", 90),
            analytics_item("b-sus.example.test", "suspected_suspended", 210),
            analytics_item("b-dns.example.test", "dns_error", 180),
            analytics_item("b-probe.example.test", "probe_error", 300),
        ],
        3100,
    )
    seed_analytics_run(
        "sp-analytics-01",
        18000,
        "scheduled",
        [
            analytics_item("c-ok-1.example.test", "ok", 60),
            analytics_item("c-ok-2.example.test", "ok", 65),
            analytics_item("c-web.example.test", "web_unreachable", 400),
            analytics_item("c-probe.example.test", "probe_error", 500),
        ],
        2200,
    )
    seed_analytics_run(
        "sp-analytics-00",
        90000,
        "scheduled",
        [
            analytics_item("d-probe-1.example.test", "probe_error", 500),
            analytics_item("d-probe-2.example.test", "probe_error", 520),
        ],
        1900,
    )
    saved_analytics_runs = copy.deepcopy(site_probe_state["analytics_runs"])

    def analytics_metric(key: str, expected: str) -> None:
        probe_page.wait_for_function(
            """([key, expected]) => {
              const el = document.querySelector(
                '[data-analytics-metric="' + key + '"] strong'
              );
              return el && el.textContent.trim() === expected;
            }""",
            arg=[key, expected],
            timeout=10_000,
        )

    def analytics_wait_rows(count: int) -> None:
        probe_page.wait_for_function(
            "(expected) => document.querySelectorAll("
            "'[data-analytics-site-row]').length === expected",
            arg=count,
            timeout=10_000,
        )

    def analytics_url_param(name: str):
        return probe_page.evaluate(
            "(name) => new URLSearchParams(window.location.search).get(name)",
            arg=name,
        )

    def analytics_assert_controls_aligned(label: str, *, check_refresh: bool = True) -> None:
        boxes = probe_page.evaluate(
            """() => {
              const rect = (sel) => {
                const el = document.querySelector(sel);
                if (!el) return null;
                const r = el.getBoundingClientRect();
                return {
                  top: r.top,
                  bottom: r.bottom,
                  height: r.height,
                  left: r.left,
                  width: r.width,
                };
              };
              return {
                rangeLabel: rect('.site-probe-analytics-range .field-label'),
                triggerLabel: rect('.site-probe-analytics-trigger .field-label'),
                segmented: rect('.site-probe-analytics-range .site-probe-segmented'),
                select: rect('.site-probe-analytics-trigger select'),
                refresh: rect('[data-analytics-refresh]'),
              };
            }"""
        )
        for key in ("rangeLabel", "triggerLabel", "segmented", "select", "refresh"):
            if not boxes.get(key):
                raise AssertionError(f"{label} 筛选控件缺少 {key}")
        if abs(boxes["rangeLabel"]["top"] - boxes["triggerLabel"]["top"]) > 1:
            raise AssertionError(f"{label} 筛选标签未横向对齐: {boxes}")
        if abs(boxes["segmented"]["top"] - boxes["select"]["top"]) > 1:
            raise AssertionError(f"{label} 时间范围与触发下拉顶部未对齐: {boxes}")
        if abs(boxes["segmented"]["height"] - boxes["select"]["height"]) > 1:
            raise AssertionError(f"{label} 时间范围与触发下拉高度不一致: {boxes}")
        if check_refresh:
            if abs(boxes["refresh"]["top"] - boxes["segmented"]["top"]) > 1:
                raise AssertionError(f"{label} 刷新按钮与筛选控件顶部未对齐: {boxes}")
            if abs(boxes["refresh"]["height"] - boxes["segmented"]["height"]) > 1:
                raise AssertionError(f"{label} 刷新按钮与筛选控件高度不一致: {boxes}")
        elif abs(boxes["refresh"]["height"] - boxes["segmented"]["height"]) > 1:
            raise AssertionError(f"{label} 刷新按钮与筛选控件高度不一致: {boxes}")
        if abs(boxes["segmented"]["bottom"] - boxes["select"]["bottom"]) > 1:
            raise AssertionError(f"{label} 时间范围与触发下拉底部未对齐: {boxes}")

    def analytics_tooltip(view: str) -> str:
        chart = probe_page.locator(f'[data-analytics-chart="{view}"]')
        chart.wait_for(timeout=10_000)
        canvas = chart.locator("canvas").first
        canvas.wait_for(timeout=10_000)
        box = canvas.bounding_box()
        if not box:
            raise AssertionError(f"{view} 图表无尺寸")
        for fraction in (0.62, 0.9, 0.35, 0.78, 0.5, 0.2):
            probe_page.mouse.move(
                box["x"] + box["width"] * fraction,
                box["y"] + box["height"] * 0.45,
            )
            probe_page.wait_for_timeout(120)
            tooltips = probe_page.locator(".site-probe-analytics-tooltip")
            if tooltips.count() and tooltips.first.is_visible():
                text = tooltips.first.inner_text()
                probe_page.mouse.move(4, 4)
                return text
        raise AssertionError(f"{view} 图表悬停未出现 tooltip")

    probe_page.goto(f"{base}/probes?tab=analytics", wait_until="domcontentloaded")
    probe_page.wait_for_selector("[data-site-probe-analytics]", timeout=10_000)
    probe_page.wait_for_function(
        "() => localStorage.getItem('cf-site-probes-tab') === 'analytics'",
        timeout=5_000,
    )
    analytics_metric("availability", "84.6%")
    analytics_metric("valid-runs", "3 / 3")
    analytics_metric("latest", "90.9%")
    probe_page.wait_for_selector('[data-analytics-chart="trend"] canvas', timeout=10_000)
    probe_page.wait_for_selector('[data-analytics-run-row="sp-analytics-03"]', timeout=10_000)

    if analytics_url_param("tab") != "analytics" or analytics_url_param("range") is not None:
        raise AssertionError("历史分析默认 URL 不应写入 range")
    analytics_assert_controls_aligned("1440")
    if "正常 55 / 完成样本 65" not in probe_page.locator(
        '[data-analytics-metric="availability"]'
    ).inner_text():
        raise AssertionError("区间可用率副文案样本数异常")
    if "逐轮" not in probe_page.locator(
        '.site-probe-analytics-chart-meta [data-analytics-granularity="run"]'
    ).inner_text():
        raise AssertionError("逐轮粒度标注缺失")
    summary_text = probe_page.locator("[data-analytics-chart-summary]").inner_text()
    if (
        "84.6%" not in summary_text
        or "正常 55 / 完成样本 65" not in summary_text
        or "HTTP 状态异常 0" not in summary_text
        or "探测失败 3" not in summary_text
    ):
        raise AssertionError(f"历史分析文字摘要异常: {summary_text}")

    run_rows = probe_page.locator("[data-analytics-run-row]").evaluate_all(
        "(els) => els.map((el) => el.getAttribute('data-analytics-run-row'))"
    )
    if run_rows != ["sp-analytics-03", "sp-analytics-02", "sp-analytics-01"]:
        raise AssertionError(f"历史分析轮次列表排序或口径异常: {run_rows}")
    row_a_text = probe_page.locator('[data-analytics-run-row="sp-analytics-03"]').inner_text()
    row_b_text = probe_page.locator('[data-analytics-run-row="sp-analytics-02"]').inner_text()
    if "90.9%" not in row_a_text or "50.0%" not in row_b_text:
        raise AssertionError(f"历史分析轮次可用率文本异常: {row_a_text} / {row_b_text}")
    if (
        "仅 HTTP 200（严格）" not in row_a_text
        or "非 5xx HTTP 响应（宽泛）" not in row_b_text
    ):
        raise AssertionError(
            f"历史分析轮次列表未显示判定标准: {row_a_text} / {row_b_text}"
        )
    trend_tooltip = analytics_tooltip("trend")
    if (
        "可用率" not in trend_tooltip
        or "正常 / 完成样本" not in trend_tooltip
        or "探测失败" not in trend_tooltip
    ):
        raise AssertionError(f"趋势图 tooltip 内容异常: {trend_tooltip}")

    # 轮次行 -> 站点明细：筛选、搜索、空态清除、轮次详情弹窗与返回
    probe_page.locator('[data-analytics-run-row="sp-analytics-02"]').click()
    probe_page.wait_for_selector('[data-analytics-run-detail="sp-analytics-02"]', timeout=10_000)
    probe_page.wait_for_function(
        "() => new URLSearchParams(window.location.search).get('run') === 'sp-analytics-02'",
        timeout=5_000,
    )
    analytics_wait_rows(6)
    detail_hosts = probe_page.locator("[data-analytics-site-row]").evaluate_all(
        "(els) => els.map((el) => el.getAttribute('data-analytics-site-row'))"
    )
    if detail_hosts != [
        "example.com",
        "b-ok-1.example.test",
        "b-ok-2.example.test",
        "b-sus.example.test",
        "b-dns.example.test",
        "b-probe.example.test",
    ]:
        raise AssertionError(f"站点明细顺序异常: {detail_hosts}")
    if probe_page.locator("[data-analytics-run-availability]").inner_text().strip() != "50.0%":
        raise AssertionError("轮次明细可用率异常")
    run_counts_text = probe_page.locator("[data-analytics-run-counts]").inner_text()
    for fragment in (
        "正常 3",
        "疑似停止解析 1",
        "解析异常 1",
        "无法访问 0",
        "HTTP 状态异常 0",
        "探测失败 1",
    ):
        if fragment not in run_counts_text:
            raise AssertionError(f"轮次明细计数缺失 {fragment}: {run_counts_text}")
    if "判定标准" not in probe_page.locator(
        ".site-probe-analytics-sites-table thead"
    ).inner_text():
        raise AssertionError("历史分析站点明细缺少判定标准列")
    sus_row_text = probe_page.locator(
        '[data-analytics-site-row="b-sus.example.test"]'
    ).inner_text()
    if "页面命中停止解析特征" not in sus_row_text:
        raise AssertionError(f"站点明细原因未显示: {sus_row_text}")

    probe_page.locator("[data-analytics-verdict-filter-trigger]").click()
    probe_page.wait_for_selector('[data-analytics-verdict-option="abnormal"]', timeout=5_000)
    probe_page.locator('[data-analytics-verdict-option="abnormal"]').click()
    analytics_wait_rows(2)
    filter_bar_text = probe_page.locator("[data-active-filter-bar]").inner_text()
    if "筛选后 2 / 全部 6" not in filter_bar_text or "站点异常" not in filter_bar_text:
        raise AssertionError(f"结论筛选生效条异常: {filter_bar_text}")
    probe_page.locator('input[aria-label="搜索站点主机"]').fill("sus")
    analytics_wait_rows(1)
    if not probe_page.locator('[data-analytics-site-row="b-sus.example.test"]').is_visible():
        raise AssertionError("站点搜索与结论筛选取交集结果异常")
    probe_page.locator('input[aria-label="搜索站点主机"]').fill("no-such-site")
    probe_page.wait_for_selector("[data-analytics-site-empty]", timeout=5_000)
    probe_page.locator("[data-analytics-clear-filters]").click()
    analytics_wait_rows(6)
    if probe_page.locator('input[aria-label="搜索站点主机"]').input_value() != "":
        raise AssertionError("清除站点筛选未清空搜索框")
    if "全部结论" not in probe_page.locator(
        "[data-analytics-verdict-filter-trigger]"
    ).inner_text():
        raise AssertionError("清除站点筛选未恢复结论筛选")
    probe_page.locator("[data-analytics-verdict-filter-trigger]").click()
    probe_page.wait_for_selector('[data-analytics-verdict-option="probe_error"]', timeout=5_000)
    probe_page.locator('[data-analytics-verdict-option="probe_error"]').click()
    analytics_wait_rows(1)
    probe_page.locator("[data-active-filter-bar] .chip-remove").first.click()
    analytics_wait_rows(6)
    probe_page.locator("[data-analytics-verdict-filter-trigger]").click()
    probe_page.wait_for_selector(
        '[data-analytics-verdict-option="http_status_error"]', timeout=5_000
    )
    probe_page.locator(
        '[data-analytics-verdict-option="http_status_error"]'
    ).click()
    probe_page.wait_for_selector("[data-analytics-site-empty]", timeout=5_000)
    probe_page.locator("[data-analytics-clear-filters]").click()
    analytics_wait_rows(6)

    probe_page.locator("[data-analytics-open-run-detail]").click()
    probe_page.wait_for_selector(".site-probe-run-detail-modal", timeout=10_000)
    probe_page.wait_for_selector('[data-run-detail-status="done"]', timeout=10_000)
    detail_dialog = probe_page.locator(".site-probe-run-detail-modal")
    detail_dialog.locator('[data-run-item="example.com"]').wait_for(timeout=5_000)
    if detail_dialog.locator("[data-run-item]").count() != 6:
        raise AssertionError("历史分析打开的轮次详情项数量异常")
    detail_dialog.locator("header button[aria-label='关闭']").click()
    probe_page.wait_for_selector(
        ".site-probe-run-detail-modal", state="detached", timeout=5_000
    )
    probe_page.locator("[data-analytics-back]").click()
    probe_page.wait_for_selector('[data-analytics-run-row="sp-analytics-03"]', timeout=10_000)
    if analytics_url_param("run") is not None:
        raise AssertionError("返回轮次列表后 URL 仍保留 run 参数")

    # 最新轮 55 项：本地分页、已移出清单标注与搜索
    probe_page.locator('[data-analytics-run-open="sp-analytics-03"]').click()
    probe_page.wait_for_selector('[data-analytics-run-detail="sp-analytics-03"]', timeout=10_000)
    analytics_wait_rows(50)
    example_host_text = probe_page.locator(
        '[data-analytics-site-row="example.com"]'
    ).inner_text()
    removed_host_text = probe_page.locator(
        '[data-analytics-site-row="removed.example.test"]'
    ).inner_text()
    if "已移出清单" in example_host_text or "已移出清单" not in removed_host_text:
        raise AssertionError(
            f"已移出清单标注异常: {example_host_text} / {removed_host_text}"
        )
    if "仅 HTTP 200（严格）" not in example_host_text:
        raise AssertionError(
            f"站点明细未显示轮次冻结判定标准: {example_host_text}"
        )
    footer = probe_page.locator(".site-probe-analytics-detail-footer")
    if "第 1–50 条，共 55 条" not in footer.inner_text():
        raise AssertionError(f"站点明细分页首屏摘要异常: {footer.inner_text()}")
    assert_table_toolbar_polish(
        ".site-probe-analytics-detail-toolbar",
        "历史分析站点明细工具栏",
        expected_search_label="搜索主机",
    )
    detail_card = probe_page.locator('[data-analytics-run-detail="sp-analytics-03"]')
    detail_card.scroll_into_view_if_needed()
    probe_page.screenshot(
        path=os.path.join(shots, "site_probes_analytics_run_detail_1440.png")
    )
    probe_page.locator(
        'nav[aria-label="站点明细分页"] button[aria-label="下一页"]'
    ).click()
    analytics_wait_rows(5)
    if "第 51–55 条，共 55 条" not in footer.inner_text():
        raise AssertionError(f"站点明细第二页摘要异常: {footer.inner_text()}")
    probe_page.locator('input[aria-label="搜索站点主机"]').fill("removed")
    analytics_wait_rows(1)
    if "筛选前 55 条" not in footer.inner_text():
        raise AssertionError(f"站点明细筛选后页脚未保留筛选前总数: {footer.inner_text()}")
    probe_page.locator("[data-active-filter-bar] .chip-remove").first.click()
    analytics_wait_rows(50)
    probe_page.locator("[data-analytics-verdict-filter-trigger]").click()
    probe_page.wait_for_selector('[data-analytics-verdict-option="abnormal"]', timeout=5_000)
    probe_page.locator('[data-analytics-verdict-option="abnormal"]').click()
    analytics_wait_rows(4)
    verdicts = probe_page.locator("[data-analytics-site-row]").evaluate_all(
        "(els) => els.map((el) => el.getAttribute('data-site-verdict'))"
    )
    if verdicts != [
        "suspected_suspended",
        "suspected_suspended",
        "dns_error",
        "web_unreachable",
    ]:
        raise AssertionError(f"站点异常筛选结果异常: {verdicts}")
    probe_page.locator("[data-active-filter-bar] button.filter-chips-clear").click()
    analytics_wait_rows(50)
    probe_page.locator("[data-analytics-back]").click()
    probe_page.wait_for_selector('[data-analytics-run-row="sp-analytics-03"]', timeout=10_000)

    # 结论构成、图例显隐、tooltip 与数据表替代
    probe_page.locator('[data-analytics-view="composition"]').click()
    probe_page.wait_for_selector('[data-analytics-chart="composition"] canvas', timeout=10_000)
    if probe_page.locator("[data-analytics-legend]").count() != 6:
        raise AssertionError("结论构成图例按钮数量异常")
    if probe_page.locator('[data-analytics-legend="http_status_error"]').count() != 1:
        raise AssertionError("结论构成图例缺少 HTTP 状态异常")
    composition_tooltip = analytics_tooltip("composition")
    if (
        "正常" not in composition_tooltip
        or "疑似停止解析" not in composition_tooltip
        or "HTTP 状态异常" not in composition_tooltip
        or "合计 / 目标站点" not in composition_tooltip
    ):
        raise AssertionError(f"结论构成 tooltip 内容异常: {composition_tooltip}")
    probe_page.screenshot(
        path=os.path.join(shots, "site_probes_analytics_composition_1440.png")
    )
    legend_probe = probe_page.locator('[data-analytics-legend="probe_error"]')
    legend_probe.click()
    if legend_probe.get_attribute("aria-pressed") != "false":
        raise AssertionError("图例隐藏后 aria-pressed 未变为 false")
    probe_page.wait_for_function(
        "() => !document.querySelector('[data-analytics-chart=\"composition\"]')"
        ".getAttribute('aria-label').includes('探测失败')",
        timeout=5_000,
    )
    legend_probe.click()
    probe_page.wait_for_function(
        "() => document.querySelector('[data-analytics-chart=\"composition\"]')"
        ".getAttribute('aria-label').includes('探测失败')",
        timeout=5_000,
    )
    probe_page.locator('[data-analytics-view="table"]').click()
    probe_page.wait_for_selector("[data-analytics-points-table]", timeout=5_000)
    point_rows = probe_page.locator("[data-analytics-point-row]").evaluate_all(
        "(els) => els.map((el) => el.getAttribute('data-analytics-point-row'))"
    )
    if point_rows != ["sp-analytics-01", "sp-analytics-02", "sp-analytics-03"]:
        raise AssertionError(f"数据表行顺序异常: {point_rows}")
    if "HTTP 状态异常" not in probe_page.locator(
        "[data-analytics-points-table] thead"
    ).inner_text():
        raise AssertionError("历史分析数据表缺少 HTTP 状态异常列")
    table_row_a = probe_page.locator('[data-analytics-point-row="sp-analytics-03"]').inner_text()
    if "90.9%" not in table_row_a or "55 / 55" not in table_row_a:
        raise AssertionError(f"数据表最新轮数值异常: {table_row_a}")
    probe_page.locator('[data-analytics-view="trend"]').click()
    probe_page.wait_for_selector('[data-analytics-chart="trend"] canvas', timeout=10_000)

    # 范围与触发筛选：URL 同步、旧数据保留、默认值省略与 run 清理
    probe_page.locator('[data-analytics-range="7d"]').click()
    analytics_metric("valid-runs", "4 / 4")
    analytics_metric("availability", "82.1%")
    probe_page.wait_for_selector('[data-analytics-run-row="sp-analytics-00"]', timeout=10_000)
    if analytics_url_param("range") != "7d":
        raise AssertionError("切换 7 天后 URL 未写入 range=7d")
    if "0.0%" not in probe_page.locator('[data-analytics-run-row="sp-analytics-00"]').inner_text():
        raise AssertionError("仅探测失败轮次可用率应显示 0.0%")
    probe_page.locator("[data-analytics-trigger]").select_option("scheduled")
    analytics_metric("availability", "85.3%")
    analytics_metric("valid-runs", "3 / 3")
    probe_page.wait_for_function(
        "() => !document.querySelector('[data-analytics-run-row=\"sp-analytics-02\"]')",
        timeout=10_000,
    )
    if analytics_url_param("trigger") != "scheduled":
        raise AssertionError("切换触发筛选后 URL 未写入 trigger=scheduled")
    probe_page.locator('[data-analytics-range="24h"]').click()
    analytics_metric("valid-runs", "2 / 2")
    if analytics_url_param("range") is not None:
        raise AssertionError("24 小时默认值不应留在 URL")
    probe_page.locator("[data-analytics-trigger]").select_option("manual")
    analytics_metric("availability", "50.0%")
    analytics_metric("valid-runs", "1 / 1")
    if analytics_url_param("trigger") != "manual":
        raise AssertionError("手动筛选 URL 未写入 trigger=manual")
    probe_page.locator("[data-analytics-trigger]").select_option("all")
    analytics_metric("availability", "84.6%")
    analytics_metric("valid-runs", "3 / 3")
    if probe_page.evaluate("() => window.location.search") != "?tab=analytics":
        raise AssertionError(
            "恢复默认筛选后 URL 未规范化为 ?tab=analytics: "
            + str(probe_page.evaluate("() => window.location.search"))
        )

    # 选中的轮次在切换范围/触发后被清除
    probe_page.locator('[data-analytics-run-row="sp-analytics-02"]').click()
    probe_page.wait_for_selector('[data-analytics-run-detail="sp-analytics-02"]', timeout=10_000)
    probe_page.locator("[data-analytics-trigger]").select_option("scheduled")
    probe_page.wait_for_function(
        "() => document.querySelector('[data-analytics-run-detail]') === null"
        " && new URLSearchParams(window.location.search).get('run') === null",
        timeout=5_000,
    )
    if analytics_url_param("trigger") != "scheduled":
        raise AssertionError("切换触发筛选后 URL 未保留 trigger=scheduled")
    probe_page.locator("[data-analytics-trigger]").select_option("all")
    analytics_metric("availability", "84.6%")

    # 深链：非法值规范化、默认值省略但保留 run、非法 run 返回 404 提示
    probe_page.goto(
        f"{base}/probes?tab=analytics&range=bad&trigger=nope&run=",
        wait_until="domcontentloaded",
    )
    probe_page.wait_for_function(
        "() => window.location.search === '?tab=analytics'", timeout=5_000
    )
    analytics_metric("availability", "84.6%")
    probe_page.goto(
        f"{base}/probes?tab=analytics&range=24h&trigger=all&run=sp-analytics-02",
        wait_until="domcontentloaded",
    )
    probe_page.wait_for_function(
        "() => window.location.search === '?tab=analytics&run=sp-analytics-02'",
        timeout=5_000,
    )
    probe_page.wait_for_selector('[data-analytics-run-detail="sp-analytics-02"]', timeout=10_000)
    analytics_wait_rows(6)
    probe_page.locator("[data-analytics-back]").click()
    probe_page.wait_for_selector('[data-analytics-run-row="sp-analytics-03"]', timeout=10_000)
    if probe_page.evaluate("() => window.location.search") != "?tab=analytics":
        raise AssertionError("轮次明细返回后 URL 异常")

    expected_resource_errors["remaining"] += 1
    probe_page.goto(
        f"{base}/probes?tab=analytics&run=missing-run",
        wait_until="domcontentloaded",
    )
    probe_page.wait_for_selector("[data-analytics-run-detail] .empty-title", timeout=10_000)
    if "轮次不可查看" not in probe_page.locator(
        "[data-analytics-run-detail] .empty-title"
    ).inner_text():
        raise AssertionError("非法 run 深链未显示 404 提示")
    probe_page.locator("[data-analytics-back]").click()
    probe_page.wait_for_selector('[data-analytics-run-row="sp-analytics-03"]', timeout=10_000)
    probe_page.wait_for_function(
        "() => window.location.search === '?tab=analytics'", timeout=5_000
    )

    # 无完成样本、空范围、30 天切换与刷新保留旧数据
    no_sample_run = copy.deepcopy(
        next(
            entry
            for entry in saved_analytics_runs
            if entry["run_id"] == "sp-analytics-00"
        )
    )
    no_sample_run["run_id"] = "sp-analytics-ns"
    no_sample_run["started_at"] = analytics_ts(1800)
    no_sample_run["finished_at"] = analytics_ts(1798)
    no_sample_run["items"] = []
    no_sample_run["counts"] = {
        key: 0
        for key in (
            "ok",
            "suspected_suspended",
            "dns_error",
            "web_unreachable",
            "http_status_error",
            "probe_error",
        )
    }
    no_sample_run["total"] = 0
    site_probe_state["analytics_runs"] = [no_sample_run]
    probe_page.locator("[data-analytics-refresh]").click()
    probe_page.wait_for_selector("[data-analytics-no-samples]", timeout=10_000)
    analytics_metric("availability", "—")
    analytics_metric("valid-runs", "0 / 1")
    if probe_page.locator('[data-analytics-chart="trend"]').count() != 0:
        raise AssertionError("无完成样本时不应绘制趋势图")
    if "—" not in probe_page.locator('[data-analytics-run-row="sp-analytics-ns"]').inner_text():
        raise AssertionError("无完成样本提示时轮次表仍应显示可用率 —")

    site_probe_state["analytics_runs"] = []
    probe_page.locator("[data-analytics-refresh]").click()
    probe_page.wait_for_selector("[data-analytics-empty]", timeout=10_000)
    probe_page.wait_for_selector("[data-analytics-runs-empty]", timeout=10_000)
    empty_text = probe_page.locator("[data-analytics-empty]").inner_text()
    if "仅纳入已完成的全量批量轮次" not in empty_text:
        raise AssertionError(f"历史分析空态口径说明缺失: {empty_text}")
    probe_page.locator("[data-analytics-switch-30d]").first.click()
    probe_page.wait_for_function(
        "() => new URLSearchParams(window.location.search).get('range') === '30d'",
        timeout=5_000,
    )
    site_probe_state["analytics_runs"] = copy.deepcopy(saved_analytics_runs)
    probe_page.locator("[data-analytics-refresh]").click()
    analytics_metric("valid-runs", "4 / 4")
    probe_page.locator('[data-analytics-range="24h"]').click()
    probe_page.wait_for_function(
        "() => !new URLSearchParams(window.location.search).has('range')",
        timeout=5_000,
    )
    # 同一查询键在模拟状态切换前缓存过空结果，手动刷新读取恢复后的数据。
    probe_page.locator("[data-analytics-refresh]").click()
    analytics_metric("valid-runs", "3 / 3")
    if probe_page.evaluate("() => window.location.search") != "?tab=analytics":
        raise AssertionError("从 30 天切回 24 小时未省略默认参数")

    # 首次加载失败 -> 重试恢复；刷新失败保留旧数据与内联重试
    site_probe_state["analytics_failures"] = {"availability": 2, "runs": 2}
    expected_resource_errors["remaining"] += 4
    probe_page.goto(f"{base}/probes?tab=analytics", wait_until="domcontentloaded")
    probe_page.wait_for_function(
        """() => {
          const titles = [...document.querySelectorAll(
            '.site-probe-analytics-chart-card .empty-title, .site-probe-analytics-runs-card .empty-title'
          )].map((el) => el.textContent.trim());
          return titles.includes('历史分析读取失败') && titles.includes('轮次列表读取失败');
        }""",
        timeout=10_000,
    )
    if "模拟历史分析接口失败" not in probe_page.locator(
        ".site-probe-analytics-chart-card"
    ).inner_text():
        raise AssertionError("历史分析首次加载失败未显示服务端错误")
    probe_page.locator(
        ".site-probe-analytics-chart-card button",
        has_text="重试",
    ).first.click()
    probe_page.locator(
        ".site-probe-analytics-runs-card button",
        has_text="重试",
    ).first.click()
    analytics_metric("availability", "84.6%")
    probe_page.wait_for_selector('[data-analytics-run-row="sp-analytics-03"]', timeout=10_000)
    probe_page.wait_for_selector('[data-analytics-chart="trend"] canvas', timeout=10_000)

    site_probe_state["analytics_failures"] = {"availability": 2}
    expected_resource_errors["remaining"] += 2
    probe_page.locator("[data-analytics-refresh]").click()
    probe_page.wait_for_selector(
        ".site-probe-analytics-chart-card .error-inline", timeout=10_000
    )
    refresh_error = probe_page.locator(
        ".site-probe-analytics-chart-card .error-inline"
    ).inner_text()
    if "刷新历史分析失败，显示上次结果" not in refresh_error:
        raise AssertionError(f"刷新失败内联提示异常: {refresh_error}")
    analytics_metric("availability", "84.6%")
    if probe_page.locator('[data-analytics-chart="trend"] canvas').count() != 1:
        raise AssertionError("刷新失败后应保留旧图表")
    probe_page.locator(
        ".site-probe-analytics-chart-card .error-inline button"
    ).click()
    probe_page.wait_for_function(
        "() => document.querySelector('.site-probe-analytics-chart-card .error-inline') === null",
        timeout=10_000,
    )

    # 超过 240 轮：时间桶聚合标注与列表分页
    bucket_runs = []
    for index in range(241):
        bucket_runs.append(
            {
                "run_id": f"sp-bucket-{index:03d}",
                "trigger": "scheduled",
                "started_at": analytics_ts(60 + (index % 240) * 2),
                "finished_at": analytics_ts(59 + (index % 240) * 2),
                "elapsed_ms": 1000,
                "total": 1,
                "counts": {
                    "ok": 1,
                    "suspected_suspended": 0,
                    "dns_error": 0,
                    "web_unreachable": 0,
                    "http_status_error": 0,
                    "probe_error": 0,
                },
                "items": [],
            }
        )
    site_probe_state["analytics_runs"] = bucket_runs
    probe_page.locator("[data-analytics-refresh]").click()
    probe_page.wait_for_selector(
        '.site-probe-analytics-chart[data-analytics-granularity="bucket"]',
        timeout=10_000,
    )
    granularity_text = probe_page.locator(
        '.site-probe-analytics-chart-meta [data-analytics-granularity="bucket"]'
    ).inner_text()
    if "每 15 分钟聚合" not in granularity_text:
        raise AssertionError(f"桶聚合粒度标注异常: {granularity_text}")
    analytics_metric("availability", "100.0%")
    analytics_metric("valid-runs", "241 / 241")
    if (
        probe_page.locator(
            ".site-probe-analytics-runs-card .site-probe-tab-head .zones-count"
        ).count()
        != 0
    ):
        raise AssertionError("轮次列表头部不应重复显示总数小字")
    runs_footer = probe_page.locator(".site-probe-analytics-runs-footer")
    if "第 1–20 条，共 241 条轮次" not in runs_footer.inner_text():
        raise AssertionError(f"轮次列表分页摘要异常: {runs_footer.inner_text()}")
    if probe_page.locator("[data-analytics-run-row]").count() != 20:
        raise AssertionError("轮次列表默认每页 20 条异常")

    site_probe_state["analytics_runs"] = copy.deepcopy(saved_analytics_runs)
    probe_page.locator("[data-analytics-refresh]").click()
    analytics_metric("valid-runs", "3 / 3")
    probe_page.wait_for_selector('[data-analytics-chart="trend"] canvas', timeout=10_000)
    if probe_page.locator('.site-probe-analytics-chart[data-analytics-granularity="run"]').count() != 1:
        raise AssertionError("恢复逐轮数据后图表粒度未回到 run")

    # 历史分析响应式：1440/1280/1024/768/390 无页面级横滚，内部表格可横向滚动
    for width, height in ((1440, 1000), (1280, 900), (1024, 900), (768, 900), (390, 900)):
        probe_page.set_viewport_size({"width": width, "height": height})
        wait_for_layout(probe_page)
        overflow = probe_page.evaluate(
            "document.documentElement.scrollWidth - window.innerWidth"
        )
        if overflow > 1:
            raise AssertionError(f"{width} 历史分析页面横滚 {overflow}px")
        panel_overflow = probe_page.evaluate(
            """() => {
              const panel = document.querySelector('.site-probe-analytics-panel');
              return panel ? panel.scrollWidth - panel.clientWidth : 0;
            }"""
        )
        if panel_overflow > 1:
            raise AssertionError(f"{width} 历史分析面板横滚 {panel_overflow}px")
        if width == 1440:
            probe_page.screenshot(
                path=os.path.join(shots, "site_probes_analytics_1440.png")
            )
        if width == 390:
            analytics_assert_controls_aligned("390", check_refresh=False)
            probe_page.screenshot(
                path=os.path.join(shots, "site_probes_analytics_390.png"),
                full_page=True,
            )
            scroller = probe_page.locator(".site-probe-analytics-runs-card .site-probe-analytics-table-scroll")
            scroller.evaluate("(el) => { el.scrollLeft = 120; }")
            if scroller.evaluate("(el) => el.scrollLeft") <= 0:
                raise AssertionError("390 轮次表未在自身容器内横向滚动")
            probe_page.locator('[data-analytics-run-open="sp-analytics-02"]').click()
            probe_page.wait_for_selector('[data-analytics-run-detail="sp-analytics-02"]', timeout=10_000)
            analytics_wait_rows(6)
            if (
                probe_page.evaluate(
                    "document.documentElement.scrollWidth - window.innerWidth"
                )
                > 1
            ):
                raise AssertionError("390 轮次站点明细页面横滚")
            probe_page.locator("[data-analytics-back]").click()
            probe_page.wait_for_selector('[data-analytics-run-row="sp-analytics-03"]', timeout=10_000)
            probe_page.locator('[data-analytics-view="composition"]').click()
            probe_page.wait_for_selector('[data-analytics-chart="composition"] canvas', timeout=10_000)
            if (
                probe_page.evaluate(
                    "document.documentElement.scrollWidth - window.innerWidth"
                )
                > 1
            ):
                raise AssertionError("390 结论构成图页面横滚")
            probe_page.locator('[data-analytics-view="trend"]').click()
            probe_page.wait_for_selector('[data-analytics-chart="trend"] canvas', timeout=10_000)
    probe_page.set_viewport_size({"width": 1440, "height": 1000})
    probe_page.locator('[data-site-probe-tab="sites"]').click()
    probe_page.wait_for_selector(".site-probe-overview", timeout=10_000)

    # 响应式：默认断点视图、单行工具栏分档、窄屏搜索/摘要、密度持久化与减少动效
    timer.mark("响应式：默认视图、工具栏分档、窄屏搜索/摘要与密度持久化。")
    probe_page.set_viewport_size({"width": 1440, "height": 1000})
    probe_page.evaluate(
        "localStorage.removeItem('cf-site-probes-view-mode');"
        " localStorage.removeItem('cf-site-probes-card-display-mode')"
    )
    probe_page.reload(wait_until="domcontentloaded")
    probe_page.wait_for_selector("[data-site-probes-page]", timeout=10_000)
    probe_page.wait_for_selector('[data-site-row="example.com"]', timeout=10_000)
    if (
        probe_page.locator(".site-probe-table-wrap").count() != 1
        or probe_page.locator(".site-probe-cards .zone-card").count() != 0
    ):
        raise AssertionError("1440 未保存视图偏好时默认应为表格视图")
    expected_tiers = {
        1440: "wide",
        1280: "wide",
        1024: "wide",
        801: "medium",
        800: "compact",
        768: "compact",
        390: "compact",
        320: "compact",
    }
    for width, height in (
        (1440, 1000),
        (1280, 900),
        (1024, 900),
        (801, 900),
        (800, 900),
        (768, 900),
        (390, 900),
        (320, 900),
    ):
        probe_page.set_viewport_size({"width": width, "height": height})
        wait_for_layout(probe_page)
        tier = assert_probe_toolbar_single_row(probe_page, width)
        if tier != expected_tiers[width]:
            raise AssertionError(f"{width} 站点工具栏分档异常: {tier!r}")
        if width > 800:
            if (
                probe_page.locator(".site-probe-table-wrap").count() != 1
                or probe_page.locator(".site-probe-cards .zone-card").count() != 0
            ):
                raise AssertionError(f"{width} 默认应挂载表格且不挂载卡片")
        else:
            if probe_page.locator(".site-probe-table-wrap").count() != 0:
                raise AssertionError(f"{width} 窄屏不应挂载桌面表格")
            if not probe_page.locator(".site-probe-cards .zone-card").first.is_visible():
                raise AssertionError(f"{width} 窄屏未显示卡片")
            column_positions = probe_page.locator("[data-site-card]").evaluate_all(
                "(els) => [...new Set(els.map((el) => Math.round(el.getBoundingClientRect().left)))]"
            )
            if len(column_positions) != 1:
                raise AssertionError(f"{width} 窄屏卡片应单列: {column_positions}")
        toolbar = probe_page.locator(".site-probe-toolbar")
        if width <= 800:
            if (
                probe_page.locator("[data-site-probe-search-trigger]").count() != 1
                or toolbar.locator(".zones-search").count() != 0
                or toolbar.locator(".filter-trigger").count() != 0
                or toolbar.locator("[data-table-display-trigger]").count() != 0
                or toolbar.locator("[data-selection-scope-trigger]").count() != 0
                or toolbar.locator(".site-probe-view-switch").count() != 0
            ):
                raise AssertionError(f"{width} 窄屏工具栏应收为搜索图标与更多操作")
        elif width == 801:
            if (
                toolbar.locator(".filter-trigger").count() != 1
                or toolbar.locator("[data-table-display-trigger]").count() != 1
                or toolbar.locator("[data-selection-scope-trigger]").count() != 1
                or toolbar.locator(".site-probe-view-switch").count() != 0
            ):
                raise AssertionError("801 中档工具栏内联/更多分档异常")
        else:
            if toolbar.locator(".site-probe-view-switch").count() != 1:
                raise AssertionError(f"{width} 宽档工具栏缺少内联视图切换")
        if width >= 1280:
            metric_tops = probe_page.locator("[data-site-probe-metric]").evaluate_all(
                "(els) => [...new Set(els.map((el) => Math.round(el.getBoundingClientRect().top)))]"
            )
            if len(metric_tops) != 1:
                raise AssertionError(f"{width} 下 10 张 KPI 卡应单行展示: {metric_tops}")
        if width >= 768:
            schedule_geometry = probe_page.evaluate(
                """() => {
                  const pick = (selector) => {
                    const el = document.querySelector(selector);
                    if (!el) return null;
                    const box = el.getBoundingClientRect();
                    return { x: box.x, y: box.y, right: box.right, bottom: box.bottom, centerY: box.y + box.height / 2 };
                  };
                  return {
                    overview: pick('.site-probe-overview'),
                    card: pick('[data-site-probe-schedule]'),
                    runAll: pick('[data-site-probe-run-all]'),
                    interval: pick('.site-probe-schedule-interval'),
                  };
                }"""
            )
            overview_box = schedule_geometry["overview"]
            card_box = schedule_geometry["card"]
            run_all_box = schedule_geometry["runAll"]
            interval_box = schedule_geometry["interval"]
            if (
                not overview_box
                or not card_box
                or not run_all_box
                or not interval_box
                or card_box["x"] - overview_box["x"] > 26
                or overview_box["right"] - card_box["right"] > 26
                or run_all_box["x"] < card_box["x"]
                or run_all_box["right"] > card_box["right"]
                or interval_box["right"] > run_all_box["x"] + 1
                or run_all_box["x"] - interval_box["right"] > 16
                or abs(interval_box["centerY"] - run_all_box["centerY"]) > 3
            ):
                raise AssertionError(
                    f"{width} 概览第一行/每 x 分钟与立即拨测并排布局失衡: {schedule_geometry}"
                )
        if width == 390:
            probe_page.screenshot(
                path=os.path.join(shots, "site_probes_390.png"), full_page=True
            )

    # 390 窄屏：搜索图标按钮 + 底部搜索弹窗
    probe_page.set_viewport_size({"width": 390, "height": 900})
    wait_for_layout(probe_page)
    probe_page.wait_for_selector(".site-probe-cards .zone-card", timeout=5_000)
    search_trigger = probe_page.locator("[data-site-probe-search-trigger]")
    if (
        search_trigger.get_attribute("aria-label") != "搜索站点"
        or search_trigger.get_attribute("aria-haspopup") != "dialog"
        or search_trigger.get_attribute("aria-expanded") != "false"
    ):
        raise AssertionError("390 搜索图标按钮可访问属性异常")
    search_trigger.click()
    search_sheet = probe_page.locator("dialog.table-sheet.zones-search-sheet")
    search_sheet.wait_for(state="visible", timeout=5_000)
    if not search_sheet.evaluate("el => el.matches(':modal')"):
        raise AssertionError("390 搜索弹窗未通过 showModal 打开")
    if search_trigger.get_attribute("aria-expanded") != "true":
        raise AssertionError("390 搜索图标按钮展开态未同步")
    search_input = search_sheet.get_by_label("搜索站点", exact=True)
    if not probe_page.evaluate(
        "document.activeElement?.getAttribute('aria-label') === '搜索站点' && document.activeElement?.closest('dialog.zones-search-sheet') !== null"
    ):
        raise AssertionError("390 搜索弹窗打开后未自动聚焦输入框")
    search_input.fill("shop")
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-card]').length === 1"
        ' && !!document.querySelector(\'[data-site-card="shop.example.net"]\')',
        timeout=5_000,
    )
    search_sheet.get_by_role("button", name="清空搜索", exact=True).click()
    if search_input.input_value() != "":
        raise AssertionError("390 搜索弹窗清除搜索未清空输入")
    if not probe_page.evaluate(
        "document.activeElement?.getAttribute('aria-label') === '搜索站点' && document.activeElement?.closest('dialog.zones-search-sheet') !== null"
    ):
        raise AssertionError("390 搜索弹窗清除后未回焦输入框")
    search_input.fill("example")
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-card]').length > 1"
        ' && !!document.querySelector(\'[data-site-card="example.com"]\')',
        timeout=5_000,
    )
    search_input.press("Enter")
    search_sheet.wait_for(state="detached", timeout=5_000)
    wait_for_layout(probe_page)
    if not probe_page.evaluate(
        "document.activeElement?.hasAttribute('data-site-probe-search-trigger')"
    ):
        raise AssertionError("390 搜索 Enter 关闭后未回焦搜索图标按钮")
    if (
        search_trigger.get_attribute("data-active") != "true"
        or search_trigger.get_attribute("aria-label") != "搜索站点，已有搜索条件"
    ):
        raise AssertionError("390 搜索图标按钮激活态未同步")
    search_trigger.click()
    search_sheet.wait_for(state="visible", timeout=5_000)
    search_sheet.get_by_role("button", name="完成", exact=True).click()
    search_sheet.wait_for(state="detached", timeout=5_000)
    search_trigger.click()
    search_sheet.wait_for(state="visible", timeout=5_000)
    probe_page.mouse.click(10, 10)
    search_sheet.wait_for(state="detached", timeout=5_000)
    search_trigger.click()
    search_sheet.wait_for(state="visible", timeout=5_000)
    probe_page.keyboard.press("Escape")
    search_sheet.wait_for(state="detached", timeout=5_000)
    wait_for_layout(probe_page)
    if not probe_page.evaluate(
        "document.activeElement?.hasAttribute('data-site-probe-search-trigger')"
    ):
        raise AssertionError("390 搜索弹窗关闭后未回焦搜索图标按钮")
    probe_bar = probe_page.locator(".site-probes-panel [data-active-filter-bar]")
    probe_bar.get_by_role("button", name="移除筛选：搜索 example", exact=True).click()
    probe_page.wait_for_function(
        "document.querySelectorAll('[data-site-card]').length > 1"
        " && document.querySelector('.site-probes-panel [data-active-filter-bar]') === null",
        timeout=5_000,
    )

    # 390 窄屏摘要抽屉为模态底部弹窗：遮罩、焦点圈定、正文内滚、关闭/遮罩回焦。
    example_card = probe_page.locator('[data-site-card="example.com"]')
    example_host_button = example_card.locator(".site-probe-host-button")
    example_host_button.click()
    summary_sheet = probe_page.locator("dialog.table-sheet.side-summary-sheet")
    summary_sheet.wait_for(state="visible", timeout=5_000)
    if (
        summary_sheet.get_attribute("aria-modal") != "true"
        or not summary_sheet.evaluate("el => el.matches(':modal')")
        or summary_sheet.locator("h2").inner_text().strip() != "example.com"
        or summary_sheet.locator("[data-summary-action]").count() != 4
    ):
        raise AssertionError("390 站点摘要未以模态底部弹窗打开")
    wait_for_animations(probe_page, "dialog.side-summary-sheet")
    summary_metrics = probe_page.evaluate(
        """() => {
          const modal = document.querySelector('dialog.table-sheet.side-summary-sheet');
          const body = modal?.querySelector('.table-sheet-body');
          const box = modal?.getBoundingClientRect();
          const active = document.activeElement;
          return {
            within: Boolean(box && box.left >= -1 && box.right <= window.innerWidth + 1),
            bottom: box ? Math.round(window.innerHeight - box.bottom) : null,
            overflow: document.documentElement.scrollWidth - window.innerWidth,
            bodyOverflowY: body ? getComputedStyle(body).overflowY : '',
            activeInside: Boolean(active && modal.contains(active)),
          };
        }"""
    )
    if (
        not summary_metrics["within"]
        or summary_metrics["bottom"] != 0
        or summary_metrics["overflow"] > 1
        or summary_metrics["bodyOverflowY"] not in {"auto", "scroll"}
        or not summary_metrics["activeInside"]
    ):
        raise AssertionError(f"390 站点摘要弹窗形态异常: {summary_metrics}")
    for _ in range(6):
        probe_page.keyboard.press("Tab")
        if not probe_page.evaluate(
            "() => { const modal = document.querySelector('dialog.side-summary-sheet'); return Boolean(modal && document.activeElement && modal.contains(document.activeElement)); }"
        ):
            raise AssertionError("390 站点摘要弹窗焦点未圈定在弹窗内")
    probe_page.screenshot(path=os.path.join(shots, "site_probes_summary_sheet_390.png"))
    summary_sheet.locator(".table-sheet-close").click()
    summary_sheet.wait_for(state="detached", timeout=5_000)
    wait_for_layout(probe_page)
    if not probe_page.evaluate(
        "document.activeElement?.classList.contains('site-probe-host-button') && document.activeElement?.closest('[data-site-card]')?.getAttribute('data-site-card') === 'example.com'"
    ):
        raise AssertionError("390 摘要关闭后未回焦卡片主机名按钮")
    example_expand = example_card.locator(".zone-card-expand")
    example_expand.click()
    summary_sheet.wait_for(state="visible", timeout=5_000)
    probe_page.keyboard.press("Escape")
    summary_sheet.wait_for(state="detached", timeout=5_000)
    wait_for_layout(probe_page)
    if not probe_page.evaluate(
        "document.activeElement?.classList.contains('zone-card-expand') && document.activeElement?.closest('[data-site-card]')?.getAttribute('data-site-card') === 'example.com'"
    ):
        raise AssertionError("390 摘要 Esc 关闭后未回焦展开按钮")
    example_expand.click()
    summary_sheet.wait_for(state="visible", timeout=5_000)
    probe_page.mouse.click(10, 10)
    summary_sheet.wait_for(state="detached", timeout=5_000)
    wait_for_layout(probe_page)
    if not probe_page.evaluate(
        "document.activeElement?.closest('[data-site-card]')?.getAttribute('data-site-card') === 'example.com'"
    ):
        raise AssertionError("390 摘要遮罩关闭后未回焦卡片触发元素")

    # 卡片密度持久化、显式表格跨断点保持、非法值回退与读写异常内存态。
    sheet = open_probe_more(probe_page)
    if (
        sheet.locator('[data-toolbar-action="condition-filter"]').count() != 1
        or sheet.locator('[data-toolbar-action="display-options"]').count() != 1
        or sheet.locator('[data-toolbar-action="selection-scope"]').count() != 1
        or sheet.locator('[aria-label="列表视图"]').count() != 1
        or sheet.locator('[aria-label="卡片显示模式"]').count() != 1
    ):
        raise AssertionError("390 更多操作缺少紧凑档动作、视图切换或卡片显示分区")
    sheet.locator('[aria-label="卡片显示模式"]').get_by_role(
        "button", name="详细", exact=True
    ).click()
    wait_probe_more_closed(probe_page, sheet)
    probe_page.wait_for_function(
        "document.activeElement?.hasAttribute('data-toolbar-more-trigger') === true",
        timeout=5_000,
    )
    if (
        probe_page.evaluate("localStorage.getItem('cf-site-probes-card-display-mode')")
        != "detailed"
        or probe_page.locator('[data-site-card="example.com"]').get_attribute(
            "data-display-mode"
        )
        != "detailed"
    ):
        raise AssertionError("390 卡片详细密度未生效或未持久化")
    probe_page.reload(wait_until="domcontentloaded")
    probe_page.wait_for_selector("[data-site-probes-page]", timeout=10_000)
    probe_page.wait_for_selector('[data-site-card="example.com"]', timeout=10_000)
    if probe_page.locator('[data-site-card="example.com"]').get_attribute(
        "data-display-mode"
    ) != "detailed":
        raise AssertionError("390 刷新后未保持卡片详细密度")
    sheet = open_probe_more(probe_page)
    sheet.locator('[aria-label="列表视图"]').get_by_role(
        "button", name="表格视图", exact=True
    ).click()
    wait_probe_more_closed(probe_page, sheet)
    probe_page.wait_for_selector(".site-probe-table", timeout=5_000)
    if (
        probe_page.locator(".site-probe-cards .zone-card").count() != 0
        or probe_page.evaluate("localStorage.getItem('cf-site-probes-view-mode')") != "table"
        or probe_page.evaluate("localStorage.getItem('cf-site-probes-card-display-mode')")
        != "detailed"
    ):
        raise AssertionError("390 显式表格偏好未持久化或影响密度键")
    table_wrap_metrics = probe_page.locator(".site-probe-table-wrap").evaluate(
        """(el) => ({
          display: getComputedStyle(el).display,
          overflowX: getComputedStyle(el).overflowX,
          scrollWidth: el.scrollWidth,
          clientWidth: el.clientWidth,
          pageOverflow: document.documentElement.scrollWidth - window.innerWidth,
        })"""
    )
    if (
        table_wrap_metrics["display"] == "none"
        or table_wrap_metrics["overflowX"] not in {"auto", "scroll"}
        or table_wrap_metrics["scrollWidth"] <= table_wrap_metrics["clientWidth"]
        or table_wrap_metrics["pageOverflow"] > 1
    ):
        raise AssertionError(f"390 显式表格视图横滚异常: {table_wrap_metrics}")
    probe_page.screenshot(path=os.path.join(shots, "site_probes_table_explicit_390.png"))
    probe_page.set_viewport_size({"width": 1440, "height": 900})
    wait_for_layout(probe_page)
    if (
        probe_page.locator(".site-probe-table").count() != 1
        or probe_page.locator(".site-probe-cards .zone-card").count() != 0
    ):
        raise AssertionError("显式表格偏好未跨到宽屏保持")
    probe_page.set_viewport_size({"width": 390, "height": 900})
    wait_for_layout(probe_page)
    if probe_page.locator(".site-probe-table").count() != 1:
        raise AssertionError("显式表格偏好未在窄屏保持")
    probe_page.evaluate(
        "localStorage.setItem('cf-site-probes-card-display-mode', 'invalid');"
        " localStorage.removeItem('cf-site-probes-view-mode')"
    )
    probe_page.reload(wait_until="domcontentloaded")
    probe_page.wait_for_selector("[data-site-probes-page]", timeout=10_000)
    probe_page.wait_for_selector(".site-probe-cards .zone-card", timeout=10_000)
    if (
        probe_page.locator(".zones-card-grid.site-probe-cards").get_attribute(
            "data-card-display-mode"
        )
        != "compact"
    ):
        raise AssertionError("非法密度值未回退简洁")
    probe_page.evaluate(
        "localStorage.setItem('cf-site-probes-view-mode', 'invalid')"
    )
    probe_page.reload(wait_until="domcontentloaded")
    probe_page.wait_for_selector(".site-probe-cards .zone-card", timeout=10_000)
    if probe_page.locator(".site-probe-table").count() != 0:
        raise AssertionError("非法视图偏好未回退断点默认卡片")

    density_error_page = browser.new_page(viewport={"width": 390, "height": 900})
    density_error_page.on(
        "pageerror",
        lambda exc: probe_errors.append(f"density storage pageerror: {exc}"),
    )
    density_error_page.add_init_script(
        """(() => {
          const originalGet = Storage.prototype.getItem;
          const originalSet = Storage.prototype.setItem;
          Storage.prototype.getItem = function(key) {
            if (
              key === 'cf-site-probes-card-display-mode'
              || key === 'cf-site-probes-view-mode'
            ) {
              throw new Error('blocked');
            }
            return originalGet.call(this, key);
          };
          Storage.prototype.setItem = function(key, value) {
            if (key === 'cf-site-probes-card-display-mode') {
              window.__densityWriteAttempts = (window.__densityWriteAttempts || 0) + 1;
              throw new Error('blocked');
            }
            return originalSet.call(this, key, value);
          };
        })();"""
    )
    density_error_page.route("**/api/v1/**", api)
    density_error_page.goto(f"{base}/probes", wait_until="domcontentloaded")
    density_error_page.wait_for_selector(
        ".site-probe-cards .zone-card", timeout=10_000
    )
    if (
        density_error_page.locator(".zones-card-grid.site-probe-cards").get_attribute(
            "data-card-display-mode"
        )
        != "compact"
    ):
        raise AssertionError("存储读取异常时未回退简洁卡片")
    density_sheet = open_probe_more(density_error_page)
    density_sheet.locator('[aria-label="卡片显示模式"]').get_by_role(
        "button", name="详细", exact=True
    ).click()
    wait_probe_more_closed(density_error_page, density_sheet)
    density_error_page.wait_for_function(
        "document.querySelector('[data-site-card]')?.getAttribute('data-display-mode') === 'detailed'",
        timeout=5_000,
    )
    if density_error_page.evaluate("window.__densityWriteAttempts || 0") < 1:
        raise AssertionError("存储写入异常路径未触发")
    density_error_page.close()

    # 1440：深色主题摘要与减少动效下的两级交接顺序/终态。
    probe_page.set_viewport_size({"width": 1440, "height": 900})
    wait_for_layout(probe_page)
    probe_page.wait_for_selector(".site-probe-table", timeout=5_000)
    if assert_probe_toolbar_single_row(probe_page, 1440) != "wide":
        raise AssertionError("1440 站点工具栏应回到宽档")
    probe_page.evaluate(
        "document.documentElement.setAttribute('data-theme', 'dark')"
    )
    probe_page.locator('[data-site-row="example.com"] .site-probe-host-button').click()
    probe_drawer = probe_page.locator(".side-summary-drawer")
    probe_drawer.wait_for(state="visible", timeout=5_000)
    dark_bg = probe_drawer.evaluate(
        "el => getComputedStyle(el).backgroundColor"
    )
    if dark_bg == "rgb(255, 255, 255)":
        raise AssertionError("深色主题下站点摘要抽屉背景仍为浅色")
    probe_page.keyboard.press("Escape")
    probe_drawer.wait_for(state="detached", timeout=5_000)
    wait_for_layout(probe_page)
    probe_page.evaluate(
        "document.documentElement.removeAttribute('data-theme')"
    )
    probe_page.emulate_media(reduced_motion="reduce")
    probe_page.locator('[data-site-row="example.com"] .site-probe-host-button').click()
    probe_drawer.wait_for(state="visible", timeout=5_000)
    probe_page.evaluate(
        """() => {
          window.__probeLayerOverlap = false;
          window.__probeLayerObserver?.disconnect();
          const check = () => {
            if (
              document.querySelector('.side-summary-drawer') &&
              document.querySelector('.site-probe-detail-modal')
            ) {
              window.__probeLayerOverlap = true;
            }
          };
          window.__probeLayerObserver = new MutationObserver(check);
          window.__probeLayerObserver.observe(document.body, {
            childList: true,
            subtree: true,
          });
          check();
        }"""
    )
    probe_drawer.locator('[data-summary-action="detail"]').click()
    probe_page.wait_for_selector(".site-probe-detail-modal", timeout=10_000)
    probe_drawer.wait_for(state="detached", timeout=5_000)
    if probe_page.evaluate("window.__probeLayerOverlap === true"):
        raise AssertionError("减少动效下摘要与详情弹窗叠层")
    probe_page.locator(
        ".site-probe-detail-modal header button[aria-label='关闭']"
    ).click()
    probe_page.wait_for_selector(
        ".site-probe-detail-modal", state="detached", timeout=5_000
    )
    probe_page.wait_for_function(
        "document.activeElement?.classList.contains('site-probe-host-button') && document.activeElement?.closest('[data-site-row]')?.getAttribute('data-site-row') === 'example.com'",
        timeout=5_000,
    )
    probe_page.locator('[data-site-row="example.com"] .site-probe-host-button').click()
    probe_drawer.wait_for(state="visible", timeout=5_000)
    probe_page.keyboard.press("Escape")
    probe_drawer.wait_for(state="detached", timeout=5_000)
    wait_for_layout(probe_page)
    if not probe_page.evaluate(
        "document.activeElement?.classList.contains('site-probe-host-button') && document.activeElement?.closest('[data-site-row]')?.getAttribute('data-site-row') === 'example.com'"
    ):
        raise AssertionError("减少动效下摘要 Esc 关闭未回焦触发元素")
    probe_page.emulate_media(reduced_motion="no-preference")

    # 390 下打开站点详情与设置弹窗不横滚
    probe_page.set_viewport_size({"width": 390, "height": 900})
    wait_for_layout(probe_page)
    probe_page.wait_for_selector('[data-site-card="example.com"]', timeout=10_000)
    click_site_row_action(probe_page, "example.com", "detail")
    probe_page.wait_for_selector(".site-probe-detail-modal", timeout=10_000)
    detail_overflow = probe_page.evaluate(
        """() => {
          const modal = document.querySelector('.site-probe-detail-modal');
          return modal ? modal.scrollWidth - modal.clientWidth : 0;
        }"""
    )
    if detail_overflow > 1:
        raise AssertionError(f"390 站点详情弹窗横滚 {detail_overflow}px")
    probe_page.locator(
        ".site-probe-detail-modal header button[aria-label='关闭']"
    ).click()
    probe_page.wait_for_selector(".site-probe-detail-modal", state="detached", timeout=5_000)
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
    probe_page.wait_for_selector(".site-probe-settings-modal", state="detached", timeout=5_000)
    # 390 拨测记录与出口配置页签页面无横滚
    for tab_name, selector in (
        ("runs", ".site-probe-runs-panel"),
        ("egress", ".site-probe-egress-panel"),
    ):
        probe_page.locator(f'[data-site-probe-tab="{tab_name}"]').click()
        probe_page.wait_for_selector(selector, timeout=10_000)
        overflow = probe_page.evaluate(
            "document.documentElement.scrollWidth - window.innerWidth"
        )
        if overflow > 1:
            raise AssertionError(f"390 {tab_name} 页签页面横滚 {overflow}px")
        if tab_name == "runs":
            probe_page.locator(".site-probe-runs-panel [data-run-row]").first.wait_for(
                timeout=5_000
            )
            for runs_width in (390, 320):
                probe_page.set_viewport_size({"width": runs_width, "height": 900})
                wait_for_layout(probe_page)
                runs_page_overflow = probe_page.evaluate(
                    "document.documentElement.scrollWidth - window.innerWidth"
                )
                if runs_page_overflow > 1:
                    raise AssertionError(
                        f"{runs_width} 拨测记录页签页面横滚 {runs_page_overflow}px"
                    )
                runs_scroll_before = probe_page.evaluate(
                    """() => {
                      const wrap = document.querySelector('.site-probe-runs-panel .table-wrap');
                      const table = wrap?.querySelector('table.site-probe-runs-table');
                      const cell = table?.querySelector('tbody td.sticky-action');
                      if (!wrap || !table || !cell) return { error: 'missing' };
                      const wrapBox = wrap.getBoundingClientRect();
                      const cellBox = cell.getBoundingClientRect();
                      return {
                        wrapLeft: wrapBox.left,
                        wrapRight: wrapBox.right,
                        scrollRange: wrap.scrollWidth - wrap.clientWidth,
                        cellLeft: cellBox.left,
                        cellRight: cellBox.right,
                      };
                    }"""
                )
                if (
                    runs_scroll_before.get("error")
                    or runs_scroll_before["scrollRange"] <= 0
                    or runs_scroll_before["cellLeft"] < runs_scroll_before["wrapLeft"] - 1
                    or runs_scroll_before["cellRight"] > runs_scroll_before["wrapRight"] + 1
                ):
                    raise AssertionError(
                        f"{runs_width} 拨测记录粘性操作列初始位置异常: {runs_scroll_before}"
                    )
                probe_page.evaluate(
                    """() => {
                      const wrap = document.querySelector('.site-probe-runs-panel .table-wrap');
                      if (wrap) wrap.scrollLeft = Math.min(360, Math.max(0, wrap.scrollWidth - wrap.clientWidth));
                    }"""
                )
                wait_for_layout(probe_page)
                runs_scroll_after = probe_page.evaluate(
                    """() => {
                      const wrap = document.querySelector('.site-probe-runs-panel .table-wrap');
                      const table = wrap?.querySelector('table.site-probe-runs-table');
                      const cell = table?.querySelector('tbody td.sticky-action');
                      if (!wrap || !table || !cell) return { error: 'missing' };
                      const wrapBox = wrap.getBoundingClientRect();
                      const cellBox = cell.getBoundingClientRect();
                      return {
                        wrapLeft: wrapBox.left,
                        wrapRight: wrapBox.right,
                        scrollLeft: wrap.scrollLeft,
                        cellLeft: cellBox.left,
                        cellRight: cellBox.right,
                      };
                    }"""
                )
                if (
                    runs_scroll_after.get("error")
                    or runs_scroll_after["scrollLeft"] <= 0
                    or runs_scroll_after["cellLeft"] < runs_scroll_after["wrapLeft"] - 1
                    or runs_scroll_after["cellRight"] > runs_scroll_after["wrapRight"] + 1
                    or abs(runs_scroll_after["cellLeft"] - runs_scroll_before["cellLeft"]) > 2
                ):
                    raise AssertionError(
                        f"{runs_width} 横向滚动后粘性操作列异常: before={runs_scroll_before} after={runs_scroll_after}"
                    )
            probe_page.set_viewport_size({"width": 390, "height": 900})
            wait_for_layout(probe_page)
        if tab_name == "egress":
            collapsed_390 = probe_page.locator(
                "[data-site-probe-proxy-collapsed]"
            )
            if not collapsed_390.is_visible():
                raise AssertionError("390 直连时出口配置未折叠代理池")
            probe_page.locator("[data-site-probe-proxy-expand]").click()
            probe_page.wait_for_selector(
                "[data-site-probe-proxy-section]", timeout=5_000
            )
            probe_page.locator("[data-site-probe-proxy-discover]").click()
            probe_page.wait_for_selector(
                "[data-site-probe-discovered-group]", timeout=5_000
            )
            discover_overflow = probe_page.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            if discover_overflow > 1:
                raise AssertionError(
                    f"390 发现本机代理两级下拉页面横滚 {discover_overflow}px"
                )
            panel_overflow = probe_page.evaluate(
                """() => {
                  const panel = document.querySelector('.site-probe-egress-panel');
                  return panel ? panel.scrollWidth - panel.clientWidth : 0;
                }"""
            )
            if panel_overflow > 1:
                raise AssertionError(
                    f"390 发现本机代理面板内横滚 {panel_overflow}px"
                )
    probe_page.set_viewport_size({"width": 1440, "height": 1000})
    probe_page.close()
    if probe_errors:
        errors.extend(probe_errors[:3])
