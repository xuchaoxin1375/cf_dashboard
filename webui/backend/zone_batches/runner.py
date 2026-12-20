# -*- coding: utf-8 -*-
"""批量建域任务执行器：预检、并发创建、限流日志映射与收尾。"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Optional

from .. import db
from . import gateway
from .task import ZoneBatchTask

_RETRY_RE = re.compile(
    r"^\[RETRY\]\s+(?P<method>[A-Z]+)\s+(?P<endpoint>\S+)\s+"
    r"(?P<label>.+?)(?:\s+(?P<status>\d{3}))?，\s*"
    r"(?P<delay>\d+(?:\.\d+)?)s\s*后重试\s*\((?P<attempt>\d+)/(?P<total>\d+)\)"
)


def parse_retry_log(text: str) -> Optional[dict[str, Any]]:
    """解析遗留引擎的 [RETRY] 日志；不匹配时返回 None。"""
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


def _handle_engine_log(task: ZoneBatchTask, text: str) -> None:
    parsed = parse_retry_log(text)
    if not parsed:
        return
    task.note_retry(
        task.current_item_index(),
        kind=str(parsed["kind"]),
        delay=float(parsed["delay"]),
        attempt=int(parsed["attempt"]),
        max_attempts=int(parsed["max_attempts"]),
    )


def _create_one(
    task: ZoneBatchTask,
    client: gateway.ZoneAccountClient,
    index: int,
    domain: str,
) -> None:
    """在工作线程中创建单个域名；所有异常都在此收敛为逐项状态。"""
    if task.stop_requested():
        return
    if not task.mark_in_flight(index):
        return
    task.bind_current(index)
    try:
        response = client.create_zone(domain)
        result = response.get("result") if isinstance(response, dict) else {}
        zone = result if isinstance(result, dict) else {}
        task.mark_created(index, gateway.zone_payload(zone))
    except KeyboardInterrupt:
        task.mark_cancelled(index, "已取消：请求未完成")
    except Exception as exc:  # noqa: BLE001 - 单项失败不中断整批
        if task.stop_requested():
            task.mark_cancelled(index, "已取消：请求未完成")
        else:
            raw = str(exc).strip() or "创建失败"
            error_kind, retryable = gateway.classify_error(raw)
            if error_kind == "cancelled":
                task.mark_cancelled(index, "已取消：请求未完成")
            else:
                task.mark_error(index, raw, error_kind, retryable)
    finally:
        task.bind_current(None)


def _write_audit(summary: dict[str, Any]) -> None:
    try:
        db.audit(
            "execute",
            account=str(summary.get("account") or ""),
            detail=(
                f"create_zones batch={summary.get('batch_id')} "
                f"run={summary.get('run_seq')} "
                f"created={summary.get('created', 0)} "
                f"skipped={summary.get('skipped', 0)} "
                f"failed={summary.get('failed', 0)} "
                f"cancelled={summary.get('cancelled', 0)}"
            ),
        )
    except Exception:  # noqa: BLE001 - 审计失败不影响任务结果
        pass


def run_zone_batch_task(
    task: ZoneBatchTask,
    account: dict[str, Any],
    proxy_pool: Any = None,
    mode: str = "start",
) -> None:
    """执行一轮批量建域任务；供任务管理器的线程池调用。"""
    task.start_run(mode)
    if task.stop_requested():
        _write_audit(task.finish(cancelled=True))
        return

    try:
        params = task.params
        client = gateway.create_zone_client(
            account,
            workers=int(params["workers"]),
            interval=float(params["interval"]),
            max_retries=int(params["max_retries"]),
            proxy_pool=proxy_pool,
            stop_event=task.stop_event,
        )
    except Exception as exc:  # noqa: BLE001 - 构造客户端失败转任务级错误
        _write_audit(task.finish(fatal_error=f"构建账号客户端失败: {exc}"))
        return

    try:
        client.set_log_listener(lambda text: _handle_engine_log(task, text))
    except Exception:  # noqa: BLE001 - 监听日志失败不影响主流程
        pass

    # 预检：读取账号已有域名，失败时不写入任何 zone。
    task.append_event("info", "正在读取账号已有域名，预判已存在项…")
    try:
        existing_zones = client.list_zones()
    except KeyboardInterrupt:
        _write_audit(task.finish(cancelled=True))
        return
    except Exception as exc:  # noqa: BLE001 - 读取失败不做任何写入
        _write_audit(task.finish(fatal_error=f"读取账号域名失败: {exc}"))
        return

    existing: dict[str, dict[str, Any]] = {}
    for zone in existing_zones or []:
        if not isinstance(zone, dict):
            continue
        name = str(zone.get("name") or "").strip().lower()
        if name:
            existing[name] = zone

    targets = task.apply_existing(existing, task.skip_existing, gateway.zone_payload)
    if task.stop_requested():
        _write_audit(task.finish(cancelled=True))
        return
    if not targets:
        _write_audit(task.finish())
        return

    task.begin_create_phase(len(targets))
    workers = max(1, min(20, int(task.params["workers"])))
    try:
        with ThreadPoolExecutor(
            max_workers=workers, thread_name_prefix="zone-batch"
        ) as executor:
            futures = [
                executor.submit(_create_one, task, client, index, domain)
                for index, domain in targets
            ]
            for future in as_completed(futures):
                future.result()
    except Exception as exc:  # noqa: BLE001 - 编排层异常转任务级错误
        _write_audit(task.finish(fatal_error=f"批量建域执行异常: {exc}"))
        return

    _write_audit(task.finish(cancelled=task.stop_requested()))
