# -*- coding: utf-8 -*-
"""在线详细导出任务执行器：账号发现、按账号复用客户端、取消与重试映射。"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from . import csv_export, gateway
from .export_task import ZoneExportTask
from .refresh_task import utc_now


def _clear_context(current: threading.local) -> None:
    current.phase = ""
    current.account = ""
    current.index = None
    current.zone_id = ""


def _make_listener(
    task: ZoneExportTask, account_name: str, current: threading.local
):
    def listener(text: str) -> None:
        parsed = gateway.parse_retry_log(text)
        if not parsed:
            return
        phase = getattr(current, "phase", "")
        if phase == "account":
            task.note_account_retry(
                account_name,
                kind=str(parsed["kind"]),
                delay=float(parsed["delay"]),
                attempt=int(parsed["attempt"]),
                max_attempts=int(parsed["max_attempts"]),
            )
            return
        index = getattr(current, "index", None)
        task.note_retry(
            index if phase == "item" else None,
            kind=str(parsed["kind"]),
            delay=float(parsed["delay"]),
            attempt=int(parsed["attempt"]),
            max_attempts=int(parsed["max_attempts"]),
            account=account_name,
            zone_id=str(getattr(current, "zone_id", "") or ""),
        )

    return listener


def _build_clients(
    task: ZoneExportTask,
    accounts_by_name: dict[str, dict[str, Any]],
    names: list[str],
    clients: dict[str, Any],
    current: threading.local,
    proxy_pool: Any,
) -> dict[str, tuple[str, str, bool]]:
    """按账号构造共享客户端；返回构建失败映射 name -> (message, kind, retryable)。"""
    errors: dict[str, tuple[str, str, bool]] = {}
    for name in dict.fromkeys(names):
        if name in clients:
            continue
        account = accounts_by_name.get(name)
        if account is None:
            errors[name] = ("账号不在当前配置中，请重新配置账号", "manual", False)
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
            try:
                client.set_log_listener(
                    _make_listener(task, name, current)
                )
            except Exception:  # noqa: BLE001 - 监听失败不影响导出
                pass
            clients[name] = client
        except Exception as exc:  # noqa: BLE001 - 单账号构建失败不阻断其他账号
            raw = str(exc).strip() or "构建账号客户端失败"
            error_kind, retryable = gateway.classify_error(raw)
            errors[name] = (
                f"构建账号客户端失败: {raw}",
                error_kind,
                retryable,
            )
    return errors


def _discover_account(
    task: ZoneExportTask,
    client: Any,
    account_name: str,
    current: threading.local,
) -> None:
    if task.stop_requested():
        return
    if not task.begin_account(account_name):
        return
    current.phase = "account"
    current.account = account_name
    current.index = None
    current.zone_id = ""
    try:
        raw_zones = client.list_zones()
        if task.stop_requested():
            return
        normalized = gateway.normalize_zones(raw_zones)
        task.finish_account_success(account_name, normalized)
    except KeyboardInterrupt:
        return
    except Exception as exc:  # noqa: BLE001 - 单条失败不影响其他账号
        if task.stop_requested():
            return
        raw = str(exc).strip() or "读取域名列表失败"
        error_kind, retryable = gateway.classify_error(raw)
        if error_kind == "cancelled":
            return
        task.finish_account_error(account_name, raw, error_kind, retryable)
    finally:
        _clear_context(current)


def _export_item(
    task: ZoneExportTask,
    accounts_by_name: dict[str, dict[str, Any]],
    clients: dict[str, Any],
    current: threading.local,
    index: int,
    account_name: str,
    zone_id: str,
) -> None:
    if task.stop_requested():
        return
    if not task.begin_item(index):
        return
    current.phase = "item"
    current.account = account_name
    current.index = index
    current.zone_id = zone_id
    account = accounts_by_name.get(account_name)
    meta = account or {
        "name": account_name,
        "email": task.account_emails.get(account_name, ""),
    }
    zone_name_hint = task.item_zone_name(index)
    try:
        if account is None:
            now = utc_now()
            message = "账号不在当前配置中，请重新配置账号"
            task.mark_error(
                index,
                message,
                "manual",
                False,
                zone_name=zone_name_hint,
                row=csv_export.online_error_row(
                    meta,
                    zone_id=zone_id,
                    zone_name=zone_name_hint,
                    error=message,
                    synced_at=now,
                ),
                synced_at=now,
            )
            return
        client = clients.get(account_name)
        if client is None:
            now = utc_now()
            message = "账号客户端不可用，请重新导出"
            task.mark_error(
                index,
                message,
                "manual",
                False,
                zone_name=zone_name_hint,
                row=csv_export.online_error_row(
                    meta,
                    zone_id=zone_id,
                    zone_name=zone_name_hint,
                    error=message,
                    synced_at=now,
                ),
                synced_at=now,
            )
            return
        seed = task.item_seed(index)
        if seed is not None:
            zone_data = seed
        else:
            raw_zone = client.get_zone(zone_id)
            if task.stop_requested():
                task.mark_cancelled(index)
                return
            zone_data = gateway.normalize_zone(raw_zone)
            if zone_data is None:
                now = utc_now()
                message = "返回的域名信息无效或缺少必填字段"
                task.mark_error(
                    index,
                    message,
                    "manual",
                    False,
                    zone_name=zone_name_hint,
                    row=csv_export.online_error_row(
                        meta,
                        zone_id=zone_id,
                        zone_name=zone_name_hint,
                        error=message,
                        synced_at=now,
                    ),
                    synced_at=now,
                )
                return
        zone_name = str(zone_data.get("name") or zone_name_hint)
        resolved_zone_id = str(zone_data.get("id") or zone_id)
        if task.stop_requested():
            task.mark_cancelled(index)
            return
        summary = client.email_routing_summary(resolved_zone_id)
        if task.stop_requested():
            task.mark_cancelled(index)
            return
        if not isinstance(summary, dict):
            summary = {}
        synced_at = utc_now()
        row = csv_export.online_row(
            account, zone_data, summary, synced_at
        )
        warning = str(summary.get("email_routing_error") or "").strip()
        task.mark_done(
            index,
            row=row,
            synced_at=synced_at,
            zone_name=zone_name,
            warning=warning,
        )
    except KeyboardInterrupt:
        task.mark_cancelled(index)
    except Exception as exc:  # noqa: BLE001 - 单条失败不影响其他条目
        if task.stop_requested():
            task.mark_cancelled(index)
            return
        raw = str(exc).strip() or "导出域名信息失败"
        error_kind, retryable = gateway.classify_error(raw)
        if error_kind == "cancelled":
            task.mark_cancelled(index)
            return
        now = utc_now()
        task.mark_error(
            index,
            raw,
            error_kind,
            retryable,
            zone_name=zone_name_hint,
            row=csv_export.online_error_row(
                meta,
                zone_id=zone_id,
                zone_name=zone_name_hint,
                error=raw,
                synced_at=now,
            ),
            synced_at=now,
        )
    finally:
        _clear_context(current)


def _fail_items_for_account(
    task: ZoneExportTask,
    account_name: str,
    meta: dict[str, Any],
    message: str,
    error_kind: str,
    retryable: bool,
    items: list[tuple[int, str, str]],
) -> None:
    for index, item_account, zone_id in items:
        if item_account != account_name:
            continue
        if not task.begin_item(index):
            continue
        now = utc_now()
        zone_name = task.item_zone_name(index)
        task.mark_error(
            index,
            message,
            error_kind,
            retryable,
            zone_name=zone_name,
            row=csv_export.online_error_row(
                meta,
                zone_id=zone_id,
                zone_name=zone_name,
                error=message,
                synced_at=now,
            ),
            synced_at=now,
        )


def run_zone_export(
    task: ZoneExportTask,
    accounts: list[dict[str, Any]],
    proxy_pool: Any = None,
) -> None:
    """执行一次在线详细导出任务；供管理器线程池调用。"""
    if task.stop_requested():
        task.finish(cancelled=True)
        return
    task.start()
    if task.stop_requested():
        task.finish(cancelled=True)
        return
    try:
        accounts_by_name = {
            gateway.account_name(account): account
            for account in accounts
            if isinstance(account, dict)
        }
        current = threading.local()
        _clear_context(current)
        clients: dict[str, Any] = {}

        pending_accounts = task.pending_account_names()
        if pending_accounts and task.status == "discovering":
            build_errors = _build_clients(
                task,
                accounts_by_name,
                pending_accounts,
                clients,
                current,
                proxy_pool,
            )
            for name, (message, error_kind, retryable) in build_errors.items():
                if task.begin_account(name):
                    task.finish_account_error(
                        name, message, error_kind, retryable
                    )
            runnable_accounts = [
                name
                for name in pending_accounts
                if name in clients and name in accounts_by_name
            ]
            if runnable_accounts:
                workers = max(
                    1, min(int(task.workers), len(runnable_accounts))
                )
                with ThreadPoolExecutor(
                    max_workers=workers,
                    thread_name_prefix="zone-export-discover",
                ) as executor:
                    futures = [
                        executor.submit(
                            _discover_account,
                            task,
                            clients[name],
                            name,
                            current,
                        )
                        for name in runnable_accounts
                    ]
                    for future in as_completed(futures):
                        future.result()

        if task.stop_requested():
            task.finish(cancelled=True)
            return
        if task.status == "discovering":
            task.finalize_discovery()
            if not task.begin_running_phase():
                task.finish(cancelled=task.stop_requested())
                return

        pending_items = task.pending_item_targets()
        if pending_items:
            needed_accounts = [
                account_name
                for _index, account_name, _zone_id in pending_items
            ]
            build_errors = _build_clients(
                task,
                accounts_by_name,
                needed_accounts,
                clients,
                current,
                proxy_pool,
            )
            for name, (message, error_kind, retryable) in build_errors.items():
                meta = accounts_by_name.get(name) or {
                    "name": name,
                    "email": task.account_emails.get(name, ""),
                }
                _fail_items_for_account(
                    task,
                    name,
                    meta,
                    message,
                    error_kind,
                    retryable,
                    pending_items,
                )
            todo = [
                (index, account_name, zone_id)
                for index, account_name, zone_id in pending_items
                if account_name in clients
            ]
            if todo:
                workers = max(1, min(int(task.workers), len(todo)))
                with ThreadPoolExecutor(
                    max_workers=workers, thread_name_prefix="zone-export"
                ) as executor:
                    futures = [
                        executor.submit(
                            _export_item,
                            task,
                            accounts_by_name,
                            clients,
                            current,
                            index,
                            account_name,
                            zone_id,
                        )
                        for index, account_name, zone_id in todo
                    ]
                    for future in as_completed(futures):
                        future.result()
        task.finish(cancelled=task.stop_requested())
    except Exception as exc:  # noqa: BLE001 - 编排异常转为任务级错误
        task.finish(fatal_error=f"导出任务编排异常: {exc}")
