# -*- coding: utf-8 -*-
"""拨测执行器：按站点并发调用检查器，把逐项结果写回轮次状态。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from .checker import ProbeChecker, utc_now_ms
from .contracts import (
    SITE_PROBE_WORKERS,
    DnsView,
    HttpStageView,
    ProbeResultView,
    ReasonView,
)
from .task import ProbeRun


def _probe_error_result(
    run: ProbeRun, site_id: int, host: str, message: str
) -> ProbeResultView:
    return ProbeResultView(
        site_id=site_id,
        host=host,
        run_id=run.run_id,
        trigger=run.trigger,
        egress_mode=run.egress.mode,
        probe_mode=run.egress.probe_mode,
        checked_at=utc_now_ms(),
        verdict="probe_error",
        reasons=[ReasonView(code="probe_error", message=message)],
        dns=DnsView(
            status="unavailable",
            provider=run.egress.doh_provider,
            error=message,
        ),
        robots=HttpStageView(skipped=True),
        home=HttpStageView(skipped=True),
    )


def _probe_one(
    run: ProbeRun,
    checker: ProbeChecker,
    index: int,
    site_id: int,
    host: str,
) -> None:
    if run.stop_requested():
        return
    if not run.mark_running(index):
        return
    proxies = run.egress.proxies_for(index)
    try:
        result = checker.check(
            site_id=site_id,
            host=host,
            run_id=run.run_id,
            trigger=run.trigger,
            proxies=proxies,
        )
    except KeyboardInterrupt:
        run.request_cancel()
        return
    except Exception as exc:  # noqa: BLE001 - 单站异常收敛为 probe_error
        if run.stop_requested():
            return
        result = _probe_error_result(
            run,
            site_id,
            host,
            f"检查执行异常（{type(exc).__name__}）",
        )
    if run.stop_requested():
        return
    run.mark_done(index, result)


def run_probe_run(
    run: ProbeRun,
    checker: ProbeChecker,
    workers: int = SITE_PROBE_WORKERS,
) -> None:
    """执行一轮拨测；不抛出站点级异常，顶层异常交给管理器收敛为 failed。"""
    targets = run.targets()
    if not targets or run.stop_requested():
        return
    concurrency = max(1, min(int(workers), len(targets)))
    with ThreadPoolExecutor(
        max_workers=concurrency, thread_name_prefix="site-probe"
    ) as executor:
        futures: list[Any] = [
            executor.submit(_probe_one, run, checker, index, site_id, host)
            for index, site_id, host in targets
        ]
        for future in as_completed(futures):
            try:
                future.result()
            except Exception:  # noqa: BLE001 - 单项执行异常不中断其余站点
                continue
