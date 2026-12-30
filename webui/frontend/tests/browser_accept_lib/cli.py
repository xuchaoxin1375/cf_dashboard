# -*- coding: utf-8 -*-
"""浏览器验收入口参数、测试组定义与启停辅助。"""

from __future__ import annotations

import argparse
import os
import socket
import threading
import time
import urllib.request


HEARTBEAT_SECONDS = 10.0
BOOTSTRAP_SECTIONS = frozenset({"startup", "server-ready", "browser-launch"})


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_ready(base: str, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base}/api/v1/meta", timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.4)
    raise RuntimeError("server not ready")


class SectionTimer:
    """记录浏览器验收各分段墙钟耗时，默认输出分段完成行与空闲心跳。"""

    def __init__(
        self,
        verbose: bool,
        heartbeat_seconds: float = HEARTBEAT_SECONDS,
    ) -> None:
        self.verbose = verbose
        self.heartbeat_seconds = max(0.0, heartbeat_seconds)
        self.started = time.perf_counter()
        self.last = self.started
        self.current = "startup"
        self.sections: list[tuple[str, float]] = []
        self._lock = threading.Lock()
        self._finished = False
        self._last_output = self.started
        self._stop_heartbeat = threading.Event()
        self._heartbeat_thread: threading.Thread | None = None
        if self.heartbeat_seconds > 0:
            self._heartbeat_thread = threading.Thread(
                target=self._heartbeat_loop,
                name="browser-accept-heartbeat",
                daemon=True,
            )
            self._heartbeat_thread.start()

    def _print_section(self, name: str, elapsed: float) -> None:
        if name in BOOTSTRAP_SECTIONS:
            if self.verbose:
                print(f"[timing] {name}: {elapsed:.2f}s", flush=True)
            return
        print(f"[section] {elapsed:.2f}s {name}", flush=True)

    def mark(self, name: str) -> None:
        now = time.perf_counter()
        with self._lock:
            elapsed = now - self.last
            section = self.current
            self.sections.append((section, elapsed))
            self._print_section(section, elapsed)
            self.current = name
            self.last = now
            self._last_output = now

    def finish(self) -> None:
        now = time.perf_counter()
        with self._lock:
            if self._finished:
                return
            self._finished = True
            elapsed = now - self.last
            section = self.current
            self.sections.append((section, elapsed))
            self._print_section(section, elapsed)
            total = now - self.started
            slowest = sorted(
                self.sections, key=lambda item: item[1], reverse=True
            )[:5]
            summary = ", ".join(
                f"{name}={value:.2f}s" for name, value in slowest
            )
            print(f"[timing] total={total:.2f}s slowest: {summary}", flush=True)
            self._last_output = now
        self._stop_heartbeat.set()
        if self._heartbeat_thread is not None:
            self._heartbeat_thread.join(timeout=1.0)

    def _heartbeat_loop(self) -> None:
        interval = self.heartbeat_seconds
        poll = max(0.1, min(1.0, interval / 4))
        while not self._stop_heartbeat.wait(poll):
            now = time.perf_counter()
            with self._lock:
                if self._finished:
                    return
                if now - self._last_output < interval:
                    continue
                elapsed = now - self.last
                print(
                    f"[heartbeat] {elapsed:.1f}s in {self.current}",
                    flush=True,
                )
                self._last_output = now


SUITES = (
    "smoke",
    "reload",
    "core",
    "email",
    "removal",
    "responsive",
    "directory",
    "settings",
    "export",
    "probe",
    "link",
    "auth",
    "zones",
)
FULL_SUITES = tuple(name for name in SUITES if name != "smoke")
MAX_AUTO_JOBS = 4
# 并行调度顺序：长 suite 先启动，缩短整体墙钟；仅影响调度，不改变覆盖集合。
SUITE_COST_ORDER = (
    "core",
    "directory",
    "email",
    "removal",
    "export",
    "responsive",
    "zones",
    "settings",
    "probe",
    "auth",
    "link",
    "smoke",
    "reload",
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="WebUI 浏览器验收：真实 FastAPI 静态托管 + Playwright 拦截 API 契约。",
        epilog=(
            "示例：\n"
            "  uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py\n"
            "  uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only export\n"
            "  uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --smoke --no-shots\n"
            "  uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --timing\n"
            "  uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --jobs 4 --no-shots\n"
            "  uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --cleanup-shots"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--no-shots",
        action="store_true",
        help="跳过所有截图采集，用于快速回归；默认采集截图。",
    )
    parser.add_argument(
        "--timing",
        action="store_true",
        help=(
            "额外输出启动、服务就绪与浏览器初始化等细粒度阶段耗时；"
            "默认已输出每个业务分段完成耗时、空闲心跳与总耗时/最慢 5 段。"
        ),
    )
    parser.add_argument(
        "--cleanup-shots",
        action="store_true",
        help="成功结束后删除截图临时目录；失败时保留截图用于诊断。",
    )
    parser.add_argument(
        "--only",
        metavar="SUITE[,SUITE...]",
        help=(
            "只运行指定测试组，逗号分隔；all 表示全部（不含 smoke）。可选："
            + ", ".join(SUITES)
        ),
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="只运行快速冒烟组（等价 --only smoke），用于核心链路改动反馈。",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=0,
        metavar="N",
        help="并行 worker 数；0=自动（按 CPU 上限 4），1=串行；默认 0。",
    )
    return parser.parse_args(argv)


def resolve_jobs(args: argparse.Namespace, suite_count: int) -> int:
    if args.jobs < 0:
        raise SystemExit("--jobs 必须 >= 0")
    if args.jobs == 0:
        jobs = min(MAX_AUTO_JOBS, max(1, (os.cpu_count() or 4) // 4))
    else:
        jobs = args.jobs
    return max(1, min(jobs, max(1, suite_count)))


def resolve_suites(args: argparse.Namespace) -> set[str]:
    if args.smoke and args.only:
        raise SystemExit("--smoke 不能与 --only 同时使用")
    if args.smoke:
        return {"smoke"}
    if args.only is None:
        return set(FULL_SUITES)
    requested = [part.strip() for part in args.only.split(",") if part.strip()]
    if not requested:
        raise SystemExit("--only 需要至少一个测试组")
    unknown = [name for name in requested if name not in SUITES and name != "all"]
    if unknown:
        raise SystemExit(
            f"未知测试组: {', '.join(unknown)}；可选: all, {', '.join(SUITES)}"
        )
    selected: set[str] = set()
    for name in requested:
        if name == "all":
            selected.update(FULL_SUITES)
        else:
            selected.add(name)
    return selected
