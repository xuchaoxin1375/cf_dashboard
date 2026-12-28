# -*- coding: utf-8 -*-
"""运行后端 unittest，实时输出逐用例耗时，并在结束时汇总最慢用例与模块。

供 tools/verify.ps1 的 backend-unittest 步骤调用；自动发现 tests/test_*.py。
默认按测试文件多进程并行（--jobs 0 自动，按 CPU 上限 4；--jobs 1 串行回退）。
输出文件启动行，单用例超过 10 秒无结果时输出心跳行。
退出码：0 全部通过；1 存在失败或错误；2 参数或目录错误。
"""

from __future__ import annotations

import argparse
import fnmatch
import importlib
import io
import multiprocessing
import os
import queue
import sys
import threading
import time
import traceback
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MAX_AUTO_JOBS = 4
HEARTBEAT_SECONDS = 10.0
DONE_SENTINEL = "__module_done__"
_WORKER_LINE_QUEUE: Any = None
_EMIT_LOCK = threading.Lock()
_LAST_EMIT_AT = time.perf_counter()


class TimedResult(unittest.TextTestResult):
    """记录每个用例耗时，并实时打印结果行。"""

    prefix = ""

    def __init__(self, stream, descriptions, verbosity):
        super().__init__(stream, descriptions, verbosity)
        self._started: dict[int, float] = {}
        self._outcomes: dict[int, str] = {}
        self.timings: list[tuple[str, float, str]] = []
        self._current_test: str | None = None
        self._current_started = 0.0
        self._seen_modules: set[str] = set()
        self._heartbeat_stop = threading.Event()
        self._heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop,
            name="backend-test-heartbeat",
            daemon=True,
        )
        self._heartbeat_thread.start()

    def startTest(self, test):
        now = time.perf_counter()
        self._started[id(test)] = now
        self._current_test = test.id()
        self._current_started = now
        if not self.prefix:
            module = test.id().rsplit(".", 2)[0]
            if module not in self._seen_modules:
                self._seen_modules.add(module)
                _emit_line(f"[file] RUN {module}")
        super().startTest(test)

    def _record(self, test, outcome):
        key = id(test)
        started = self._started.pop(key, None)
        elapsed = time.perf_counter() - started if started is not None else 0.0
        self.timings.append((test.id(), elapsed, outcome))
        _emit_line(
            f"{self.prefix}[test] {outcome:<4} {elapsed:7.2f}s {test.id()}"
        )

    def _set_outcome(self, test, outcome):
        self._outcomes[id(test)] = outcome

    def addSuccess(self, test):
        super().addSuccess(test)
        self._set_outcome(test, "ok")

    def addError(self, test, err):
        super().addError(test, err)
        if id(test) in self._started:
            self._set_outcome(test, "ERROR")
        else:
            self._record(test, "ERROR")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        if id(test) in self._started:
            self._set_outcome(test, "FAIL")
        else:
            self._record(test, "FAIL")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._set_outcome(test, "skip")

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._set_outcome(test, "xfail")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._set_outcome(test, "xpass")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            outcome = "FAIL" if issubclass(err[0], test.failureException) else "ERROR"
            self._set_outcome(test, outcome)

    def stopTest(self, test):
        outcome = self._outcomes.pop(id(test), "ok")
        self._record(test, outcome)
        self._current_test = None
        self._current_started = 0.0
        super().stopTest(test)

    def stopTestRun(self):
        self._heartbeat_stop.set()
        if self._heartbeat_thread is not None:
            self._heartbeat_thread.join(timeout=1.0)
        self._current_test = None
        super().stopTestRun()

    def _heartbeat_loop(self) -> None:
        poll = max(0.1, min(1.0, HEARTBEAT_SECONDS / 4))
        while not self._heartbeat_stop.wait(poll):
            current = self._current_test
            if current is None:
                continue
            now = time.perf_counter()
            if now - _LAST_EMIT_AT < HEARTBEAT_SECONDS:
                continue
            elapsed = now - self._current_started
            _emit_line(f"{self.prefix}[heartbeat] {elapsed:.1f}s in {current}")


def _emit_line(line: str) -> None:
    global _LAST_EMIT_AT
    line_queue = _WORKER_LINE_QUEUE
    with _EMIT_LOCK:
        _LAST_EMIT_AT = time.perf_counter()
        if line_queue is not None:
            line_queue.put(line)
        else:
            print(line, flush=True)


