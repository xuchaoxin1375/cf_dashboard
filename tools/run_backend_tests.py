# -*- coding: utf-8 -*-
"""运行后端 unittest，实时输出逐用例耗时，并在结束时汇总最慢用例与模块。

供 tools/verify.ps1 的 backend-unittest 步骤调用；自动发现 tests/test_*.py。
退出码：0 全部通过；1 存在失败或错误；2 参数或目录错误。
"""

from __future__ import annotations

import argparse
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TimedResult(unittest.TextTestResult):
    """记录每个用例耗时，并实时打印结果行。"""

    def __init__(self, stream, descriptions, verbosity):
        super().__init__(stream, descriptions, verbosity)
        self._started: dict[int, float] = {}
        self._outcomes: dict[int, str] = {}
        self.timings: list[tuple[str, float, str]] = []

    def startTest(self, test):
        self._started[id(test)] = time.perf_counter()
        super().startTest(test)

    def _record(self, test, outcome):
        key = id(test)
        started = self._started.pop(key, None)
        elapsed = time.perf_counter() - started if started is not None else 0.0
        self.timings.append((test.id(), elapsed, outcome))
        print(f"[test] {outcome:<4} {elapsed:7.2f}s {test.id()}", flush=True)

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
        super().stopTest(test)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="运行后端 unittest，实时输出逐用例耗时，并汇总最慢用例与模块。"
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
    return parser


def print_summary(
    timings: list[tuple[str, float, str]], total: float, slowest: int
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
    print(
        f"[summary] total={total:.2f}s tests={len(timings)} ok={counts['ok']} "
        f"fail={counts['FAIL']} error={counts['ERROR']} skip={counts['skip']}",
        flush=True,
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.slowest < 0:
        parser.error("--slowest 必须 >= 0")
    start_dir = Path(args.start_dir)
    if not start_dir.is_absolute():
        start_dir = ROOT / start_dir
    top_dir = Path(args.top_dir)
    if not top_dir.is_absolute():
        top_dir = ROOT / top_dir
    if not start_dir.is_dir():
        print(f"测试目录不存在: {start_dir}", file=sys.stderr)
        return 2
    suite = unittest.defaultTestLoader.discover(
        str(start_dir), pattern=args.pattern, top_level_dir=str(top_dir)
    )
    print(f"[suite] 发现 {suite.countTestCases()} 个用例，开始运行", flush=True)
    runner = unittest.TextTestRunner(verbosity=0, resultclass=TimedResult)
    started = time.perf_counter()
    result = runner.run(suite)
    total = time.perf_counter() - started
    timings: list[tuple[str, float, str]] = getattr(result, "timings", [])
    print_summary(timings, total, args.slowest)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
