# -*- coding: utf-8 -*-
"""跨账号域名目录同步执行器：4 账号并发、单飞读取、重试映射与取消收敛。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from . import gateway
from .contracts import ZONE_PAGE_WORKERS
from .store import FetchCancelled, ZoneSnapshotStore, account_fingerprint
from .task import DirectorySyncTask


def _handle_engine_log(
    task: DirectorySyncTask, account: str, text: str
) -> None:
    parsed = gateway.parse_retry_log(text)
    if not parsed:
        return
    task.note_retry(
        account,
        kind=str(parsed["kind"]),
        delay=float(parsed["delay"]),
        attempt=int(parsed["attempt"]),
        max_attempts=int(parsed["max_attempts"]),
    )


def _sync_account(
    task: DirectorySyncTask,
    account: dict[str, Any],
    store: ZoneSnapshotStore,
    proxy_pool: Any = None,
) -> None:
    """在工作线程中同步单个账号；异常收敛为账号状态。"""
    name = gateway.account_name(account)
    if task.stop_requested():
        return
    if not task.begin_account(name):
        return

    def fetch_fn() -> list[dict[str, Any]]:
        if task.stop_requested():
            raise FetchCancelled()
        client = gateway.create_directory_client(
            account,
            workers=1,
            interval=task.interval,
            max_retries=task.max_retries,
            proxy_pool=proxy_pool,
            stop_event=task.stop_event,
            page_workers=ZONE_PAGE_WORKERS,
        )
        try:
            client.set_log_listener(
                lambda text: _handle_engine_log(task, name, text)
            )
        except Exception:  # noqa: BLE001 - 监听失败不影响读取
            pass
        return client.list_zones()

    try:
        result = store.fetch_for_sync(
            account,
            force=not task.stale_only,
            fetch_fn=fetch_fn,
            is_cancelled=task.stop_requested,
        )
    except FetchCancelled:
        task.mark_cancelled(name)
        return
    except KeyboardInterrupt:
        task.request_cancel()
        task.mark_cancelled(name)
        return
    except Exception as exc:  # noqa: BLE001 - 单账号失败继续其他账号
        if task.stop_requested():
            task.mark_cancelled(name)
            return
        raw = str(exc).strip() or "读取账号域名列表失败"
        kind, retryable = gateway.classify_error(raw)
        if kind == "cancelled":
            task.mark_cancelled(name)
            return
        store.record_failure(name, account_fingerprint(account), raw)
        task.mark_error(name, raw, kind, retryable)
        return

    if result.get("db_error"):
        task.append_event(
            "warning",
            "快照未写入本地数据库，服务重启后会丢失",
            account=name,
        )
    task.mark_done(name, len(result.get("zones") or []))


def run_directory_sync(
    task: DirectorySyncTask,
    accounts: list[dict[str, Any]],
    store: ZoneSnapshotStore,
    proxy_pool: Any = None,
) -> None:
    """执行一次目录同步运行；供管理器线程池调用。"""
    if task.stop_requested():
        task.finish(cancelled=True)
        return
    task.start()
    if task.stop_requested():
        task.finish(cancelled=True)
        return
    if not accounts:
        task.finish(fatal_error="没有可同步的账号")
        return
    try:
        workers = max(1, min(int(task.account_workers), len(accounts)))
        with ThreadPoolExecutor(
            max_workers=workers, thread_name_prefix="zone-directory-sync"
        ) as executor:
            futures = [
                executor.submit(_sync_account, task, account, store, proxy_pool)
                for account in accounts
            ]
            for future in as_completed(futures):
                future.result()
    except Exception as exc:  # noqa: BLE001 - 编排异常转为任务级错误
        task.finish(fatal_error=f"同步账号域名异常: {exc}")
        return
    task.finish(cancelled=task.stop_requested())
