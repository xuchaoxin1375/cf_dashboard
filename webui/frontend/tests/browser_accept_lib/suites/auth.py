# -*- coding: utf-8 -*-
"""局域网口令模式：401、口令页、修改口令与刷新免输。"""

from __future__ import annotations

import json
import os

from urllib.parse import urlparse


def run(ctx) -> None:
    api = ctx.api
    base = ctx.base
    browser = ctx.browser
    errors = ctx.errors
    meta_state = ctx.meta_state
    shots = ctx.shots
    timer = ctx.timer
    wait_for_layout = ctx.wait_for_layout

    timer.mark('局域网口令：401 -> 口令页；错误口令提示；正确口令进入；刷新免输；页面修改口令。')
    # 局域网口令：401 -> 口令页；错误口令提示；正确口令进入；刷新免输；页面修改口令。
    auth_password = "lan-test-pass"
    meta_state["requires_auth"] = True

    def api_auth(route) -> None:
        nonlocal auth_password
        request = route.request
        parsed = urlparse(request.url)
        if (
            parsed.path.startswith("/api/v1/")
            and request.headers.get("x-auth-token") != auth_password
        ):
            route.fulfill(
                status=401,
                content_type="application/json",
                body=json.dumps({"detail": "未授权"}),
            )
            return
        if parsed.path.endswith("/api/v1/auth/password"):
            payload = request.post_data_json or {}
            if payload.get("current_password") != auth_password:
                route.fulfill(
                    status=400,
                    content_type="application/json",
                    body=json.dumps({"detail": "当前口令不正确"}),
                )
                return
            new_password = str(payload.get("new_password") or "").strip()
            if len(new_password) < 8:
                route.fulfill(
                    status=400,
                    content_type="application/json",
                    body=json.dumps({"detail": "口令至少 8 个字符"}),
                )
                return
            auth_password = new_password
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"ok": True, "requires_auth": True}),
            )
            return
        api(route)

    auth_errors: list[str] = []
    auth_page = browser.new_page(viewport={"width": 1440, "height": 900})
    auth_page.on(
        "pageerror", lambda exc: auth_errors.append(f"auth pageerror: {exc}")
    )

    def auth_console(msg) -> None:
        if msg.type == "error" and "Failed to load resource" not in msg.text:
            auth_errors.append(f"auth console-{msg.type}: {msg.text}")

    auth_page.on("console", auth_console)
    auth_page.route("**/api/v1/**", api_auth)
    auth_page.goto(base, wait_until="domcontentloaded")
    auth_page.wait_for_selector('input[type="password"]', timeout=10_000)
    if auth_page.locator(".app").count() != 0:
        raise AssertionError("口令页不应同时渲染主界面")
    auth_page.locator('input[type="password"]').fill("wrong-pass")
    auth_page.get_by_role("button", name="进入控制台", exact=True).click()
    auth_page.wait_for_selector("text=口令不正确，请重试", timeout=10_000)
    if auth_page.evaluate("localStorage.getItem('cf_token')") is not None:
        raise AssertionError("错误口令不应写入 localStorage")
    auth_page.screenshot(path=os.path.join(shots, "auth_gate_1440.png"))
    auth_page.locator('input[type="password"]').fill(auth_password)
    auth_page.get_by_role("button", name="进入控制台", exact=True).click()
    auth_page.wait_for_selector(".resource-pickers", timeout=10_000)
    if (
        auth_page.evaluate("localStorage.getItem('cf_token')")
        != auth_password
    ):
        raise AssertionError("正确口令未写入 localStorage")

    timer.mark('页面修改口令：本地确认、服务端校验当前口令、成功后写入新令牌。')
    # 页面修改口令：本地确认、服务端校验当前口令、成功后写入新令牌。
    auth_page.get_by_role(
        "button", name="修改访问口令", exact=True
    ).click()
    auth_page.wait_for_selector(".password-modal", timeout=10_000)
    auth_page.screenshot(
        path=os.path.join(shots, "password_dialog_1440.png")
    )
    auth_page.get_by_role("button", name="显示", exact=True).click()
    if auth_page.locator("#password-current").get_attribute("type") != "text":
        raise AssertionError("显示口令未切换输入类型")
    auth_page.get_by_role("button", name="隐藏", exact=True).click()
    if (
        auth_page.locator("#password-current").get_attribute("type")
        != "password"
    ):
        raise AssertionError("隐藏口令未恢复输入类型")
    auth_page.locator("#password-current").fill("wrong-pass")
    auth_page.locator("#password-new").fill("lan-new-pass")
    auth_page.locator("#password-confirm").fill("lan-new-pass")
    auth_page.get_by_role(
        "button", name="保存新口令", exact=True
    ).click()
    auth_page.wait_for_selector("text=当前口令不正确", timeout=10_000)
    auth_page.locator("#password-current").fill(auth_password)
    auth_page.locator("#password-confirm").fill("mismatch-pass")
    auth_page.get_by_role(
        "button", name="保存新口令", exact=True
    ).click()
    auth_page.wait_for_selector(
        "text=两次输入的新口令不一致", timeout=10_000
    )
    auth_page.locator("#password-confirm").fill("lan-new-pass")
    auth_page.get_by_role(
        "button", name="保存新口令", exact=True
    ).click()
    auth_page.wait_for_selector(
        ".password-modal", state="detached", timeout=10_000
    )
    if (
        auth_page.evaluate("localStorage.getItem('cf_token')")
        != "lan-new-pass"
    ):
        raise AssertionError("修改口令后未写入新令牌")
    old_status = auth_page.evaluate(
        """async () => {
          const response = await fetch('/api/v1/meta', {
            headers: { 'X-Auth-Token': 'lan-test-pass' },
          });
          return response.status;
        }"""
    )
    if old_status != 401:
        raise AssertionError("旧口令修改后仍可用")
    auth_page.reload(wait_until="domcontentloaded")
    auth_page.wait_for_selector(".resource-pickers", timeout=10_000)
    if auth_page.locator('input[type="password"]').count() != 0:
        raise AssertionError("刷新后不应再次要求口令")
    if auth_page.evaluate("localStorage.getItem('cf_token')") != "lan-new-pass":
        raise AssertionError("刷新后新令牌丢失")
    auth_page.screenshot(path=os.path.join(shots, "auth_after_1440.png"))
    auth_page.set_viewport_size({"width": 390, "height": 844})
    wait_for_layout(auth_page)
    if auth_page.evaluate(
        "document.documentElement.scrollWidth > window.innerWidth + 1"
    ):
        raise AssertionError("口令模式 390 出现页面横滚")
    if auth_page.get_by_role(
        "button", name="修改访问口令", exact=True
    ).count() != 1:
        raise AssertionError("口令模式 390 缺少修改口令入口")
    auth_page.screenshot(path=os.path.join(shots, "auth_390.png"))
    auth_page.close()
    if auth_errors:
        errors.extend(auth_errors[:3])