def _emit_done(module: str) -> None:
    line_queue = _WORKER_LINE_QUEUE
    if line_queue is not None:
        line_queue.put((DONE_SENTINEL, module))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "运行后端 unittest，实时输出文件启动行、逐用例耗时与长用例心跳，"
            "并汇总最慢用例与模块；默认按测试文件并行。"
        ),
        epilog=(
            "示例：\n"
            "  uv run --locked python -X utf8 tools/run_backend_tests.py\n"
            "  uv run --locked python -X utf8 tools/run_backend_tests.py --jobs 4\n"
            "  uv run --locked python -X utf8 tools/run_backend_tests.py --jobs 1\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--start-dir", default="tests", help="测试发现起始目录，默认 tests"
    )
    parser.add_argument(
        "--top-dir", default=".", help="测试发现顶层目录，默认仓库根目录"
    )
    parser.add_argument(
        "--pattern", default="test_*.py", help="测试文件匹配模式，默认 test_*.py"
    )
    parser.add_argument(
        "--slowest", type=int, default=10, help="汇总输出的最慢用例数量，默认 10"
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=0,
        metavar="N",
        help=("并行 worker 数；0=自动（按 CPU 上限 4），1=串行；默认 0。"),
    )
    return parser


def resolve_jobs(requested: int, file_count: int) -> int:
    if requested == 0:
        cpu = os.cpu_count() or 4
        requested = min(MAX_AUTO_JOBS, max(1, cpu // 2))
    return max(1, min(requested, max(1, file_count)))


def discover_test_files(start_dir: Path, pattern: str) -> list[Path]:
    """按 unittest 发现规则列出测试文件：起始目录直接文件 + 包内子目录。"""
    files: list[Path] = []

    def scan(directory: Path) -> None:
        try:
            entries = sorted(directory.iterdir())
        except OSError:
            return
        for entry in entries:
            if entry.is_file():
                if fnmatch.fnmatch(entry.name, pattern):
                    files.append(entry)
            elif entry.is_dir():
                if entry.name == "__pycache__" or entry.name.startswith("."):
                    continue
                if not (entry / "__init__.py").is_file():
                    continue
                scan(entry)

    scan(start_dir)
    return sorted(files, key=lambda item: str(item))


def module_name_for(path: Path, top_dir: Path) -> str:
    relative = path.resolve().relative_to(top_dir.resolve())
    return ".".join(relative.with_suffix("").parts)


def print_summary(
    timings: list[tuple[str, float, str]],
    total: float,
    slowest: int,
    files: int = 0,
    failed_files: list[str] | None = None,
) -> None:
    if slowest > 0 and timings:
        ranked_tests = sorted(timings, key=lambda item: item[1], reverse=True)
        print(f"[slowest] 最慢 {min(slowest, len(timings))} 个用例：", flush=True)
        for name, elapsed, outcome in ranked_tests[:slowest]:
            print(f"  {elapsed:7.2f}s  {outcome:<4} {name}", flush=True)
    modules: dict[str, list[float]] = {}
    for name, elapsed, _outcome in timings:
        module = name.rsplit(".", 2)[0]
        modules.setdefault(module, []).append(elapsed)
    if modules:
        ranked_modules = sorted(
            modules.items(), key=lambda item: sum(item[1]), reverse=True
        )
        print("[modules] 最慢 5 个模块：", flush=True)
        for module, values in ranked_modules[:5]:
            print(f"  {sum(values):7.2f}s  {module} ({len(values)} 个用例)", flush=True)
    counts = {"ok": 0, "FAIL": 0, "ERROR": 0, "skip": 0}
    for _name, _elapsed, outcome in timings:
        if outcome in {"ok", "xfail"}:
            counts["ok"] += 1
        elif outcome == "skip":
            counts["skip"] += 1
        elif outcome == "ERROR":
            counts["ERROR"] += 1
        else:
            counts["FAIL"] += 1
    files_part = f" files={files}" if files else ""
    failed = failed_files or []
    failed_part = f" files_failed={len(failed)}" if failed else ""
    print(
        f"[summary] total={total:.2f}s tests={len(timings)} ok={counts['ok']} "
        f"fail={counts['FAIL']} error={counts['ERROR']} skip={counts['skip']}"
        f"{files_part}{failed_part}",
        flush=True,
    )


def _init_worker(line_queue: Any, top_dir_text: str) -> None:
    global _WORKER_LINE_QUEUE
    _WORKER_LINE_QUEUE = line_queue
    if top_dir_text not in sys.path:
        sys.path.insert(0, top_dir_text)
    # 串行 discover 时前面的测试会先导入 deps；独立 worker 按依赖安全顺序
    # 预加载一次，避免直接导入 jobs 触发后端包既有的循环导入。
    try:
        importlib.import_module("webui.backend.deps")
    except ImportError:
        pass


def _run_module_task(
    module: str,
) -> tuple[str, int, float, list[tuple[str, float, str]]]:
    prefix = f"[{module.rsplit('.', 1)[-1]}] "
    started = time.perf_counter()
    timings: list[tuple[str, float, str]] = []
    code = 0
    _emit_line(f"[file] RUN {module}")
    try:
        suite = unittest.TestLoader().loadTestsFromName(module)
        stream = io.StringIO()
        resultclass = type(
            "PrefixedTimedResult", (TimedResult,), {"prefix": prefix}
        )
        runner = unittest.TextTestRunner(
            stream=stream, verbosity=0, resultclass=resultclass
        )
        result = runner.run(suite)
        code = 0 if result.wasSuccessful() else 1
        timings = list(getattr(result, "timings", []))
        # 成功时不输出每个文件重复的 Ran/OK；失败时保留完整 traceback。
        if not result.wasSuccessful():
            for line in stream.getvalue().splitlines():
                if line.strip():
                    _emit_line(f"{prefix}{line}")
    except Exception:
        code = 1
        for line in traceback.format_exc().splitlines():
            if line.strip():
                _emit_line(f"{prefix}{line}")
    finally:
        elapsed = time.perf_counter() - started
        status = "PASS" if code == 0 else "FAIL"
        _emit_line(
            f"[file] {status} {module} tests={len(timings)} {elapsed:.2f}s"
        )
        _emit_done(module)
    return module, code, elapsed, timings


def run_parallel(
    files: list[Path],
    modules: list[str],
    jobs: int,
    top_dir: Path,
    slowest: int,
) -> int:
    print(
        f"[suite] 发现 {len(files)} 个测试文件，jobs={jobs}，开始运行",
        flush=True,
    )
    started = time.perf_counter()
    ctx = multiprocessing.get_context("spawn")
    line_queue = ctx.Queue()
    done_modules: set[str] = set()

    def drain() -> None:
        while True:
            try:
                item = line_queue.get_nowait()
            except queue.Empty:
                return
            if (
                isinstance(item, tuple)
                and len(item) == 2
                and item[0] == DONE_SENTINEL
            ):
                done_modules.add(str(item[1]))
            else:
                print(str(item), flush=True)

    timings: list[tuple[str, float, str]] = []
    failed_files: list[str] = []
    pool = ctx.Pool(
        processes=jobs,
        initializer=_init_worker,
        initargs=(line_queue, str(top_dir)),
    )
    pool_closed = False
    try:
        async_results = [
            (module, pool.apply_async(_run_module_task, (module,)))
            for module in modules
        ]
        all_ready_at: float | None = None
        while len(done_modules) < len(modules):
            drain()
            if len(done_modules) >= len(modules):
                break
            if all(result.ready() for _module, result in async_results):
                drain()
                if len(done_modules) >= len(modules):
                    break
                if all_ready_at is None:
                    all_ready_at = time.monotonic()
                elif time.monotonic() - all_ready_at > 1.0:
                    break
            time.sleep(0.05)
        drain()
        pool.close()
        pool.join()
        pool_closed = True
        drain()
        for module, result in async_results:
            try:
                mod, code, _elapsed, file_timings = result.get()
            except Exception as exc:
                print(
                    f"[worker] ERROR {module}: {exc}",
                    file=sys.stderr,
                    flush=True,
                )
                failed_files.append(module)
                continue
            timings.extend(file_timings)
            if code != 0:
                failed_files.append(mod)
    finally:
        if not pool_closed:
            pool.terminate()
            pool.join()
        line_queue.close()
        line_queue.join_thread()
    failed_files.sort()
    total = time.perf_counter() - started
    print_summary(
        timings,
        total,
        slowest,
        files=len(files),
        failed_files=failed_files,
    )
    return 0 if not failed_files else 1


def run_serial(start_dir: Path, top_dir: Path, pattern: str, slowest: int) -> int:
    suite = unittest.defaultTestLoader.discover(
        str(start_dir), pattern=pattern, top_level_dir=str(top_dir)
    )
    print(f"[suite] 发现 {suite.countTestCases()} 个用例，开始运行", flush=True)
    runner = unittest.TextTestRunner(verbosity=0, resultclass=TimedResult)
    started = time.perf_counter()
    result = runner.run(suite)
    total = time.perf_counter() - started
    timings: list[tuple[str, float, str]] = getattr(result, "timings", [])
    print_summary(timings, total, slowest)
    return 0 if result.wasSuccessful() else 1


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.slowest < 0:
        parser.error("--slowest 必须 >= 0")
    if args.jobs < 0:
        parser.error("--jobs 必须 >= 0")
    start_dir = Path(args.start_dir)
    if not start_dir.is_absolute():
        start_dir = ROOT / start_dir
    top_dir = Path(args.top_dir)
    if not top_dir.is_absolute():
        top_dir = ROOT / top_dir
    if not start_dir.is_dir():
        print(f"测试目录不存在: {start_dir}", file=sys.stderr)
        return 2
    files = discover_test_files(start_dir, args.pattern)
    jobs = resolve_jobs(args.jobs, len(files))
    if jobs > 1 and len(files) > 1:
        try:
            modules = [module_name_for(path, top_dir) for path in files]
        except ValueError as exc:
            print(f"测试文件不在 --top-dir 下，无法并行加载: {exc}", file=sys.stderr)
            return 2
        return run_parallel(files, modules, jobs, top_dir, args.slowest)
    return run_serial(start_dir, top_dir, args.pattern, args.slowest)


if __name__ == "__main__":
    raise SystemExit(main())
