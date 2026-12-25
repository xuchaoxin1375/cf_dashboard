# -*- coding: utf-8 -*-
"""跨账号批量查找：清单解析、按域名汇总、取消、继续与进度快照。

规则与契约见 ``webui/CROSS_ACCOUNT_FIND_DESIGN.md`` 与 ``webui/API_CONTRACT.md``。
"""

from __future__ import annotations

import csv
import io
import itertools
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from threading import Event, Lock
from typing import Any, Callable, Optional

from pydantic import BaseModel

from .. import engine_adapter
from ..errors import InvalidInputError
from .find import (
    MAX_ERROR_CHARS,
    MAX_EVENTS,
    FindScanErrorRow,
    FindScanResultRow,
    normalize_domain,
    utc_now,
)

MAX_FIND_DOMAINS = 200
MAX_TEXT_BYTES = 2 * 1024 * 1024
DETAIL_LIMIT = 200
MAX_RAW_CHARS = 200
MAX_SCANS = 20

ACTIVE_STATUSES = {"pending", "running", "cancelling"}
TERMINAL_STATUSES = {"done", "partial", "failed", "cancelled"}
DOMAIN_TERMINAL_STATUSES = {"done", "partial", "failed", "cancelled"}


class FindDomainsInvalidItem(BaseModel):
    line: int
    raw: str
    reason: str


class FindDomainsPreviewResponse(BaseModel):
    domains_total: int
    duplicate_total: int
    invalid_total: int
    invalid_items: list[FindDomainsInvalidItem]
    preview_domains: list[str]


class FindBatchScanRequest(BaseModel):
    text: str = ""
    speed: str = "eco"
    max_retries: int = 5
    stop_on_first: bool = True


class FindBatchParams(BaseModel):
    speed: str
    account_workers: int
    request_interval: float
    max_retries: int


class FindBatchInFlight(BaseModel):
    domain: str
    account: str


class FindBatchEvent(BaseModel):
    ts: str
    level: str
    account: str = ""
    domain: str = ""
    message: str


class FindBatchDomainSnapshot(BaseModel):
    index: int
    domain: str
    status: str
    stopped_early: bool
    stop_reason: str
    total: int
    checked: int
    unchecked: int
    hits: int
    misses: int
    failed: int
    results: list[FindScanResultRow]
    errors: list[FindScanErrorRow]
    missed_accounts: list[str]
    unchecked_accounts: list[str]
    in_flight: list[str]
    started_at: str
    finished_at: str
    elapsed_ms: int
    complete: bool


class FindBatchSnapshot(BaseModel):
    scan_id: str
    status: str
    stop_on_first: bool
    stopped_early: bool
    stop_reason: str
    domains_total: int
    domains_completed: int
    accounts_total: int
    total: int
    checked: int
    unchecked: int
    hits: int
    misses: int
    failed: int
    domains: list[FindBatchDomainSnapshot]
    events: list[FindBatchEvent]
    in_flight: list[FindBatchInFlight]
    duplicate_total: int
    invalid_total: int
    params: FindBatchParams
    can_cancel: bool
    can_continue: bool
    started_at: str
    finished_at: str
    elapsed_ms: int
    complete: bool


def _truncate_raw(value: str) -> str:
    text = str(value or "").strip()
    return text if len(text) <= MAX_RAW_CHARS else text[:MAX_RAW_CHARS] + "…"


def _detect_csv_header(text: str) -> tuple[list[str], int]:
    """返回首个非空 CSV 记录与逻辑行号；非 CSV 或解析失败时返回空表头。"""
    try:
        reader = csv.reader(io.StringIO(text))
        for row_num, row in enumerate(reader, start=1):
            if not any(str(cell).strip() for cell in row):
                continue
            return [str(cell).strip() for cell in row], row_num
    except csv.Error:
        return [], 0
    return [], 0


