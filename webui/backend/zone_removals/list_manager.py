# -*- coding: utf-8 -*-
"""按清单移除任务注册表与调度线程池。"""

from __future__ import annotations

import itertools
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from typing import Any, Callable, Optional

from .list_runner import run_list_removal_task
from .list_task import ListRemovalTask

MAX_PARALLEL_TASKS = 1
MAX_RETAINED_TASKS = 20


class ListRemovalManager:
    """限制并行按清单移除任务数，保留最近任务，提供确认、取消与重试入口。"""

    def __init__(
        self,
        max_parallel_tasks: int = MAX_PARALLEL_TASKS,
        max_retained_tasks: int = MAX_RETAINED_TASKS,
        runner: Callable[..., None] = run_list_removal_task,
    ) -> None:
        self._pool = ThreadPoolExecutor(
            max_workers=max(1, int(max_parallel_tasks)),
            thread_name_prefix="list-removal-task",
        )
        self._tasks: "OrderedDict[str, ListRemovalTask]" = OrderedDict()
        self._lock = Lock()
        self._counter = itertools.count(1)
        self._max_tasks = max(1, int(max_retained_tasks))
        self._runner = runner

    def start(
        self,
        accounts: list[dict[str, Any]],
        proxy_pool: Any = None,
        *,
        scope: str = "all",
        account: str = "",
        entries: list[dict[str, str]],
        configured_accounts: list[str],
        duplicate_total: int = 0,
        invalid_total: int = 0,
    ) -> ListRemovalTask:
        """创建任务并提交扫描执行；调用方需保证账号列表与条目非空。"""
        with self._lock:
            task_id = f"zl-{next(self._counter):04d}"
            account_names = [
                str(item.get("name") or item.get("email") or "unknown")
                for item in accounts
            ]
            task = ListRemovalTask(
                id=task_id,
                accounts_total=len(accounts),
                scope=scope,
                account=account,
                account_names=account_names,
                entries=list(entries),
                configured_accounts=list(configured_accounts),
                duplicate_total=duplicate_total,
                invalid_total=invalid_total,
            )
            scope_text = (
                f"准备扫描账号 {account}"
                if scope == "account"
                else f"准备扫描 {len(accounts)} 个账号"
            )
            task.append_event(
                "info",
                f"任务已创建，{scope_text}并按清单匹配域名"
                f"（清单有效 {len(entries)} 条）",
            )
            self._tasks[task_id] = task
            self._prune_unlocked()
        self._pool.submit(self._runner, task, accounts, proxy_pool, "scan")
        return task

    def get(self, task_id: str) -> Optional[ListRemovalTask]:
        with self._lock:
            return self._tasks.get(task_id)

    def confirm(
        self,
        task_id: str,
        targets: list[tuple[str, str]],
        accounts: list[dict[str, Any]],
        proxy_pool: Any = None,
    ) -> ListRemovalTask:
        """确认选中目标并提交删除；目标校验失败抛领域异常。"""
        task = self.get(task_id)
        if task is None:
            raise KeyError(task_id)
        task.prepare_delete(targets)
        self._pool.submit(self._runner, task, accounts, proxy_pool, "delete")
        return task

    def cancel(self, task_id: str) -> bool:
        task = self.get(task_id)
        return bool(task and task.request_cancel())

    def retry_task(
        self,
        task_id: str,
        accounts: list[dict[str, Any]],
        proxy_pool: Any = None,
    ) -> ListRemovalTask:
        """只重试可重试失败项并提交执行；状态冲突抛领域异常。"""
        task = self.get(task_id)
        if task is None:
            raise KeyError(task_id)
        task.prepare_retry()
        self._pool.submit(self._runner, task, accounts, proxy_pool, "retry")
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
