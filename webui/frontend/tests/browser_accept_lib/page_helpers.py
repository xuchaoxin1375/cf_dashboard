# -*- coding: utf-8 -*-
"""浏览器验收共享页面操作辅助。"""

from __future__ import annotations


def pick_account(target, account_name: str = "t1") -> None:
    """打开账号选择器并显式选中账号。"""
    target.locator("[data-account-picker]").click()
    target.wait_for_selector("[data-account-menu]", timeout=10_000)
    option = target.locator(
        '[data-resource-kind="account"]', has_text=account_name
    ).first
    option.wait_for(timeout=10_000)
    option.click()
    target.wait_for_selector(
        "[data-account-menu]", state="detached", timeout=5_000
    )

def pick_zone(
    target,
    zone_name: str = "example.com",
    selector: str | None = None,
) -> None:
    """打开域名选择器并按需读取域名列表，选中指定域名。"""
    target.locator("[data-zone-picker]").click()
    target.wait_for_selector("[data-zone-menu]", timeout=10_000)
    option = target.locator(
        '[data-resource-kind="zone"]', has_text=zone_name
    ).first
    option.wait_for(timeout=10_000)
    option.click()
    if selector:
        target.wait_for_selector(selector, timeout=10_000)
    target.wait_for_selector(
        "[data-zone-menu]", state="detached", timeout=5_000
    )

ACCOUNT_SCOPE_MENU_SELECTOR = '[role="listbox"][aria-label="账号范围"]'


def open_zones_tool(target, item_selector: str) -> None:
    """打开域名管理页页头“工具”菜单并点击指定工具项。"""
    trigger = target.locator("[data-zones-tools-trigger]")
    trigger.wait_for(state="visible", timeout=10_000)
    if trigger.get_attribute("aria-expanded") != "true":
        trigger.click()
    item = target.locator(item_selector)
    item.wait_for(state="visible", timeout=5_000)
    item.click()


def account_scope_options(target) -> list[dict]:
    """读取域名管理页账号范围下拉的选项（自动打开并在读取后收起菜单）。"""
    trigger = target.locator("[data-account-scope-trigger]")
    trigger.wait_for(state="visible", timeout=10_000)
    already_open = trigger.get_attribute("aria-expanded") == "true"
    if not already_open:
        trigger.click()
    menu = target.locator(ACCOUNT_SCOPE_MENU_SELECTOR)
    menu.wait_for(state="visible", timeout=5_000)
    options = menu.locator("[data-account-scope-option]").evaluate_all(
        """(els) => els.map((el) => ({
          value: el.getAttribute('data-account-scope-option') || '',
          label: (el.querySelector('.zones-account-option-label')?.textContent || '').trim(),
          count: (el.querySelector('.zones-account-option-count')?.textContent || '').trim(),
        }))"""
    )
    if not already_open:
        target.keyboard.press("Escape")
        menu.wait_for(state="detached", timeout=5_000)
    return options


def account_scope_display(target) -> dict:
    """读取域名管理页账号范围触发按钮上显示的标签、计数与标题。"""
    root = target.locator("[data-account-scope]")
    root.wait_for(state="visible", timeout=10_000)
    return root.locator("[data-account-scope-trigger]").evaluate(
        """(el) => ({
          value: el.closest('[data-account-scope]')?.getAttribute('data-account-scope-value') || '',
          label: (el.querySelector('.zones-account-trigger-label')?.textContent || '').trim(),
          count: (el.querySelector('.zones-account-trigger-count')?.textContent || '').trim(),
          title: el.getAttribute('title') || '',
          ariaLabel: el.getAttribute('aria-label') || '',
        })"""
    )


def select_account_scope(target, value: str = "__all__") -> None:
    """通过域名管理页账号范围下拉选择全部账号或指定账号。"""
    root = target.locator("[data-account-scope]")
    root.wait_for(state="visible", timeout=10_000)
    if root.get_attribute("data-account-scope-value") == value:
        return
    trigger = target.locator("[data-account-scope-trigger]")
    trigger.wait_for(state="visible", timeout=10_000)
    trigger.click()
    menu = target.locator(ACCOUNT_SCOPE_MENU_SELECTOR)
    menu.wait_for(state="visible", timeout=5_000)
    option = menu.locator(f'[data-account-scope-option="{value}"]')
    option.wait_for(state="visible", timeout=5_000)
    option.click()
    menu.wait_for(state="detached", timeout=5_000)


def zone_item_locator(target, zone_name: str, account: str | None = None):
    """定位域名表格行或卡片（优先匹配指定账号范围）。"""
    selectors = [
        f'[data-zone-row="{zone_name}"]',
        f'[data-zone-card="{zone_name}"]',
    ]
    if account:
        selectors = [
            f'{selector}[data-zone-account="{account}"]' for selector in selectors
        ]
    return target.locator(", ".join(selectors)).first


def open_zone_row_actions(
    target,
    zone_name: str,
    account: str | None = None,
    via: str = "button",
):
    """打开域名行/卡片的快捷操作气泡并返回菜单 locator。"""
    item = zone_item_locator(target, zone_name, account)
    item.wait_for(state="visible", timeout=5_000)
    if via == "name":
        item.locator(".zone-name-button").first.hover()
    else:
        item.locator(".row-quick-trigger").first.click()
    menu = target.locator("[data-row-action-menu]").first
    menu.wait_for(state="visible", timeout=5_000)
    return menu


