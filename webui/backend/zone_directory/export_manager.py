# -*- coding: utf-8 -*-
"""在线详细导出任务管理器：单活动任务、最近终态保留与线程池生命周期。"""

from __future__ import annotations

import itertools
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from typing import Any, Callable, Optional

from ..errors import InvalidInputError, NotFoundError, StateConflictError
from . import gateway
from .contracts import (
    EXPORT_WORKERS,
    INTERVAL,
    MAX_EXPORT_SELECTED,
    MAX_RETAINED_EXPORT_TASKS,
    MAX_RETRIES,
)
from .export_runner import run_zone_export
from .export_task import ZoneExportTask, prepare_export_targets
from .refresh_task import account_name_of
from .store import ZoneSnapshotStore


def _not_found(task_id: str) -> NotFoundError:
    return NotFoundError(f"导出任务不存在或已失效: {task_id}")


class ZoneExportManager:
    """同一时间最多一个活动导出任务，保留最近终态任务快照。"""

    def __init__(
        self,
        store: Optional[ZoneSnapshotStore] = None,
        runner: Callable[..., None] = run_zone_export,
        workers: int = EXPORT_WORKERS,
        interval: float = INTERVAL,
        max_retries: int = MAX_RETRIES,
        max_retained: int = MAX_RETAINED_EXPORT_TASKS,
    ) -> None:
        self._store = store or ZoneSnapshotStore()
        self._runner = runner
        self._workers = int(workers)
        self._interval = float(interval)
        self._max_retries = int(max_retries)
        self._max_retained = max(1, int(max_retained))
        self._pool = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="zone-export-task"
        )
        self._tasks: "OrderedDict[str, ZoneExportTask]" = OrderedDict()
        self._lock = Lock()
        self._counter = itertools.count(1)

    @property
    def store(self) -> ZoneSnapshotStore:
        return self._store

    def _active_unlocked(self, exclude_id: str = "") -> Optional[ZoneExportTask]:
        for task_id, task in self._tasks.items():
            if task_id != exclude_id and task.is_active():
                return task
        return None

    def _prune_unlocked(self) -> None:
        terminal_ids = [
            task_id
            for task_id, task in self._tasks.items()
            if task.is_terminal()
        ]
        while len(terminal_ids) > self._max_retained:
            oldest = terminal_ids.pop(0)
            self._tasks.pop(oldest, None)

    def has_active(self) -> bool:
        with self._lock:
            return self._active_unlocked() is not None

    def start(
        self,
        accounts: list[dict[str, Any]],
        payload: Any,
        proxy_pool: Any = None,
    ) -> ZoneExportTask:
        """创建并提交在线详细导出任务；已有活动任务时抛 StateConflictError。"""
        scope = str(getattr(payload, "scope", "all") or "all")
        initial_targets: list[tuple[str, str, str]] = []
        account_names: list[str] = []
        if scope == "all":
            if not accounts:
                raise InvalidInputError("当前没有可用账号")
            account_names = [account_name_of(account) for account in accounts]
        else:
            targets = prepare_export_targets(
                accounts,
                payload,
                limit=MAX_EXPORT_SELECTED,
                label="在线导出",
            )
            self._store.ensure_loaded()
            initial_targets = [
                (
                    account,
                    zone_id,
                    self._store.lookup_zone_name(account, zone_id),
                )
                for account, zone_id in targets
            ]
        account_emails = {
            account_name_of(account): gateway.account_email(account)
            for account in accounts
        }
        with self._lock:
            if self._active_unlocked() is not None:
                raise StateConflictError(
                    "已有域名导出任务进行中，请等待完成或取消"
                )
            task_id = f"ze-{next(self._counter):04d}"
            task = ZoneExportTask(
                id=task_id,
                scope=scope,
                account_names=account_names,
                account_emails=account_emails,
                targets=initial_targets,
                workers=self._workers,
                interval=self._interval,
                max_retries=self._max_retries,
            )
            if scope == "all":
                message = (
                    f"导出任务已创建：范围全部账号（{len(account_names)} 个账号）"
                )
            else:
                message = f"导出任务已创建：所选 {len(initial_targets)} 个域名"
            task.append_event("info", message)
            self._tasks[task_id] = task
            self._prune_unlocked()
        self._pool.submit(self._runner, task, accounts, proxy_pool)
        return task

    def get(self, task_id: str) -> Optional[ZoneExportTask]:
        with self._lock:
            self._prune_unlocked()
            return self._tasks.get(task_id)

    def cancel_task(self, task_id: str) -> ZoneExportTask:
        task = self.get(task_id)
        if task is None:
            raise _not_found(task_id)
        if not task.request_cancel():
            raise StateConflictError("导出任务已结束，不能取消")
        return task

    def retry_task(
        self,
        task_id: str,
        accounts: list[dict[str, Any]],
        proxy_pool: Any = None,
    ) -> ZoneExportTask:
        with self._lock:
            self._prune_unlocked()
            task = self._tasks.get(task_id)
            if task is None:
                raise _not_found(task_id)
            if self._active_unlocked(exclude_id=task_id) is not None:
                raise StateConflictError(
                    "已有域名导出任务进行中，请等待完成或取消"
                )
            task.prepare_retry()
            self._pool.submit(self._runner, task, accounts, proxy_pool)
            return task

    def shutdown(self) -> None:
        """停止接受新任务并取消进行中的导出（测试或重新配置用）。"""
        with self._lock:
            tasks = list(self._tasks.values())
            self._tasks.clear()
        for task in tasks:
            if not task.is_terminal():
                task.request_cancel()
        self._pool.shutdown(wait=False, cancel_futures=True)
