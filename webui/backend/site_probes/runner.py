# -*- coding: utf-8 -*-
"""拨测执行器：按运行项冻结参数构造检查器并并发执行，把逐项结果写回轮次状态。"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Optional

from .checker import utc_now_ms
from .contracts import (
    SITE_PROBE_WORKERS,
    DnsView,
    HttpStageView,
    ProbeResultView,
    ReasonView,
)
from .egress import EgressSnapshot
from .task import ProbeRun

logger = logging.getLogger(__name__)


def _probe_error_result(
    run: ProbeRun,
    egress: EgressSnapshot,
    site_id: Optional[int],
    host: str,
    message: str,
) -> ProbeResultView:
    return ProbeResultView(
        site_id=site_id,
        host=host,
        run_id=run.run_id,
        trigger=run.trigger,
        egress_mode=egress.mode,
        probe_mode=egress.probe_mode,
        probe_path=egress.probe_path,
        ok_standard=egress.ok_standard,
        checked_at=utc_now_ms(),
        verdict="probe_error",
        reasons=[ReasonView(code="probe_error", message=message)],
        dns=DnsView(
            status="unavailable",
            provider=egress.doh_provider,
            error=message,
        ),
        robots=HttpStageView(skipped=True),
        home=HttpStageView(skipped=True),
    )


def _probe_one(
    run: ProbeRun,
    checker_factory: Callable[[EgressSnapshot], Any],
    index: int,
    site_id: Optional[int],
    host: str,
    on_item_done: Optional[Callable[[int], None]] = None,
) -> None:
    if run.stop_requested():
        return
    if not run.mark_running(index):
        return
    egress = run.item_egress(index)
    proxies = egress.proxies_for(0)
    try:
        checker = checker_factory(egress)
        result = checker.check(
            site_id=site_id,
            host=host,
            run_id=run.run_id,
            trigger=run.trigger,
            proxies=proxies,
        )
        result = result.model_copy(
            update={
                "site_id": site_id,
                "run_id": run.run_id,
                "trigger": run.trigger,
                "egress_mode": egress.mode,
                "probe_mode": egress.probe_mode,
                "probe_path": egress.probe_path,
                "ok_standard": egress.ok_standard,
            }
        )
    except KeyboardInterrupt:
        run.request_cancel()
        return
    except Exception as exc:  # noqa: BLE001 - 单站异常收敛为 probe_error
        if run.stop_requested():
            return
        result = _probe_error_result(
            run,
            egress,
            site_id,
            host,
            f"检查执行异常（{type(exc).__name__}）",
        )
    if run.stop_requested():
        return
    if not run.mark_done(index, result):
        return
    if on_item_done is not None:
        try:
            on_item_done(index)
        except Exception:  # noqa: BLE001 - 逐项落库失败在终态时重试并统一收敛
            logger.exception("写入拨测运行项失败 run=%s index=%s", run.run_id, index)


def run_probe_run(
    run: ProbeRun,
    checker_factory: Callable[[EgressSnapshot], Any],
    workers: int = SITE_PROBE_WORKERS,
    on_item_done: Optional[Callable[[int], None]] = None,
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
            executor.submit(
                _probe_one,
                run,
                checker_factory,
                index,
                site_id,
                host,
                on_item_done,
            )
            for index, site_id, host in targets
        ]
        for future in as_completed(futures):
            try:
                future.result()
            except Exception:  # noqa: BLE001 - 单项执行异常不中断其余站点
                continue
