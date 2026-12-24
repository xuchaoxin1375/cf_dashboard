# -*- coding: utf-8 -*-
"""待迁移域名跨账号移除任务执行器：扫描、确认后复核删除、重试映射与收尾。"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Optional

from .. import db
from ..services import zones as zones_service
from . import gateway
from .task import MovedRemovalTask

_RETRY_RE = re.compile(
    r"^\[RETRY\]\s+(?P<method>[A-Z]+)\s+(?P<endpoint>\S+)\s+"
    r"(?P<label>.+?)(?:\s+(?P<status>\d{3}))?，\s*"
    r"(?P<delay>\d+(?:\.\d+)?)s\s*后重试\s*\((?P<attempt>\d+)/(?P<total>\d+)\)"
)


def parse_retry_log(text: str) -> Optional[dict[str, Any]]:
    """解析引擎的 [RETRY] 日志；不匹配时返回 None。"""
    match = _RETRY_RE.search(str(text or "").strip())
    if not match:
        return None
    label = match.group("label").strip()
    status = match.group("status") or ""
    if status == "429" or "限流" in label:
        kind = "rate_limit"
    elif "网络错误" in label:
        kind = "network_error"
    else:
        kind = "server_error"
    return {
        "method": match.group("method"),
        "endpoint": match.group("endpoint"),
        "kind": kind,
        "delay": max(0.0, float(match.group("delay"))),
        "attempt": int(match.group("attempt")),
        "max_attempts": int(match.group("total")),
    }


def _handle_engine_log(
    task: MovedRemovalTask, text: str, account: str = ""
) -> None:
    parsed = parse_retry_log(text)
    if not parsed:
        return
    task.note_retry(
        task.current_item_index(),
        kind=str(parsed["kind"]),
        delay=float(parsed["delay"]),
        attempt=int(parsed["attempt"]),
        max_attempts=int(parsed["max_attempts"]),
        account=account,
    )


def account_name(account: dict[str, Any]) -> str:
    return str(account.get("name") or account.get("email") or "unknown")


def _delete_one(
    task: MovedRemovalTask,
    client: gateway.ZoneRemovalClient,
    fresh_zones: dict[str, dict[str, Any]],
    index: int,
    zone_id: str,
) -> None:
    """在工作线程中复核并删除单个域名；所有异常收敛为逐项状态。"""
    if task.stop_requested():
        return
    if not task.mark_in_flight(index):
        return
    task.bind_current(index)
    try:
        zone = fresh_zones.get(zone_id)
        if zone is None:
            task.mark_skipped(index, "zone 已不在账号中，未执行删除")
            return
        status = str(zone.get("status") or "").strip()
        if status.lower() != "moved":
            task.mark_skipped(
                index,
                f"状态已变为 {status or '未知'}，未执行删除",
                zone_status=status,
            )
            return
        client.delete_zone(zone_id)
        task.mark_removed(index)
    except KeyboardInterrupt:
        task.mark_cancelled(index, "已取消：请求未完成")
    except Exception as exc:  # noqa: BLE001 - 单项失败不中断整批
        if task.stop_requested():
            task.mark_cancelled(index, "已取消：请求未完成")
        else:
            raw = str(exc).strip() or "移除失败"
            error_kind, retryable = gateway.classify_error(raw)
            if error_kind == "cancelled":
                task.mark_cancelled(index, "已取消：请求未完成")
            else:
                task.mark_error(index, raw, error_kind, retryable)
    finally:
        task.bind_current(None)


def _write_audit(task: MovedRemovalTask) -> None:
    try:
        rows = task.audit_summaries()
    except Exception:  # noqa: BLE001 - 审计失败不影响任务结果
        return
    for row in rows:
        try:
            db.audit(
                "batch_delete",
                account=str(row.get("account") or ""),
                detail=(
                    f"moved_removals task={row.get('task_id')} "
                    f"run={row.get('run_seq')} "
                    f"removed={row.get('removed', 0)} "
                    f"skipped={row.get('skipped', 0)} "
                    f"failed={row.get('failed', 0)} "
                    f"cancelled={row.get('cancelled', 0)}"
                ),
            )
        except Exception:  # noqa: BLE001 - 审计失败不影响任务结果
            continue


def _scan_account(
    task: MovedRemovalTask,
    account: dict[str, Any],
    proxy_pool: Any = None,
) -> None:
    """在工作线程中读取单个账号并登记待迁移域名；异常收敛为账号状态。"""
    name = account_name(account)
    if task.stop_requested():
        return
    if not task.begin_account_scan(name):
        return
    try:
        client = gateway.create_removal_client(
            account,
            workers=task.workers,
            interval=task.interval,
            max_retries=task.max_retries,
            proxy_pool=proxy_pool,
            stop_event=task.stop_event,
        )
        try:
            client.set_log_listener(
                lambda text: _handle_engine_log(task, text, account=name)
            )
        except Exception:  # noqa: BLE001 - 监听失败不影响扫描
            pass
        zones = client.list_zones()
    except KeyboardInterrupt:
        task.request_cancel()
        task.mark_account_cancelled(name)
        return
    except Exception as exc:  # noqa: BLE001 - 单账号失败继续其他账号
        if task.stop_requested():
            task.mark_account_cancelled(name)
        else:
            task.record_account_error(name, str(exc))
        return
    if task.stop_requested():
        task.mark_account_cancelled(name, zones_total=len(zones))
        return
    found = 0
    for zone in gateway.moved_zones(zones):
        if task.stop_requested():
            break
        if task.add_found_zone(name, zone):
            found += 1
    if task.stop_requested():
        task.mark_account_cancelled(name, zones_total=len(zones))
        return
    task.mark_account_scanned(name, found, zones_total=len(zones))


def _run_scan(
    task: MovedRemovalTask,
    accounts: list[dict[str, Any]],
    proxy_pool: Any = None,
) -> None:
    task.start_scan()
    if task.stop_requested():
        task.finish_scan()
        return
    try:
        scan_workers = max(1, min(task.scan_workers, len(accounts)))
        with ThreadPoolExecutor(
            max_workers=scan_workers, thread_name_prefix="zone-removal-scan"
        ) as executor:
            futures = [
                executor.submit(_scan_account, task, account, proxy_pool)
                for account in accounts
            ]
            for future in as_completed(futures):
                future.result()
    except Exception as exc:  # noqa: BLE001 - 编排异常转为任务级错误
        task.finish_scan(fatal_error=f"扫描账号域名异常: {exc}")
        return
    task.finish_scan()


def _run_deletion(
    task: MovedRemovalTask,
    accounts: list[dict[str, Any]],
    proxy_pool: Any = None,
) -> None:
    try:
        by_name = {account_name(account): account for account in accounts}
        groups: dict[str, list[tuple[int, str, str]]] = {}
        for index, account, _zone, zone_id in task.queued_targets():
            groups.setdefault(account, []).append((index, _zone, zone_id))

        for name, rows in groups.items():
            if task.stop_requested():
                break
            task.set_current_account(name)
            account = by_name.get(name)
            if account is None:
                for index, _zone, _zone_id in rows:
                    task.mark_error(
                        index, "账号不在当前配置中", "manual", False
                    )
                continue
            try:
                client = gateway.create_removal_client(
                    account,
                    workers=task.workers,
                    interval=task.interval,
                    max_retries=task.max_retries,
                    proxy_pool=proxy_pool,
                    stop_event=task.stop_event,
                )
                try:
                    client.set_log_listener(
                        lambda text, acc=name: _handle_engine_log(
                            task, text, account=acc
                        )
                    )
                except Exception:  # noqa: BLE001 - 监听失败不影响删除
                    pass
            except Exception as exc:  # noqa: BLE001 - 客户端失败阻断该账号删除
                raw = str(exc).strip() or "构建账号客户端失败"
                kind, retryable = gateway.classify_error(raw)
                for index, _zone, _zone_id in rows:
                    task.mark_error(
                        index, f"构建账号客户端失败: {raw}", kind, retryable
                    )
                continue

            if task.stop_requested():
                break
            try:
                zones = client.list_zones()
            except KeyboardInterrupt:
                task.request_cancel()
                task.finish(cancelled=True)
                _write_audit(task)
                return
            except Exception as exc:  # noqa: BLE001 - 读取失败时不盲目删除
                if task.stop_requested():
                    break
                raw = str(exc).strip() or "读取账号域名失败"
                kind, retryable = gateway.classify_error(raw)
                for index, _zone, _zone_id in rows:
                    task.mark_error(
                        index,
                        f"读取账号域名失败: {raw}",
                        kind,
                        retryable,
                    )
                continue

            fresh_zones: dict[str, dict[str, Any]] = {
                str(zone.get("id") or ""): zone
                for zone in zones
                if isinstance(zone, dict) and str(zone.get("id") or "")
            }
            workers = max(1, min(task.workers, len(rows)))
            try:
                with ThreadPoolExecutor(
                    max_workers=workers, thread_name_prefix="zone-removal"
                ) as executor:
                    futures = [
                        executor.submit(
                            _delete_one, task, client, fresh_zones, index, zone_id
                        )
                        for index, _zone, zone_id in rows
                    ]
                    for future in as_completed(futures):
                        future.result()
            except KeyboardInterrupt:
                task.request_cancel()
                task.finish(cancelled=True)
                _write_audit(task)
                return

            indices = [index for index, _zone, _zone_id in rows]
            if task.any_removed(indices):
                zones_service.invalidate(name)
    except Exception as exc:  # noqa: BLE001 - 编排异常转为任务级错误
        task.finish(fatal_error=f"批量移除执行异常: {exc}")
        _write_audit(task)
        return

    task.set_current_account("")
    task.finish(cancelled=task.stop_requested())
    _write_audit(task)


def run_moved_removal_task(
    task: MovedRemovalTask,
    accounts: list[dict[str, Any]],
    proxy_pool: Any = None,
    mode: str = "scan",
) -> None:
    """执行扫描或删除/重试轮次；供任务管理器的线程池调用。"""
    if mode == "scan":
        _run_scan(task, accounts, proxy_pool)
    else:
        _run_deletion(task, accounts, proxy_pool)