def parse_domain_list_text(text: str) -> dict[str, Any]:
    """解析跨账号查找域名清单，返回规范化域名与重复/无效统计。"""
    raw_text = str(text or "")
    if raw_text.startswith("\ufeff"):
        raw_text = raw_text[1:]
    normalized_text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized_text.strip():
        raise InvalidInputError("请提供域名清单")
    if len(normalized_text.encode("utf-8")) > MAX_TEXT_BYTES:
        raise InvalidInputError("清单内容过大（上限 2MB）")

    domains: list[str] = []
    seen: set[str] = set()
    duplicate_total = 0
    invalid_total = 0
    invalid_items: list[dict[str, Any]] = []

    def record_invalid(line_no: int, raw: str, reason: str) -> None:
        nonlocal invalid_total
        invalid_total += 1
        if len(invalid_items) < DETAIL_LIMIT:
            invalid_items.append(
                {
                    "line": line_no,
                    "raw": _truncate_raw(raw),
                    "reason": reason,
                }
            )

    def add_domain(line_no: int, raw: str, value: str) -> None:
        nonlocal duplicate_total
        domain = normalize_domain(value)
        if not domain:
            reason = "缺少域名" if not str(value or "").strip() else "域名格式无效"
            record_invalid(line_no, raw, reason)
            return
        if domain in seen:
            duplicate_total += 1
            return
        if len(domains) >= MAX_FIND_DOMAINS:
            raise InvalidInputError(
                f"域名数量超出上限（最多 {MAX_FIND_DOMAINS} 个）"
            )
        seen.add(domain)
        domains.append(domain)

    header, header_row_num = _detect_csv_header(normalized_text)
    lowered_header = [cell.lower() for cell in header]
    domain_index = -1
    if header:
        for column in ("domain", "zone"):
            if column in lowered_header:
                domain_index = lowered_header.index(column)
                break
    if domain_index >= 0:
        try:
            reader = csv.reader(io.StringIO(normalized_text))
            for row_num, row in enumerate(reader, start=1):
                if row_num <= header_row_num:
                    continue
                if not any(str(cell).strip() for cell in row):
                    continue
                raw_row = ",".join(str(cell) for cell in row)
                value = row[domain_index] if domain_index < len(row) else ""
                add_domain(row_num, raw_row, value)
        except csv.Error as exc:
            raise InvalidInputError(f"清单 CSV 格式无效: {exc}") from exc
    else:
        for line_no, raw_line in enumerate(normalized_text.split("\n"), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            add_domain(line_no, line, line)

    return {
        "domains": domains,
        "domains_total": len(domains),
        "duplicate_total": duplicate_total,
        "invalid_total": invalid_total,
        "invalid_items": invalid_items,
    }


def preview_payload(parsed: dict[str, Any]) -> dict[str, Any]:
    """把解析结果转为 FindDomainsPreviewResponse 可直接校验的字典。"""
    return {
        "domains_total": int(parsed.get("domains_total") or 0),
        "duplicate_total": int(parsed.get("duplicate_total") or 0),
        "invalid_total": int(parsed.get("invalid_total") or 0),
        "invalid_items": list(parsed.get("invalid_items") or [])[:DETAIL_LIMIT],
        "preview_domains": list(parsed.get("domains") or [])[:DETAIL_LIMIT],
    }


def _display_account_name(account: dict[str, Any]) -> str:
    return str(account.get("name") or account.get("email") or "unknown")


def _int_value(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _float_value(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class AccountZoneSession:
    """单个账号的查询会话：复用同一 updater/限速器，按调用方串行使用。"""

    def __init__(
        self,
        account: dict[str, Any],
        *,
        request_interval: float,
        max_retries: int,
        proxy_pool: Any = None,
        stop_event: Optional[Event] = None,
    ) -> None:
        self._stop_event = stop_event or Event()
        self._updater = engine_adapter.build_updater(
            account,
            interval=request_interval,
            max_retries=max_retries,
            proxy_pool=proxy_pool,
            stop_event=self._stop_event,
        )

    def query(self, domain: str) -> dict[str, Any]:
        started = time.monotonic()
        try:
            zone = self._updater.get_zone_by_name(domain)
            elapsed_ms = int((time.monotonic() - started) * 1000)
            if zone:
                return {
                    "kind": "hit",
                    "zone": zone.get("name") or domain,
                    "zone_id": zone.get("id") or "",
                    "status": zone.get("status") or "",
                    "elapsed_ms": elapsed_ms,
                    "nameservers": [
                        str(item)
                        for item in (zone.get("name_servers") or [])
                        if str(item).strip()
                    ],
                }
            return {"kind": "miss", "elapsed_ms": elapsed_ms}
        except KeyboardInterrupt:
            return {
                "kind": "cancelled",
                "elapsed_ms": int((time.monotonic() - started) * 1000),
            }
        except Exception as exc:  # noqa: BLE001 - 单账号失败不中断批量扫描
            return {
                "kind": "error",
                "error": str(exc)[:MAX_ERROR_CHARS] or "未知错误",
                "elapsed_ms": int((time.monotonic() - started) * 1000),
            }


@dataclass
class _DomainState:
    index: int
    domain: str
    status: str = "pending"
    checked: int = 0
    hits: int = 0
    misses: int = 0
    failed: int = 0
    results: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    missed_accounts: list[str] = field(default_factory=list)
    in_flight: list[str] = field(default_factory=list)
    stopped_early: bool = False
    stop_reason: str = ""
    started_at: str = ""
    finished_at: str = ""
    started_mono: float = 0.0
    finished_mono: float = 0.0


class FindBatchScan:
    """一次跨账号批量查找任务的可轮询状态机。"""

    def __init__(
        self,
        id: str,
        domains: list[str],
        account_names: list[str],
        stop_on_first: bool = True,
        speed: Optional[dict[str, Any]] = None,
        duplicate_total: int = 0,
        invalid_total: int = 0,
    ) -> None:
        self.id = id
        self.domains = list(domains)
        self.account_names = list(account_names)
        self.stop_on_first = bool(stop_on_first)
        self.speed = dict(speed or {})
        self.duplicate_total = int(duplicate_total)
        self.invalid_total = int(invalid_total)
        self.status = "pending"
        self.events: list[dict[str, Any]] = []
        self.started_at = ""
        self.finished_at = ""
        self._started_mono = 0.0
        self._finished_mono = 0.0
        self._stop_event = Event()
        self._lock = Lock()
        self._domains = [
            _DomainState(index=index, domain=domain)
            for index, domain in enumerate(self.domains)
        ]
        self._start_note = ""

    @property
    def total(self) -> int:
        return len(self._domains) * len(self.account_names)

    def _event_unlocked(
        self,
        level: str,
        message: str,
        *,
        account: str = "",
        domain: str = "",
    ) -> None:
        self.events.append(
            {
                "ts": utc_now(),
                "level": level,
                "account": account,
                "domain": domain,
                "message": message,
            }
        )
        if len(self.events) > MAX_EVENTS:
            del self.events[: len(self.events) - MAX_EVENTS]

    @staticmethod
    def _checked_names_unlocked(state: _DomainState) -> set[str]:
        names = {str(row.get("account") or "") for row in state.results}
        names.update(state.missed_accounts)
        names.update(str(row.get("account") or "") for row in state.errors)
        return names

    def _unchecked_accounts_unlocked(self, state: _DomainState) -> list[str]:
        checked = self._checked_names_unlocked(state)
        return [name for name in self.account_names if name not in checked]

    def _is_checked_unlocked(self, state: _DomainState, account: str) -> bool:
        return account in self._checked_names_unlocked(state)

    def unchecked_accounts(self, index: int) -> list[str]:
        """线程安全地读取某域名未检查账号列表（测试与继续任务使用）。"""
        with self._lock:
            return self._unchecked_accounts_unlocked(self._domains[index])

    def start(self) -> None:
        """进入运行态并写开始事件；启动前已取消则保持取消态。"""
        with self._lock:
            self.status = "cancelling" if self._stop_event.is_set() else "running"
            self.started_at = utc_now()
            self._started_mono = time.monotonic()
            self.finished_at = ""
            self._finished_mono = 0.0
            mode = "找到第一个就停止" if self.stop_on_first else "扫描全部账号"
            message = (
                self._start_note
                or f"开始查找 {len(self._domains)} 个域名 × {len(self.account_names)} 个账号（{mode}）"
            )
            self._start_note = ""
            self._event_unlocked("info", message)

    def can_schedule(self, index: int, account: str) -> bool:
        """是否仍可为该域名派发该账号查询。"""
        with self._lock:
            if self.status != "running" or self._stop_event.is_set():
                return False
            state = self._domains[index]
            if state.status in DOMAIN_TERMINAL_STATUSES:
                return False
            if account not in self.account_names:
                return False
            return not self._is_checked_unlocked(state, account)

    def begin_query(self, index: int, account: str) -> bool:
        """在真正发起请求前标记域名运行态与账号 in-flight。"""
        with self._lock:
            if self.status != "running" or self._stop_event.is_set():
                return False
            state = self._domains[index]
            if state.status in DOMAIN_TERMINAL_STATUSES:
                return False
            if self._is_checked_unlocked(state, account):
                return False
            if state.status == "pending":
                state.status = "running"
                state.started_at = utc_now()
                state.started_mono = time.monotonic()
                state.finished_at = ""
                state.finished_mono = 0.0
            if account not in state.in_flight:
                state.in_flight.append(account)
            return True

    def _finalize_domain_unlocked(
        self,
        state: _DomainState,
        *,
        cancelled: bool = False,
        stopped_early: bool = False,
        emit_event: bool = True,
    ) -> None:
        if state.status in DOMAIN_TERMINAL_STATUSES:
            return
        total_accounts = len(self.account_names)
        if cancelled:
            state.status = "cancelled"
            state.stopped_early = False
            state.stop_reason = "cancelled"
        elif stopped_early and state.hits > 0:
            state.status = "done"
            state.stopped_early = True
            state.stop_reason = "first_hit"
        else:
            state.stopped_early = False
            state.stop_reason = ""
            if total_accounts > 0 and state.failed >= total_accounts:
                state.status = "failed"
            elif state.failed > 0:
                state.status = "partial"
            else:
                state.status = "done"
        state.finished_at = utc_now()
        state.finished_mono = time.monotonic()
        state.in_flight.clear()
        if not emit_event:
            return

        unchecked = max(0, total_accounts - state.checked)
        if state.status == "cancelled":
            level = "warning"
            message = (
                f"已取消：已检查 {state.checked}/{total_accounts} 个账号，"
                f"{unchecked} 个未检查"
            )
        elif state.stopped_early:
            level = "success"
            message = (
                f"命中即停：已检查 {state.checked}/{total_accounts} 个账号，"
                f"{state.hits} 个命中，{unchecked} 个未检查"
            )
        elif state.status == "failed":
            level = "error"
            message = f"检查失败：{state.checked}/{total_accounts} 个账号均未能读取"
        elif state.status == "partial":
            level = "warning"
            message = (
                f"部分完成：{state.checked}/{total_accounts} 个账号，"
                f"命中 {state.hits}、未找到 {state.misses}、失败 {state.failed}"
            )
        elif state.hits > 0:
            level = "success"
            message = (
                f"检查完成：命中 {state.hits} 个账号，"
                f"已检查 {state.checked}/{total_accounts}"
            )
        elif unchecked > 0:
            level = "info"
            message = (
                f"未找到：已检查 {state.checked}/{total_accounts} 个账号，"
                f"{unchecked} 个未检查"
            )
        else:
            level = "info"
            message = f"未找到：已检查 {state.checked}/{total_accounts} 个账号"
        self._event_unlocked(level, message, domain=state.domain)

    def record_result(
        self, index: int, account: str, result: dict[str, Any]
    ) -> None:
        """并入单个 (域名, 账号) 查询结果；迟到或重复结果忽略。"""
        with self._lock:
            if self.status not in {"running", "cancelling"}:
                return
            state = self._domains[index]
            if account in state.in_flight:
                state.in_flight.remove(account)
            if state.status in DOMAIN_TERMINAL_STATUSES:
                return
            if self._is_checked_unlocked(state, account):
                return
            kind = str(result.get("kind") or "error")
            if kind == "cancelled":
                return
            state.checked += 1
            elapsed_ms = max(0, _int_value(result.get("elapsed_ms"), 0))
            if kind == "hit":
                row = {
                    "account": account,
                    "zone": str(result.get("zone") or state.domain),
                    "zone_id": str(result.get("zone_id") or ""),
                    "status": str(result.get("status") or ""),
                    "elapsed_ms": elapsed_ms,
                    "nameservers": [
                        str(item)
                        for item in (result.get("nameservers") or [])
                        if str(item).strip()
                    ],
                }
                state.results.append(row)
                state.hits += 1
                self._event_unlocked(
                    "success",
                    f"找到 {row['zone']}（{row['status'] or '状态未知'}）",
                    account=account,
                    domain=state.domain,
                )
                if (
                    self.stop_on_first
                    and self.status == "running"
                    and not self._stop_event.is_set()
                    and state.checked < len(self.account_names)
                ):
                    self._finalize_domain_unlocked(state, stopped_early=True)
                    return
            elif kind == "miss":
                state.misses += 1
                state.missed_accounts.append(account)
            else:
                error = str(result.get("error") or "未知错误")[:MAX_ERROR_CHARS]
                state.failed += 1
                state.errors.append(
                    {
                        "account": account,
                        "error": error,
                        "elapsed_ms": elapsed_ms,
                    }
                )
                self._event_unlocked(
                    "error",
                    f"读取失败：{error}",
                    account=account,
                    domain=state.domain,
                )
            if state.checked >= len(self.account_names):
                self._finalize_domain_unlocked(state)

    def cancel(self) -> bool:
        """请求取消；已结束返回 False，取消中重复调用幂等。"""
        with self._lock:
            if self.status not in ACTIVE_STATUSES:
                return False
            already = self.status == "cancelling"
            self.status = "cancelling"
            self._stop_event.set()
            if not already:
                self._event_unlocked(
                    "warning", "已请求取消查找，等待正在执行的查询返回"
                )
            return True

    def begin_continuation(
        self,
        configured_accounts: Optional[set[str]] = None,
        note: str = "",
    ) -> bool:
        """把终态且存在未检查账号的域名重新打开为待运行态。

        Raises:
            ValueError: 状态不允许或没有可继续的域名/账号配置。
        """
        with self._lock:
            if self.status not in TERMINAL_STATUSES:
                raise ValueError("扫描仍在进行，不能继续")
            any_unchecked = False
            targets: list[_DomainState] = []
            for state in self._domains:
                unchecked = self._unchecked_accounts_unlocked(state)
                if not unchecked:
                    continue
                any_unchecked = True
                if configured_accounts is not None and not any(
                    name in configured_accounts for name in unchecked
                ):
                    continue
                targets.append(state)
            if not any_unchecked:
                raise ValueError("没有未检查的账号")
            if not targets:
                raise ValueError("未找到可继续的账号配置")
            self.status = "pending"
            self.stop_on_first = False
            self.finished_at = ""
            self._finished_mono = 0.0
            self._stop_event = Event()
            for state in targets:
                state.status = "pending"
                state.stopped_early = False
                state.stop_reason = ""
                state.started_at = ""
                state.finished_at = ""
                state.started_mono = 0.0
                state.finished_mono = 0.0
                state.in_flight.clear()
            self._start_note = note or f"继续查找剩余 {len(targets)} 个域名"
            return True

    def finish(self, cancelled: bool = False) -> None:
        """收敛终态并写入汇总事件；重复调用忽略。"""
        with self._lock:
            if self.status in TERMINAL_STATUSES:
                return
            if cancelled:
                for state in self._domains:
                    if state.status in DOMAIN_TERMINAL_STATUSES:
                        continue
                    self._finalize_domain_unlocked(
                        state,
                        cancelled=True,
                        emit_event=bool(state.started_at),
                    )
                self.status = "cancelled"
            else:
                for state in self._domains:
                    if state.status not in DOMAIN_TERMINAL_STATUSES:
                        self._finalize_domain_unlocked(state)
                total = self.total
                failed = sum(state.failed for state in self._domains)
                if total > 0 and failed >= total:
                    self.status = "failed"
                elif failed > 0:
                    self.status = "partial"
                else:
                    self.status = "done"

            self.finished_at = utc_now()
            self._finished_mono = time.monotonic()
            total = self.total
            checked = sum(state.checked for state in self._domains)
            unchecked = max(0, total - checked)
            hits = sum(state.hits for state in self._domains)
            misses = sum(state.misses for state in self._domains)
            failed = sum(state.failed for state in self._domains)
            hit_domains = sum(1 for state in self._domains if state.hits > 0)
            completed = sum(
                1
                for state in self._domains
                if state.status in DOMAIN_TERMINAL_STATUSES
            )
            if self.status == "cancelled":
                level = "warning"
                summary = (
                    f"查找已取消：完成 {completed}/{len(self._domains)} 个域名，"
                    f"已检查 {checked}/{total} 项，命中 {hits}、未找到 {misses}、"
                    f"失败 {failed}、未检查 {unchecked}"
                )
            elif self.status == "failed":
                level = "error"
                summary = (
                    f"查找失败：{len(self._domains)} 个域名的 {failed} 项检查均未成功读取"
                )
            elif self.status == "partial":
                level = "warning"
                summary = (
                    f"查找结束（部分失败）：{len(self._domains)} 个域名，"
                    f"命中 {hit_domains} 个域名（{hits} 个账号），未找到 {misses}，"
                    f"失败 {failed}，未检查 {unchecked}"
                )
            else:
                level = "success"
                summary = (
                    f"查找结束：{len(self._domains)} 个域名，"
                    f"命中 {hit_domains} 个域名（{hits} 个账号），未找到 {misses}，"
                    f"未检查 {unchecked}"
                )
            self._event_unlocked(level, summary)

    @property
    def complete(self) -> bool:
        with self._lock:
            return self._complete_unlocked()

    def _complete_unlocked(self) -> bool:
        total = self.total
        if total <= 0:
            return False
        checked = sum(state.checked for state in self._domains)
        stopped = any(state.stopped_early for state in self._domains)
        return (
            checked >= total
            and not stopped
            and self.status in {"done", "partial", "failed"}
        )

    def snapshot(self) -> dict[str, Any]:
        """线程安全快照，供 HTTP 轮询读取。"""
        with self._lock:
            now = time.monotonic()
            effective_status = self.status
            if effective_status == "running" and self._stop_event.is_set():
                effective_status = "cancelling"
            total_accounts = len(self.account_names)
            domain_rows: list[dict[str, Any]] = []
            for state in self._domains:
                unchecked_accounts = self._unchecked_accounts_unlocked(state)
                if state.finished_mono and state.started_mono:
                    elapsed_ms = int(
                        (state.finished_mono - state.started_mono) * 1000
                    )
                elif state.started_mono:
                    elapsed_ms = int(
                        (max(now, state.started_mono) - state.started_mono)
                        * 1000
                    )
                else:
                    elapsed_ms = 0
                complete = (
                    total_accounts > 0
                    and state.checked >= total_accounts
                    and not state.stopped_early
                    and state.status in {"done", "partial", "failed"}
                )
                stop_reason = (
                    "cancelled"
                    if state.status == "cancelled"
                    else ("first_hit" if state.stopped_early else "")
                )
                domain_rows.append(
                    {
                        "index": state.index,
                        "domain": state.domain,
                        "status": state.status,
                        "stopped_early": state.stopped_early,
                        "stop_reason": stop_reason,
                        "total": total_accounts,
                        "checked": state.checked,
                        "unchecked": max(0, total_accounts - state.checked),
                        "hits": state.hits,
                        "misses": state.misses,
                        "failed": state.failed,
                        "results": [dict(row) for row in state.results],
                        "errors": [dict(row) for row in state.errors],
                        "missed_accounts": list(state.missed_accounts),
                        "unchecked_accounts": unchecked_accounts,
                        "in_flight": list(state.in_flight),
                        "started_at": state.started_at,
                        "finished_at": state.finished_at,
                        "elapsed_ms": elapsed_ms,
                        "complete": complete,
                    }
                )

            total = self.total
            checked = sum(state.checked for state in self._domains)
            hits = sum(state.hits for state in self._domains)
            misses = sum(state.misses for state in self._domains)
            failed = sum(state.failed for state in self._domains)
            unchecked = max(0, total - checked)
            stopped_early = any(state.stopped_early for state in self._domains)
            stop_reason = (
                "cancelled"
                if effective_status == "cancelled"
                else ("first_hit" if stopped_early else "")
            )
            in_flight = [
                {"domain": state.domain, "account": account}
                for state in self._domains
                for account in state.in_flight
            ]
            if self._finished_mono and self._started_mono:
                elapsed_ms = int(
                    (self._finished_mono - self._started_mono) * 1000
                )
            elif self._started_mono:
                elapsed_ms = int(
                    (max(now, self._started_mono) - self._started_mono) * 1000
                )
            else:
                elapsed_ms = 0
            complete = (
                total > 0
                and checked >= total
                and not stopped_early
                and effective_status in {"done", "partial", "failed"}
            )
            params = {
                "speed": str(self.speed.get("speed") or "eco"),
                "account_workers": max(
                    1, min(20, _int_value(self.speed.get("account_workers"), 3))
                ),
                "request_interval": max(
                    0.0, _float_value(self.speed.get("request_interval"), 0.0)
                ),
                "max_retries": max(
                    0, min(20, _int_value(self.speed.get("max_retries"), 5))
                ),
            }
            return {
                "scan_id": self.id,
                "status": effective_status,
                "stop_on_first": self.stop_on_first,
                "stopped_early": stopped_early,
                "stop_reason": stop_reason,
                "domains_total": len(self._domains),
                "domains_completed": sum(
                    1
                    for row in domain_rows
                    if row["status"] in DOMAIN_TERMINAL_STATUSES
                ),
                "accounts_total": total_accounts,
                "total": total,
                "checked": checked,
                "unchecked": unchecked,
                "hits": hits,
                "misses": misses,
                "failed": failed,
                "domains": domain_rows,
                "events": [dict(row) for row in self.events[-MAX_EVENTS:]],
                "in_flight": in_flight,
                "duplicate_total": self.duplicate_total,
                "invalid_total": self.invalid_total,
                "params": params,
                "can_cancel": effective_status in {"pending", "running"},
                "can_continue": (
                    effective_status in TERMINAL_STATUSES and unchecked > 0
                ),
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "elapsed_ms": elapsed_ms,
                "complete": complete,
            }


QuerySessionFactory = Callable[..., Any]


def _safe_error_text(exc: BaseException) -> str:
    return (str(exc)[:MAX_ERROR_CHARS] or "未知错误")


def _run_account_query(
    scan: FindBatchScan,
    stop_event: Event,
    index: int,
    domain: str,
    account_name: str,
    session: Any,
    session_error: str,
    account_lock: Lock,
) -> None:
    """执行单个 (域名, 账号) 查询；同账号查询通过 account_lock 串行。"""
    if stop_event.is_set():
        return
    acquired = False
    while not acquired:
        if stop_event.is_set():
            return
        acquired = account_lock.acquire(timeout=0.05)
    try:
        if not scan.begin_query(index, account_name):
            return
        started = time.monotonic()
        if session is None:
            result = {
                "kind": "error",
                "error": session_error or "账号客户端初始化失败",
                "elapsed_ms": 0,
            }
        else:
            try:
                result = session.query(domain)
            except KeyboardInterrupt:
                result = {
                    "kind": "cancelled",
                    "elapsed_ms": int((time.monotonic() - started) * 1000),
                }
            except Exception as exc:  # noqa: BLE001 - 单账号查询失败不中断任务
                result = {
                    "kind": "error",
                    "error": _safe_error_text(exc),
                    "elapsed_ms": int((time.monotonic() - started) * 1000),
                }
        if not isinstance(result, dict):
            result = {
                "kind": "error",
                "error": "查询返回格式无效",
                "elapsed_ms": int((time.monotonic() - started) * 1000),
            }
        else:
            result = dict(result)
        result["account"] = account_name
        scan.record_result(index, account_name, result)
    finally:
        account_lock.release()


def run_find_batch_scan(
    scan: FindBatchScan,
    accounts: list[dict[str, Any]],
    speed: dict[str, Any],
    proxy_pool: Any = None,
    session_factory: QuerySessionFactory = AccountZoneSession,
) -> None:
    """线程入口：按域名/账号队列调度查询，复用账号会话与限速器。"""
    scan.start()
    stop_event = scan._stop_event
    if stop_event.is_set():
        scan.finish(cancelled=True)
        return

    request_interval = max(0.0, _float_value(speed.get("request_interval"), 0.0))
    max_retries = max(0, min(20, _int_value(speed.get("max_retries"), 5)))
    requested_workers = max(
        1, min(20, _int_value(speed.get("account_workers"), 3))
    )
    by_name: dict[str, dict[str, Any]] = {}
    for account in accounts:
        by_name[_display_account_name(account)] = account

    with scan._lock:
        pending: list[tuple[int, str]] = []
        for state in scan._domains:
            if state.status != "pending":
                continue
            for name in scan._unchecked_accounts_unlocked(state):
                if name in by_name:
                    pending.append((state.index, name))

    if not pending:
        scan.finish(cancelled=stop_event.is_set())
        return

    participating_names = {
        name for _, name in pending if name in by_name
    }
    ordered_names = [
        name for name in scan.account_names if name in participating_names
    ]
    sessions: dict[str, Any] = {}
    session_errors: dict[str, str] = {}
    for name in ordered_names:
        if stop_event.is_set():
            break
        try:
            sessions[name] = session_factory(
                by_name[name],
                request_interval=request_interval,
                max_retries=max_retries,
                proxy_pool=proxy_pool,
                stop_event=stop_event,
            )
        except Exception as exc:  # noqa: BLE001 - 账号会话初始化失败按该项失败记录
            session_errors[name] = _safe_error_text(exc)
    locks = {name: Lock() for name in ordered_names}

    if stop_event.is_set():
        scan.finish(cancelled=True)
        return

    worker_count = max(
        1, min(requested_workers, len(scan.account_names) or 1, len(pending))
    )
    executor = ThreadPoolExecutor(max_workers=worker_count)
    pending_queue = deque(pending)
    active: dict[Future[None], tuple[int, str]] = {}

    def submit_more() -> None:
        while (
            len(active) < worker_count
            and pending_queue
            and not stop_event.is_set()
        ):
            index, name = pending_queue.popleft()
            if not scan.can_schedule(index, name):
                continue
            future = executor.submit(
                _run_account_query,
                scan,
                stop_event,
                index,
                scan.domains[index],
                name,
                sessions.get(name),
                session_errors.get(name, ""),
                locks[name],
            )
            active[future] = (index, name)

    try:
        submit_more()
        while active:
            if stop_event.is_set():
                break
            done, _ = wait(
                list(active.keys()),
                timeout=0.5,
                return_when=FIRST_COMPLETED,
            )
            for future in done:
                active.pop(future, None)
                try:
                    future.result()
                except Exception:  # noqa: BLE001 - 任务级失败不因单 worker 异常丢失
                    pass
            submit_more()
    finally:
        cancelled = stop_event.is_set() or scan.status == "cancelling"
        if cancelled:
            for future in list(active):
                future.cancel()
        executor.shutdown(wait=not cancelled, cancel_futures=True)
        scan.finish(cancelled=cancelled)


class FindBatchManager:
    """内存中的批量查找任务注册表：限制并发、保留最近终态任务。"""

    def __init__(
        self,
        max_parallel_scans: int = 2,
        session_factory: QuerySessionFactory = AccountZoneSession,
    ) -> None:
        self._pool = ThreadPoolExecutor(
            max_workers=max(1, int(max_parallel_scans))
        )
        self._scans: dict[str, FindBatchScan] = {}
        self._lock = Lock()
        self._counter = itertools.count(1)
        self._session_factory = session_factory

    def start(
        self,
        domains: list[str],
        accounts: list[dict[str, Any]],
        speed: dict[str, Any],
        proxy_pool: Any = None,
        stop_on_first: bool = True,
        duplicate_total: int = 0,
        invalid_total: int = 0,
    ) -> FindBatchScan:
        """创建批量查找任务并立即返回快照对象。"""
        domain_list = [
            str(item).strip() for item in domains if str(item).strip()
        ]
        if not domain_list:
            raise ValueError("没有可查找的域名")
        if len(domain_list) > MAX_FIND_DOMAINS:
            raise ValueError(
                f"域名数量超出上限（最多 {MAX_FIND_DOMAINS} 个）"
            )
        if not accounts:
            raise ValueError("当前没有可用账号")
        scan_id = f"fb-{next(self._counter):04d}"
        names = [_display_account_name(account) for account in accounts]
        scan = FindBatchScan(
            id=scan_id,
            domains=domain_list,
            account_names=names,
            stop_on_first=stop_on_first,
            speed=dict(speed or {}),
            duplicate_total=duplicate_total,
            invalid_total=invalid_total,
        )
        with self._lock:
            self._scans[scan_id] = scan
            self._prune_unlocked()
        self._pool.submit(
            run_find_batch_scan,
            scan,
            accounts,
            speed,
            proxy_pool,
            self._session_factory,
        )
        return scan

    def get(self, scan_id: str) -> Optional[FindBatchScan]:
        with self._lock:
            return self._scans.get(scan_id)

    def cancel(self, scan_id: str) -> bool:
        scan = self.get(scan_id)
        return bool(scan and scan.cancel())

    def continue_scan(
        self,
        scan_id: str,
        accounts: list[dict[str, Any]],
        proxy_pool: Any = None,
    ) -> FindBatchScan:
        """在已结束的批量任务上继续补查未检查账号。

        Raises:
            KeyError: 扫描不存在。
            ValueError: 状态不允许、没有未检查账号或配置中找不到可继续账号。
        """
        scan = self.get(scan_id)
        if scan is None:
            raise KeyError(scan_id)
        configured = {
            _display_account_name(account) for account in accounts
        }
        scan.begin_continuation(configured_accounts=configured)
        speed = dict(scan.speed or {})
        if not speed:
            speed = {
                "speed": "eco",
                "account_workers": 3,
                "request_interval": 0.5,
                "max_retries": 5,
            }
        self._pool.submit(
            run_find_batch_scan,
            scan,
            accounts,
            speed,
            proxy_pool,
            self._session_factory,
        )
        return scan

    def shutdown(self) -> None:
        """停止接受新任务并取消正在运行的扫描（测试/退出用）。"""
        with self._lock:
            scans = list(self._scans.values())
            self._scans.clear()
        for scan in scans:
            scan.cancel()
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _prune_unlocked(self) -> None:
        if len(self._scans) <= MAX_SCANS:
            return
        for key in list(self._scans):
            scan = self._scans[key]
            if scan.status not in ACTIVE_STATUSES:
                del self._scans[key]
                if len(self._scans) <= MAX_SCANS:
                    return
