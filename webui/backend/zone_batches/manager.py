# -*- coding: utf-8 -*-
"""批量建域任务注册表与调度线程池。"""

from __future__ import annotations

import itertools
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from typing import Any, Callable, Optional

from .contracts import PreparedZoneBatch
from .runner import run_zone_batch_task
from .task import ZoneBatchTask, build_initial_items

MAX_PARALLEL_BATCHES = 2
MAX_RETAINED_TASKS = 20


class ZoneBatchManager:
    """限制并行批次数，保留最近任务，提供取消/继续/重试入口。"""

    def __init__(
        self,
        max_parallel_batches: int = MAX_PARALLEL_BATCHES,
        max_retained_tasks: int = MAX_RETAINED_TASKS,
        runner: Callable[..., None] = run_zone_batch_task,
    ) -> None:
        self._pool = ThreadPoolExecutor(
            max_workers=max(1, int(max_parallel_batches)),
            thread_name_prefix="zone-batch-task",
        )
        self._tasks: "OrderedDict[str, ZoneBatchTask]" = OrderedDict()
        self._lock = Lock()
        self._counter = itertools.count(1)
        self._max_tasks = max(1, int(max_retained_tasks))
        self._runner = runner

    def start(
        self,
        account: dict[str, Any],
        prepared: PreparedZoneBatch,
        proxy_pool: Any = None,
    ) -> ZoneBatchTask:
        """创建任务并提交首轮执行；初始域名规范化失败会在此抛出。"""
        items = build_initial_items(list(prepared.domains))
        account_name = str(
            account.get("name") or account.get("email") or "unknown"
        )
        with self._lock:
            batch_id = f"zb-{next(self._counter):04d}"
            task = ZoneBatchTask(
                id=batch_id,
                account_name=account_name,
                params={
                    "workers": prepared.workers,
                    "interval": prepared.interval,
                    "max_retries": prepared.max_retries,
                },
                items=items,
                skip_existing=prepared.skip_existing,
            )
            task.append_event("info", f"任务已创建，共 {len(items)} 个域名")
            self._tasks[batch_id] = task
            self._prune_unlocked()
        self._pool.submit(self._runner, task, account, proxy_pool, "start")
        return task

    def get(self, batch_id: str) -> Optional[ZoneBatchTask]:
        with self._lock:
            return self._tasks.get(batch_id)

    def cancel(self, batch_id: str) -> bool:
        task = self.get(batch_id)
        return bool(task and task.request_cancel())

    def continue_task(
        self,
        batch_id: str,
        account: dict[str, Any],
        proxy_pool: Any = None,
    ) -> ZoneBatchTask:
        """把未处理项重新入队并提交执行；状态冲突抛 ValueError。"""
        task = self.get(batch_id)
        if task is None:
            raise KeyError(batch_id)
        task.reset_for_continue()
        self._pool.submit(self._runner, task, account, proxy_pool, "continue")
        return task

    def retry_task(
        self,
        batch_id: str,
        account: dict[str, Any],
        proxy_pool: Any = None,
    ) -> ZoneBatchTask:
        """只重试可重试失败项并提交执行；状态冲突抛 ValueError。"""
        task = self.get(batch_id)
        if task is None:
            raise KeyError(batch_id)
        task.reset_for_retry()
        self._pool.submit(self._runner, task, account, proxy_pool, "retry")
        return task

    def shutdown(self) -> None:
        """停止接受新任务并取消进行中的任务（测试或重新配置用）。"""
        with self._lock:
            tasks = list(self._tasks.values())
            self._tasks.clear()
        for task in tasks:
            task.request_cancel()
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _prune_unlocked(self) -> None:
        if len(self._tasks) <= self._max_tasks:
            return
        for key in list(self._tasks):
            task = self._tasks[key]
            if task.is_terminal():
                del self._tasks[key]
                if len(self._tasks) <= self._max_tasks:
                    return
