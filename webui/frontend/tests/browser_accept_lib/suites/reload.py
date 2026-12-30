# -*- coding: utf-8 -*-
"""旧构建懒加载 chunk 失败恢复：自动刷新一次、冷却期兜底与手动重载。"""

from __future__ import annotations


def run(ctx) -> None:
    api = ctx.api
    base = ctx.base
    browser = ctx.browser
    timer = ctx.timer

    timer.mark("旧标签页懒加载 chunk 失败：自动刷新一次恢复；持续失败冷却兜底与手动重载。")

    def new_page():
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.route("**/api/v1/**", api)
        return page

    html_fallback = (
        '<!doctype html><html><body><div id="root"></div></body></html>'
    )

    # 1) 首次请求返回 HTML（模拟旧构建资源已下线、SPA 回退 index.html），
    #    自动刷新后的第二次请求放行真实构建资源。
    auto_page = new_page()
    auto_requests: list[str] = []

    def auto_chunk(route) -> None:
        auto_requests.append(route.request.url)
        if len(auto_requests) == 1:
            route.fulfill(status=200, content_type="text/html", body=html_fallback)
        else:
            route.continue_()

    auto_page.route("**/assets/Advanced-*.js", auto_chunk)
    try:
        auto_page.goto(
            base + "/advanced/provision", wait_until="commit", timeout=10_000
        )
        auto_page.wait_for_selector(".advanced-page", timeout=10_000)
        if len(auto_requests) != 2:
            raise AssertionError(
                f"chunk 失败自动刷新请求次数异常：{len(auto_requests)}"
            )
        guard = auto_page.evaluate(
            "window.sessionStorage.getItem('cf-webui-chunk-reload-at')"
        )
        if not guard:
            raise AssertionError("自动刷新后未记录冷却时间戳")
    finally:
        auto_page.close()

    # 2) 持续失败：自动刷新一次后不循环，展示既有失败页并保留手动重载按钮；
    #    修复资源后点击手动重载可以恢复。
    fail_page = new_page()
    fail_requests: list[str] = []
    allow_chunk = {"value": False}

    def fail_chunk(route) -> None:
        fail_requests.append(route.request.url)
        if allow_chunk["value"]:
            route.continue_()
        else:
            route.fulfill(status=200, content_type="text/html", body=html_fallback)

    fail_page.route("**/assets/Advanced-*.js", fail_chunk)
    try:
        fail_page.goto(
            base + "/advanced/provision", wait_until="commit", timeout=10_000
        )
        fail_page.wait_for_selector(".fatal-screen", timeout=10_000)
        if len(fail_requests) != 2:
            raise AssertionError(
                f"冷却期未阻止重复自动刷新：{len(fail_requests)}"
            )
        fail_page.wait_for_timeout(400)
        if len(fail_requests) != 2:
            raise AssertionError(
                f"冷却期后仍自动循环刷新：{len(fail_requests)}"
            )
        if "页面渲染失败" not in fail_page.inner_text(".fatal-screen"):
            raise AssertionError("持续失败未展示既有渲染失败页")
        allow_chunk["value"] = True
        fail_page.get_by_role("button", name="重新加载").click()
        fail_page.wait_for_selector(".advanced-page", timeout=10_000)
        if len(fail_requests) != 3:
            raise AssertionError(
                f"手动重新加载请求次数异常：{len(fail_requests)}"
            )
    finally:
        fail_page.close()
