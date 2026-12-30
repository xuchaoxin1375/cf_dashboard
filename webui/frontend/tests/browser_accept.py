# -*- coding: utf-8 -*-
"""WebUI 浏览器验收：真实 FastAPI 静态托管 + Playwright 拦截 API 契约。

不访问 Cloudflare：所有 /api/v1 请求由 Playwright 用固定 JSON 响应。
覆盖：默认不选账号/不读取域名、顶栏账号与域名选择器分离并按需读取、加载态（域名选择器/管理页骨架、刷新保留旧数据、批量建域/设代理/预览执行忙态）、侧栏域名顶层入口直达域名管理页且无二级菜单/独立添加入口、从域名管理页页头添加入口建 zone 不加载已有域名、
域名详情弹窗（`/` 重定向 `/zones`、行“详情”/跨账号命中/高级页入口、展开/还原与 1180 断点、记录表分档/排序/列宽/显示选项与气泡层级、复选框批量模式、快捷条设为已代理 TTL 自动与仅 TXT 禁用/混合跳过、4 类动作抽屉表单校验/预览/草稿/已选保留/Esc、执行后清空与 Toast、加载/失败重试）、旧构建懒加载 chunk 失败自动刷新一次与冷却期兜底（持续失败保留“页面渲染失败”与手动“重新加载”，修复后可手动恢复）、全局任务抽屉与详情互斥、任务详情/日志/批量内容/删除、单条编辑、侧栏高级工具分区与查找/历史/上传、查找命中打开统一详情弹窗与标识清理、
邮箱转发目标验证/完成 catch-all、Provision 与记录级动作表单仅选已验证目标、域名管理批量建 zone 与 NS 结果、域名表排序/列宽与粘性列/布局量测、域名列表勾选与批量复制 NS/导出所选/批量催激活/移除域名（刷新后恢复勾选、二次确认、多域名弹窗列表滚动、并发移除请求与并发槽位/状态展示、进度动画、部分失败重试与行淡出）、跨账号域名目录与同步（缓存行先展示、stale_only 自动同步、并发槽位与账号明细、部分失败重试只提交失败账号、取消与重新同步、终态自动收起、账号列与本地分页、跨页选择、全部/所选 CSV、顶栏“当前账号/全部账号”跨账号选择、跨账号批量催激活与移除并发槽位/部分失败重试/`zone_id` 冲突提示、390 容器横滚与减少动效）、跨账号待迁移域名移除（范围选择当前账号/全部账号、最多 4 个账号并行扫描与并发槽位、账号扫描明细表与待迁移数量、扫描中实时发现表格与序号、扫描/删除进度日志、账号勾选与失败账号提示、勾选/全选、更换范围、390 预览、删除进行中并发槽位与紧凑明细表、状态变化跳过与部分失败重试、取消、刷新恢复与服务重启失效提示）、侧栏默认展开/页脚收起/Rail 悬停与键盘临时展开/Esc/快捷键、
390 窄屏无横滚与零 pageerror。"""

from __future__ import annotations

import concurrent.futures
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

