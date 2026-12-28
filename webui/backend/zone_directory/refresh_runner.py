# -*- coding: utf-8 -*-
"""所选域名刷新任务执行器：按账号复用客户端、总并发 4、取消与重试映射。"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from . import gateway
from .refresh_task import ZoneRefreshTask, account_name_of
from .store import ZoneSnapshotStore


def _refresh_item(
    task: ZoneRefreshTask,
    accounts_by_name: dict[str, dict[str, Any]],
    clients: dict[str, Any],
    current: threading.local,
    store: ZoneSnapshotStore,
    index: int,
    account_name: str,
    zone_id: str,
) -> None:
    """在工作线程中刷新单个域名；异常收敛为条目状态。"""
    if task.stop_requested():
        return
    if not task.begin_item(index):
        return
    current.index = index
    try:
        account = accounts_by_name.get(account_name)
        if account is None:
            task.mark_error(
                index,
                "账号不在当前配置中，请重新同步账号",
                "manual",
                False,
            )
            return
        client = clients.get(account_name)
        if client is None:
            task.mark_error(
                index,
                "账号客户端不可用，请重新同步账号",
                "manual",
                False,
            )
            return
        blocker = store.refresh_target_error(account, zone_id)
        if blocker:
            task.mark_error(index, blocker, "manual", False)
            return
        try:
            raw_zone = client.get_zone(zone_id)
        except Exception as exc:  # noqa: BLE001 - 失效条目按状态变化收敛
            if task.stop_requested():
                task.mark_cancelled(index)
                return
            raw = str(exc).strip() or "刷新域名信息失败"
            if not gateway.is_zone_missing_error(raw):
                raise
            result = store.remove_zone_from_refresh_snapshot(
                account, zone_id
            )
            if not result.get("ok"):
                task.mark_error(
                    index,
                    str(result.get("message") or "移除失效目录条目失败"),
                    "manual",
                    False,
                )
                return
            if result.get("db_error"):
                task.append_event(
                    "warning",
                    "快照未写入本地数据库，服务重启后会丢失",
                    account=account_name,
                    zone_id=zone_id,
                )
            task.mark_removed(index)
            return
        if task.stop_requested():
            task.mark_cancelled(index)
            return
        normalized = gateway.normalize_zone(raw_zone)
        if normalized is None:
            task.mark_error(
                index,
                "返回的域名信息无效或缺少必填字段",
                "manual",
                False,
            )
            return
        result = store.refresh_zone_in_snapshot(
            account, zone_id, normalized
        )
        if not result.get("ok"):
            task.mark_error(
                index,
                str(result.get("message") or "更新目录快照失败"),
                "manual",
                False,
                zone_name=normalized["name"],
            )
            return
        if result.get("db_error"):
            task.append_event(
                "warning",
                "快照未写入本地数据库，服务重启后会丢失",
                account=account_name,
                zone_id=zone_id,
            )
        task.mark_done(index, normalized)
    except KeyboardInterrupt:
        task.mark_cancelled(index)
    except Exception as exc:  # noqa: BLE001 - 单条失败不影响其他条目
        if task.stop_requested():
            task.mark_cancelled(index)
            return
        raw = str(exc).strip() or "刷新域名信息失败"
        error_kind, retryable = gateway.classify_error(raw)
        if error_kind == "cancelled":
            task.mark_cancelled(index)
        else:
            task.mark_error(index, raw, error_kind, retryable)
    finally:
        current.index = None


def run_zone_refresh(
    task: ZoneRefreshTask,
    accounts: list[dict[str, Any]],
    store: ZoneSnapshotStore,
    proxy_pool: Any = None,
) -> None:
    """执行一次所选域名刷新任务；供管理器线程池调用。"""
    if task.stop_requested():
        task.finish(cancelled=True)
        return
    task.start()
    if task.stop_requested():
        task.finish(cancelled=True)
        return

    accounts_by_name = {
        account_name_of(account): account for account in accounts
    }
    current = threading.local()
    clients: dict[str, Any] = {}
    groups: dict[str, list[tuple[int, str]]] = {}
    for index, account_name, zone_id in task.pending_targets():
        groups.setdefault(account_name, []).append((index, zone_id))

    for account_name, rows in groups.items():
        account = accounts_by_name.get(account_name)
        if account is None:
            for index, _zone_id in rows:
                if task.begin_item(index):
                    task.mark_error(
                        index,
                        "账号不在当前配置中，请重新同步账号",
                        "manual",
                        False,
                    )
            continue
        try:
            client = gateway.create_directory_client(
                account,
                workers=task.workers,
                interval=task.interval,
                max_retries=task.max_retries,
                proxy_pool=proxy_pool,
                stop_event=task.stop_event,
            )

            def listener(
                text: str, account_key: str = account_name
            ) -> None:
                parsed = gateway.parse_retry_log(text)
                if not parsed:
                    return
                task.note_retry(
                    getattr(current, "index", None),
                    kind=str(parsed["kind"]),
                    delay=float(parsed["delay"]),
                    attempt=int(parsed["attempt"]),
                    max_attempts=int(parsed["max_attempts"]),
                    account=account_key,
                )

            try:
                client.set_log_listener(listener)
            except Exception:  # noqa: BLE001 - 监听失败不影响刷新
                pass
            clients[account_name] = client
        except Exception as exc:  # noqa: BLE001 - 单账号构建失败不阻断其他账号
            raw = str(exc).strip() or "构建账号客户端失败"
            error_kind, retryable = gateway.classify_error(raw)
            for index, _zone_id in rows:
                if task.begin_item(index):
                    task.mark_error(
                        index,
                        f"构建账号客户端失败: {raw}",
                        error_kind,
                        retryable,
                    )

    todo = [
        (index, account_name, zone_id)
        for index, account_name, zone_id in task.pending_targets()
        if account_name in clients
    ]
    if todo:
        try:
            workers = max(1, min(int(task.workers), len(todo)))
            with ThreadPoolExecutor(
                max_workers=workers, thread_name_prefix="zone-refresh"
            ) as executor:
                futures = [
                    executor.submit(
                        _refresh_item,
                        task,
                        accounts_by_name,
                        clients,
                        current,
                        store,
                        index,
                        account_name,
                        zone_id,
                    )
                    for index, account_name, zone_id in todo
                ]
                for future in as_completed(futures):
                    future.result()
        except Exception as exc:  # noqa: BLE001 - 编排异常转为任务级错误
            task.finish(fatal_error=f"刷新任务编排异常: {exc}")
            return
    task.finish(cancelled=task.stop_requested())
