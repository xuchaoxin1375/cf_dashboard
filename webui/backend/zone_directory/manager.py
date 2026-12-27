# -*- coding: utf-8 -*-
"""跨账号域名目录同步管理器：单活动运行、最近快照与线程池生命周期。"""

from __future__ import annotations

import itertools
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from typing import Any, Callable, Optional

from .contracts import MAX_RETRIES
from .runner import run_directory_sync
from .store import ZoneSnapshotStore
from .task import DirectorySyncTask, idle_snapshot


class ZoneDirectoryManager:
    """同一时间最多一个活动同步运行，并保留最近一次运行快照。"""

    def __init__(
        self,
        store: Optional[ZoneSnapshotStore] = None,
        runner: Callable[..., None] = run_directory_sync,
        account_workers: Optional[int] = None,
        interval: Optional[float] = None,
        max_retries: int = MAX_RETRIES,
    ) -> None:
        self._store = store or ZoneSnapshotStore()
        self._runner = runner
        self._account_workers = (
            None if account_workers is None else int(account_workers)
        )
        self._interval = None if interval is None else float(interval)
        self._max_retries = int(max_retries)
        self._pool = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="zone-directory-run"
        )
        self._lock = Lock()
        self._counter = itertools.count(1)
        self._task: Optional[DirectorySyncTask] = None

    @property
    def store(self) -> ZoneSnapshotStore:
        return self._store

    def _effective_params(self) -> tuple[int, float]:
        """返回本次/当前生效的账号并发与账号内请求间隔。

        未显式构造覆盖时读取目录存储当前保存的同步速度设置。
        """
        workers = (
            self._account_workers
            if self._account_workers is not None
            else self._store.sync_account_workers
        )
        interval = (
            self._interval
            if self._interval is not None
            else self._store.sync_request_interval
        )
        return int(workers), float(interval)

    def has_active(self) -> bool:
        with self._lock:
            task = self._task
        return bool(task is not None and task.is_active())

    def syncing_accounts(self) -> set[str]:
        with self._lock:
            task = self._task
        if task is None or not task.is_active():
            return set()
        return task.syncing_accounts()

    def start(
        self,
        accounts: list[dict[str, Any]],
        *,
        stale_only: bool = False,
        proxy_pool: Any = None,
    ) -> DirectorySyncTask:
        """创建并提交同步运行；已有活动运行时幂等返回当前任务。"""
        with self._lock:
            if self._task is not None and self._task.is_active():
                return self._task
            sync_id = f"zs-{next(self._counter):04d}"
            account_names = [
                str(account.get("name") or account.get("email") or "unknown")
                for account in accounts
            ]
            account_workers, interval = self._effective_params()
            task = DirectorySyncTask(
                id=sync_id,
                account_names=account_names,
                stale_only=bool(stale_only),
                account_workers=account_workers,
                interval=interval,
                max_retries=self._max_retries,
            )
            task.append_event(
                "info",
                f"同步任务已创建，目标 {len(accounts)} 个账号",
            )
            self._task = task
            self._pool.submit(self._runner, task, accounts, self._store, proxy_pool)
            return task

    def cancel(self) -> bool:
        """请求取消当前活动运行；无运行或已终态返回 False。"""
        with self._lock:
            task = self._task
        if task is None or task.is_terminal():
            return False
        return task.request_cancel()

    def snapshot(self) -> dict[str, Any]:
        """返回当前或最近一次运行快照；尚无运行时返回 idle。"""
        with self._lock:
            task = self._task
        revision = self._store.revision
        if task is None:
            account_workers, interval = self._effective_params()
            return idle_snapshot(
                revision,
                account_workers=account_workers,
                interval=interval,
                max_retries=self._max_retries,
            )
        return task.snapshot(revision)

    def shutdown(self) -> None:
        """停止接受新运行并取消进行中的同步（测试或重新配置用）。"""
        with self._lock:
            task = self._task
            self._task = None
        if task is not None and not task.is_terminal():
            task.request_cancel()
        self._pool.shutdown(wait=False, cancel_futures=True)