from browser_accept_lib.cli import (
    SUITES,
    SUITE_COST_ORDER,
    SectionTimer,
    free_port,
    parse_args,
    resolve_jobs,
    resolve_suites,
    wait_ready,
)
from browser_accept_lib.fixtures import build_fixtures
from browser_accept_lib.page_helpers import (
    account_scope_display,
    account_scope_options,
    assert_table_baseline,
    click_zone_row_action,
    open_zone_row_actions,
    open_zones_tool,
    pick_account,
    pick_zone,
    select_account_scope,
    wait_for_animations,
    wait_for_attr,
    wait_for_layout,
    wait_for_shot,
    wait_for_theme,
)
from browser_accept_lib.suites import SUITE_RUNNERS

ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)
DIST = os.path.join(ROOT, "webui", "frontend", "dist", "index.html")
WORKER_ENV = "CF_ACCEPT_WORKER"
SHOTS_ENV = "CF_ACCEPT_SHOTS_DIR"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_parallel(args, selected: set[str], jobs: int) -> None:
    """每个 suite 独立进程运行（独立服务、浏览器与夹具），按耗时从长到短调度。"""
    ordered = [name for name in SUITE_COST_ORDER if name in selected]
    ordered += [name for name in SUITES if name in selected and name not in ordered]
    print_lock = threading.Lock()

    def emit(message: str) -> None:
        with print_lock:
            print(message, flush=True)

    emit("[suite] " + ",".join(name for name in SUITES if name in selected))
    shots_root = None if args.no_shots else tempfile.mkdtemp(prefix="cf_ui_accept_")
    started = time.perf_counter()
    results: list[tuple[str, int, float]] = []

    def run_one(suite: str) -> tuple[str, int, float]:
        suite_started = time.perf_counter()
        emit(f"[start] suite {suite}")
        env = os.environ.copy()
        env[WORKER_ENV] = "1"
        if shots_root:
            env[SHOTS_ENV] = os.path.join(shots_root, suite)
        cmd = [
            sys.executable,
            "-X",
            "utf8",
            os.path.abspath(__file__),
            "--only",
            suite,
            "--jobs",
            "1",
        ]
        if args.no_shots:
            cmd.append("--no-shots")
        if args.timing:
            cmd.append("--timing")
        proc = subprocess.Popen(
            cmd,
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
            creationflags=NO_WINDOW,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            text = line.rstrip("\r\n")
            if text:
                emit(f"[{suite}] {text}")
        code = proc.wait()
        return suite, code, time.perf_counter() - suite_started

    success = False
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = [pool.submit(run_one, suite) for suite in ordered]
            for future in concurrent.futures.as_completed(futures):
                suite, code, elapsed = future.result()
                results.append((suite, code, elapsed))
                emit(f"[timing] suite {suite}: {elapsed:.2f}s exit={code}")
        failed = [item for item in results if item[1] != 0]
        success = not failed
        total = time.perf_counter() - started
        slowest = sorted(results, key=lambda item: item[2], reverse=True)
        summary = ", ".join(
            f"{name}={elapsed:.2f}s" for name, _code, elapsed in slowest
        )
        emit(f"[timing] total={total:.2f}s slowest: {summary}")
        if failed:
            names = ", ".join(name for name, _code, _elapsed in failed)
            print(f"BROWSER FAIL suites={names}", file=sys.stderr, flush=True)
            raise SystemExit(1)
        if args.no_shots:
            emit("BROWSER PASS shots=disabled")
        elif args.cleanup_shots:
            emit("BROWSER PASS shots=cleaned")
        else:
            emit(f"BROWSER PASS shots={shots_root}")
    finally:
        if shots_root:
            if args.no_shots or (success and args.cleanup_shots):
                shutil.rmtree(shots_root, ignore_errors=True)
            elif not success:
                print(f"BROWSER FAIL shots={shots_root}", file=sys.stderr, flush=True)


def run_serial(
    args, selected: set[str], timer: SectionTimer, worker: bool
) -> None:
    from playwright.sync_api import Locator, Page, sync_playwright

    if args.no_shots:

        def _skip_screenshot(*_args: object, **_kwargs: object) -> None:
            return None

        setattr(Page, "screenshot", _skip_screenshot)
        setattr(Locator, "screenshot", _skip_screenshot)

    shots_env = os.environ.get(SHOTS_ENV)
    owns_shots = not shots_env
    shots = shots_env or tempfile.mkdtemp(prefix="cf_ui_accept_")
    if shots_env:
        os.makedirs(shots, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="cf_ui_cfg_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as handle:
        handle.write('{"accounts":{"smoke":{"cf_api_token":"dummy"}}}')
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [
            sys.executable,
            "start_web_ui.py",
            "--port",
            str(port),
            "--config",
            cfg,
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=NO_WINDOW,
    )
    fixtures = build_fixtures()
    errors = fixtures.errors
    expected_resource_errors = fixtures.expected_resource_errors
    api = fixtures.api
    success = False
    try:
        wait_ready(base)
        timer.mark("server-ready")
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            timer.mark("browser-launch")
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))

            def on_console(msg) -> None:
                if msg.type != "error":
                    return
                if (
                    expected_resource_errors["remaining"] > 0
                    and "Failed to load resource" in msg.text
                ):
                    expected_resource_errors["remaining"] -= 1
                    return
                errors.append(f"console-{msg.type}: {msg.text}")

            page.on("console", on_console)
            page.route("**/api/v1/**", api)
            ctx = SimpleNamespace(
                **vars(fixtures),
                browser=browser,
                page=page,
                base=base,
                selected=selected,
                shots=shots,
                shots_enabled=not args.no_shots,
                timer=timer,
                on_console=on_console,
                open_zones_tool=open_zones_tool,
                open_zone_row_actions=open_zone_row_actions,
                click_zone_row_action=click_zone_row_action,
                pick_account=pick_account,
                pick_zone=pick_zone,
                account_scope_display=account_scope_display,
                account_scope_options=account_scope_options,
                select_account_scope=select_account_scope,
                assert_table_baseline=assert_table_baseline,
                wait_for_animations=wait_for_animations,
                wait_for_attr=wait_for_attr,
                wait_for_layout=wait_for_layout,
                wait_for_shot=wait_for_shot,
                wait_for_theme=wait_for_theme,
            )
            for suite_name in SUITES:
                if suite_name in selected:
                    if not worker:
                        print(f"[start] suite {suite_name}", flush=True)
                    SUITE_RUNNERS[suite_name](ctx)
            browser.close()
        if errors:
            raise AssertionError("; ".join(errors[:6]))
        if ("core" in selected or "smoke" in selected) and not any(
            path.endswith("/api/v1/records") for _m, path in fixtures.data_requests
        ):
            raise AssertionError("没有请求记录接口")
        success = True
        timer.finish()
        if not worker:
            if args.no_shots:
                print("BROWSER PASS shots=disabled")
            elif args.cleanup_shots:
                print("BROWSER PASS shots=cleaned")
            else:
                print(f"BROWSER PASS shots={shots}")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        shutil.rmtree(tmp, ignore_errors=True)
        if owns_shots:
            if args.no_shots or (success and args.cleanup_shots):
                shutil.rmtree(shots, ignore_errors=True)
            elif not success and not worker:
                print(f"BROWSER FAIL shots={shots}", file=sys.stderr)
        timer.finish()


def main() -> None:
    args = parse_args()
    selected = resolve_suites(args)
    if not os.path.exists(DIST):
        raise SystemExit(
            "缺少 dist/index.html：先执行 npm ci --prefix webui/frontend 与 "
            "npm --prefix webui/frontend run build"
        )
    worker = os.environ.get(WORKER_ENV) == "1"
    jobs = resolve_jobs(args, len(selected))
    if not worker and jobs > 1 and len(selected) > 1:
        run_parallel(args, selected, jobs)
        return
    timer = SectionTimer(verbose=args.timing)
    if not worker:
        print(
            "[suite] " + ",".join(name for name in SUITES if name in selected),
            flush=True,
        )
    run_serial(args, selected, timer, worker)


if __name__ == "__main__":
    main()