def click_zone_row_action(
    target,
    zone_name: str,
    action_key: str,
    account: str | None = None,
    via: str = "button",
) -> None:
    """打开域名行/卡片快捷操作菜单并点击指定动作。"""
    menu = open_zone_row_actions(target, zone_name, account=account, via=via)
    action = menu.locator(f'[data-row-action="{action_key}"]').first
    action.wait_for(state="visible", timeout=5_000)
    action.click()


def site_item_locator(target, host: str):
    """定位站点表格行或卡片。"""
    return target.locator(
        f'[data-site-row="{host}"], [data-site-card="{host}"]'
    ).first


def open_site_row_actions(
    target,
    host: str,
    via: str = "button",
):
    """打开站点行/卡片的快捷操作气泡并返回菜单 locator。"""
    item = site_item_locator(target, host)
    item.wait_for(state="visible", timeout=5_000)
    if via == "host":
        item.locator(".site-probe-host-button").first.hover()
    else:
        item.locator(".row-quick-trigger").first.click()
    menu = target.locator("[data-row-action-menu]").first
    menu.wait_for(state="visible", timeout=5_000)
    return menu


def click_site_row_action(
    target,
    host: str,
    action_key: str,
    via: str = "button",
) -> None:
    """打开站点行/卡片快捷操作菜单并点击指定动作。"""
    menu = open_site_row_actions(target, host, via=via)
    action = menu.locator(f'[data-row-action="{action_key}"]').first
    action.wait_for(state="visible", timeout=5_000)
    action.click()


def wait_for_layout(target) -> None:
    """等待两帧渲染，替代固定 sleep 等待视口/布局变化。"""
    target.evaluate(
        "() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
    )


def wait_for_shot(ctx, target, ms: int) -> None:
    """截图前等待过渡稳定；--no-shots 时跳过。"""
    if ctx.shots_enabled:
        target.wait_for_timeout(ms)


def wait_for_animations(target, selector: str) -> None:
    """等待目标元素上的 CSS 动画/过渡结束，替代固定 sleep。"""
    target.wait_for_function(
        "(selector) => {"
        " const el = document.querySelector(selector);"
        " return !el || el.getAnimations().every((a) => a.playState === 'finished');"
        " }",
        arg=selector,
        timeout=5_000,
    )


def wait_for_theme(target, theme: str) -> None:
    target.wait_for_function(
        "(theme) => document.documentElement.getAttribute('data-theme') === theme",
        arg=theme,
        timeout=5_000,
    )


def wait_for_attr(target, selector: str, attr: str, value: str) -> None:
    target.wait_for_function(
        "([selector, attr, value]) => "
        "document.querySelector(selector)?.getAttribute(attr) === value",
        arg=[selector, attr, value],
        timeout=5_000,
    )


def assert_table_baseline(target, table_selector: str) -> None:
    """量测 40/44/14px 表头与行基线、10px 把手热区与 2×20px 短分隔线。"""
    info = target.evaluate(
        """(selector) => {
          const table = document.querySelector(selector);
          if (!table) return { error: 'missing-table' };
          const thead = table.querySelector('thead');
          const dataTh = [...(thead?.querySelectorAll('th') || [])].find(
            (th) => Boolean(th.querySelector('.col-resizer')),
          );
          const row = table.querySelector('tbody tr:not(.skeleton-row)');
          const dataTd = row
            ? [...row.querySelectorAll('td')].find(
                (td) =>
                  !td.classList.contains('check-cell') &&
                  !td.classList.contains('filler-cell') &&
                  !td.classList.contains('sticky-action'),
              )
            : null;
          const resizer = dataTh?.querySelector('.col-resizer');
          const before = resizer
            ? getComputedStyle(resizer, '::before')
            : null;
          return {
            tableFont: getComputedStyle(table).fontSize,
            headerHeight: dataTh ? dataTh.getBoundingClientRect().height : null,
            headerFont: dataTh ? getComputedStyle(dataTh).fontSize : null,
            headerWeight: dataTh ? getComputedStyle(dataTh).fontWeight : null,
            rowHeight: dataTd ? dataTd.getBoundingClientRect().height : null,
            resizerWidth: resizer ? resizer.getBoundingClientRect().width : null,
            handleWidth: before ? before.width : null,
            handleHeight: before ? before.height : null,
          };
        }""",
        table_selector,
    )
    if info.get("error"):
        raise AssertionError(f"表头基线检查失败: {table_selector} {info}")
    if info.get("tableFont") != "14px":
        raise AssertionError(f"{table_selector} 表格正文字号应为 14px: {info}")
    if abs((info.get("headerHeight") or 0) - 40) > 1.5:
        raise AssertionError(f"{table_selector} 表头高度应为 40px: {info}")
    if info.get("headerFont") != "14px" or info.get("headerWeight") != "500":
        raise AssertionError(f"{table_selector} 表头字号/字重异常: {info}")
    if abs((info.get("rowHeight") or 0) - 44) > 1.5:
        raise AssertionError(f"{table_selector} 行高应为 44px: {info}")
    if abs((info.get("resizerWidth") or 0) - 10) > 0.5:
        raise AssertionError(f"{table_selector} 列宽把手热区应为 10px: {info}")
    if info.get("handleWidth") != "2px" or info.get("handleHeight") != "20px":
        raise AssertionError(
            f"{table_selector} 列宽短分隔线应为 2×20px: {info}"
        )
