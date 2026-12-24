# -*- coding: utf-8 -*-
"""网站拨测管理器：站点清单、单活动轮次、终态落库与定时调度决策。"""

from __future__ import annotations

import logging
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from secrets import token_hex
from threading import RLock
from typing import Any, Callable, Optional, cast

from .. import db
from ..errors import InvalidInputError, NotFoundError, StateConflictError
from .contracts import (
    MAX_BULK_SITES,
    MAX_HISTORY_LIMIT,
    MAX_NOTE_CHARS,
    MAX_SCHEDULE_INTERVAL_MINUTES,
    MAX_TERMINAL_RUNS,
    MIN_SCHEDULE_INTERVAL_MINUTES,
    SITE_PROBE_WORKERS,
    VERDICTS,
    DoHProvider,
    EgressMode,
    RunScope,
    Trigger,
)
from .egress import EgressSnapshot, freeze_egress, proxy_availability
from .normalize import normalize_host, parse_bulk_content
from .runner import run_probe_run
from .store import SiteProbeStore
from .task import ProbeRun

logger = logging.getLogger(__name__)


def _default_proxy_config() -> Any:
    from .. import deps

    return deps.get_proxy_config()


def _as_utc(value: Optional[datetime]) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _iso(value: datetime) -> str:
    return _as_utc(value).isoformat(timespec="milliseconds")


def _parse_iso(value: str) -> Optional[datetime]:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return _as_utc(parsed)


def _safe_error_text(exc: BaseException, proxy_urls: tuple[str, ...]) -> str:
    text = str(exc).strip() or type(exc).__name__
    for url in proxy_urls:
        if url:
            text = text.replace(url, "[代理地址已隐藏]")
    return text[:400]


class SiteProbeManager:
    """网站拨测领域服务：站点 CRUD、轮次互斥、历史落库与定时触发。"""

    def __init__(
        self,
        *,
        store: Optional[SiteProbeStore] = None,
        checker_factory: Optional[Callable[[EgressSnapshot], Any]] = None,
        proxy_config_provider: Optional[Callable[[], Any]] = None,
        workers: int = SITE_PROBE_WORKERS,
        max_terminal_runs: int = MAX_TERMINAL_RUNS,
        now_fn: Optional[Callable[[], datetime]] = None,
    ) -> None:
        self._store = store or SiteProbeStore()
        self._checker_factory: Callable[[EgressSnapshot], Any] = (
            checker_factory or self._default_checker_factory
        )
        self._proxy_provider = proxy_config_provider or _default_proxy_config
        self._workers = max(1, int(workers))
        self._max_terminal_runs = max(1, int(max_terminal_runs))
        self._now_fn = now_fn or (lambda: datetime.now(timezone.utc))
        self._pool = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="site-probe-run"
        )
        self._lock = RLock()
        self._runs: "OrderedDict[str, ProbeRun]" = OrderedDict()
        self._active: Optional[ProbeRun] = None
        self._next_due_at: Optional[datetime] = None

    @staticmethod
    def _default_checker_factory(egress: EgressSnapshot) -> Any:
        from .checker import ProbeChecker

        return ProbeChecker(egress)

    def _now_dt(self) -> datetime:
        return _as_utc(self._now_fn())

    def _iso_now(self) -> str:
        return _iso(self._now_dt())

    # ---- 站点清单 ----

    def add_site(self, host: str, note: str = "") -> dict[str, Any]:
        try:
            normalized = normalize_host(host)
        except ValueError as exc:
            raise InvalidInputError(str(exc) or "主机名格式错误") from exc
        clean_note = str(note or "").strip()
        if len(clean_note) > MAX_NOTE_CHARS:
            raise InvalidInputError(f"备注最多 {MAX_NOTE_CHARS} 个字符")
        now = self._iso_now()
        site = db.insert_site_probe_site(
            normalized, clean_note, True, now, now
        )
        if site is None:
            raise StateConflictError(f"站点已存在: {normalized}")
        view = self._store.get_site_view(int(site["id"]))
        if view is None:
            raise InvalidInputError("站点创建失败")
        return view

    def bulk_add(self, content: str) -> dict[str, Any]:
        try:
            parsed = parse_bulk_content(content)
        except ValueError as exc:
            raise InvalidInputError(str(exc) or "导入内容无效") from exc

        if not parsed.hosts:
            invalid_items = list(parsed.invalid)
            return {
                "added": 0,
                "existing": 0,
                "invalid": len(invalid_items),
                "invalid_items": invalid_items,
            }

        existing_hosts = {site["host"] for site in self._store.list_sites()}
        new_hosts: list[str] = []
        seen_new: set[str] = set()
        existing_count = 0
        for host in parsed.hosts:
            if host in existing_hosts or host in seen_new:
                existing_count += 1
            else:
                seen_new.add(host)
                new_hosts.append(host)

        now = self._iso_now()
        added = db.insert_site_probe_sites(new_hosts, now, now)
        existing_count += max(0, len(new_hosts) - added)
        invalid_items = list(parsed.invalid)
        return {
            "added": int(added),
            "existing": int(existing_count),
            "invalid": len(invalid_items),
            "invalid_items": invalid_items,
        }

    def update_site(
        self,
        site_id: int,
        *,
        note: Optional[str] = None,
        enabled: Optional[bool] = None,
    ) -> dict[str, Any]:
        if note is None and enabled is None:
            raise InvalidInputError("请提供要修改的字段")
        clean_note: Optional[str] = None
        if note is not None:
            clean_note = str(note).strip()
            if len(clean_note) > MAX_NOTE_CHARS:
                raise InvalidInputError(f"备注最多 {MAX_NOTE_CHARS} 个字符")
        updated = db.update_site_probe_site(
            int(site_id),
            note=clean_note,
            enabled=enabled,
            updated_at=self._iso_now(),
        )
        if updated is None:
            raise NotFoundError(f"站点不存在: {site_id}")
        view = self._store.get_site_view(int(site_id))
        if view is None:
            raise NotFoundError(f"站点不存在: {site_id}")
        return view

    @staticmethod
    def _normalize_site_ids(site_ids: list[int]) -> list[int]:
        raw_ids = list(site_ids or [])
        if not raw_ids:
            raise InvalidInputError("请选择站点")
        if len(raw_ids) > MAX_BULK_SITES:
            raise InvalidInputError(f"单次最多操作 {MAX_BULK_SITES} 个站点")
        normalized: list[int] = []
        seen: set[int] = set()
        for value in raw_ids:
            if isinstance(value, bool) or not isinstance(value, int):
                raise InvalidInputError("站点 ID 无效")
            if value <= 0:
                raise InvalidInputError("站点 ID 无效")
            if value not in seen:
                seen.add(value)
                normalized.append(value)
        if not normalized:
            raise InvalidInputError("请选择站点")
        return normalized

    def bulk_set_status(self, site_ids: list[int], enabled: bool) -> dict[str, Any]:
        ids = self._normalize_site_ids(site_ids)
        updated = db.bulk_update_site_probe_status(
            ids, bool(enabled), self._iso_now()
        )
        return {"updated": int(updated), "enabled": bool(enabled)}

    def bulk_delete(self, site_ids: list[int]) -> dict[str, Any]:
        ids = self._normalize_site_ids(site_ids)
        deleted = db.delete_site_probe_sites(ids)
        return {"deleted": int(deleted)}

    def delete_site(self, site_id: int) -> dict[str, Any]:
        site = self._store.get_site(int(site_id))
        if site is None:
            raise NotFoundError(f"站点不存在: {site_id}")
        db.delete_site_probe_sites([int(site_id)])
        return {"deleted": True}

    def history(self, site_id: int, limit: int = 50) -> dict[str, Any]:
        site = self._store.get_site(int(site_id))
        if site is None:
            raise NotFoundError(f"站点不存在: {site_id}")
        clamped = max(1, min(MAX_HISTORY_LIMIT, int(limit)))
        return {
            "site_id": int(site["id"]),
            "host": str(site["host"]),
            "limit": clamped,
            "items": self._store.history(int(site["id"]), clamped),
        }

    # ---- 总览与设置 ----

    def _settings_view_unlocked(
        self, settings: Optional[dict[str, Any]] = None
    ) -> dict[str, Any]:
        data = settings or self._store.get_settings()
        proxy = proxy_availability(self._proxy_provider())
        now = self._now_dt()
        next_run_at = ""
        if data["schedule_enabled"]:
            due = self._next_due_at or self._compute_next_due(data, now)
            if due <= now:
                due = now
            next_run_at = _iso(due)
        return {
            "schedule_enabled": bool(data["schedule_enabled"]),
            "schedule_interval_minutes": int(
                data["schedule_interval_minutes"]
            ),
            "egress_mode": str(data["egress_mode"]),
            "doh_provider": str(data["doh_provider"]),
            "updated_at": str(data.get("updated_at", "")),
            "next_run_at": next_run_at,
            "proxy": proxy,
        }

    def get_settings_view(self) -> dict[str, Any]:
        with self._lock:
            return self._settings_view_unlocked()

    def update_settings(
        self,
        *,
        schedule_enabled: bool,
        schedule_interval_minutes: int,
        egress_mode: str,
        doh_provider: str,
    ) -> dict[str, Any]:
        if (
            int(schedule_interval_minutes) < MIN_SCHEDULE_INTERVAL_MINUTES
            or int(schedule_interval_minutes) > MAX_SCHEDULE_INTERVAL_MINUTES
        ):
            raise InvalidInputError(
                f"定时间隔需在 {MIN_SCHEDULE_INTERVAL_MINUTES} 到 "
                f"{MAX_SCHEDULE_INTERVAL_MINUTES} 分钟之间"
            )
        if egress_mode not in {"direct", "proxy"}:
            raise InvalidInputError(f"不支持的出口模式: {egress_mode}")
        if doh_provider not in {"cloudflare", "google"}:
            raise InvalidInputError(f"不支持的 DoH 解析器: {doh_provider}")
        mode_value = cast(EgressMode, egress_mode)
        provider_value = cast(DoHProvider, doh_provider)
        if mode_value == "proxy":
            freeze_egress("proxy", provider_value, self._proxy_provider())
        with self._lock:
            saved = self._store.save_settings(
                schedule_enabled=bool(schedule_enabled),
                schedule_interval_minutes=int(schedule_interval_minutes),
                egress_mode=mode_value,
                doh_provider=provider_value,
                updated_at=self._iso_now(),
            )
            self._next_due_at = None
            return self._settings_view_unlocked(saved)

    def list_overview(self) -> dict[str, Any]:
        with self._lock:
            items = self._store.list_site_views()
            verdict_counts = {key: 0 for key in VERDICTS}
            enabled = 0
            untested = 0
            for item in items:
                if item["enabled"]:
                    enabled += 1
                latest = item.get("latest_result")
                if latest is None:
                    untested += 1
                else:
                    verdict = str(latest.get("verdict") or "")
                    if verdict in verdict_counts:
                        verdict_counts[verdict] += 1
            total = len(items)
            counts = {
                "total": total,
                "enabled": enabled,
                "disabled": total - enabled,
                "untested": untested,
                "verdicts": verdict_counts,
            }
            active_run = self._active
            active_snapshot: Optional[dict[str, Any]] = None
            if active_run is not None:
                candidate = active_run.snapshot()
                if candidate["status"] in {"running", "cancelling"}:
                    active_snapshot = candidate
            latest_run = self._store.latest_run_summary()
            settings_view = self._settings_view_unlocked()
            return {
                "items": items,
                "counts": counts,
                "active_run": active_snapshot,
                "latest_run": latest_run,
                "settings": settings_view,
            }

    # ---- 轮次 ----

    def start_run(
        self,
        *,
        scope: str = "all",
        site_ids: Optional[list[int]] = None,
        trigger: str = "manual",
    ) -> dict[str, Any]:
        with self._lock:
            if self._active is not None and self._active.is_active():
                raise StateConflictError("已有拨测轮次正在运行，请等待完成或先取消")
            return self._start_run_locked(
                scope=scope,
                site_ids=site_ids or [],
                trigger=trigger,
                now=self._now_dt(),
            )

    def _start_run_locked(
        self,
        *,
        scope: str,
        site_ids: list[int],
        trigger: str,
        now: datetime,
    ) -> dict[str, Any]:
        if trigger not in {"manual", "scheduled"}:
            raise InvalidInputError(f"不支持的触发方式: {trigger}")
        if scope not in {"all", "selected"}:
            raise InvalidInputError(f"不支持的拨测范围: {scope}")
        settings = self._store.get_settings()
        egress = freeze_egress(
            settings["egress_mode"],
            settings["doh_provider"],
            self._proxy_provider(),
        )
        all_sites = self._store.list_sites()
        if scope == "selected":
            requested = self._normalize_site_ids(site_ids)
            by_id = {int(site["id"]): site for site in all_sites}
            missing = [site_id for site_id in requested if site_id not in by_id]
            if missing:
                raise InvalidInputError(
                    "站点不存在: " + ", ".join(str(i) for i in missing[:10])
                )
            targets = [
                by_id[site_id]
                for site_id in requested
                if by_id[site_id]["enabled"]
            ]
            if not targets:
                raise InvalidInputError("所选站点没有启用的拨测站点")
        else:
            targets = [site for site in all_sites if site["enabled"]]
            if not targets:
                raise InvalidInputError("没有启用的拨测站点")

        run_id = f"sp-{token_hex(8)}"
        run = ProbeRun(
            run_id=run_id,
            targets=[
                {"id": int(site["id"]), "host": str(site["host"])}
                for site in targets
            ],
            trigger=cast(Trigger, trigger),
            scope=cast(RunScope, scope),
            egress=egress,
            doh_provider=str(settings["doh_provider"]),
            started_at=_iso(now),
        )
        snapshot = run.snapshot()
        self._runs[run_id] = run
        self._active = run
        if trigger == "scheduled":
            self._next_due_at = _as_utc(now) + timedelta(
                minutes=int(settings["schedule_interval_minutes"])
            )
        try:
            self._pool.submit(self._run_job, run)
        except Exception:
            self._runs.pop(run_id, None)
            if self._active is run:
                self._active = None
            raise
        return snapshot

    def _run_job(self, run: ProbeRun) -> None:
        fatal_error = ""
        try:
            checker = self._checker_factory(run.egress)
            run_probe_run(run, checker, self._workers)
        except Exception as exc:  # noqa: BLE001 - 轮次级异常收敛为 failed
            error = _safe_error_text(exc, run.egress.proxy_urls)
            fatal_error = f"拨测执行异常：{error}"
        # 终态发布与落库在同一把管理器锁内完成：GET 轮次/总览不会观察到
        # 尚未写库的终态，写库失败也会先收敛为 failed 再对外可见。
        with self._lock:
            run.finish(fatal_error=fatal_error)
            self._finalize(run)

    def _finalize(self, run: ProbeRun) -> None:
        snapshot = run.snapshot()
        now = self._now_dt()
        try:
            self._store.save_terminal_run(snapshot, now)
        except Exception as exc:  # noqa: BLE001 - 写库失败不伪造历史
            error = _safe_error_text(exc, run.egress.proxy_urls)
            run.mark_storage_failed(f"写入轮次历史失败：{error}")
            self._release_active(run)
            return

        try:
            counts = snapshot.get("counts") or {}
            detail = (
                f"run={snapshot.get('run_id', '')} "
                f"trigger={snapshot.get('trigger', '')} "
                f"status={snapshot.get('status', '')} "
                f"scope={snapshot.get('scope', '')} "
                f"total={snapshot.get('total', 0)} "
                f"ok={counts.get('ok', 0)} "
                f"suspected_suspended={counts.get('suspected_suspended', 0)} "
                f"dns_error={counts.get('dns_error', 0)} "
                f"web_unreachable={counts.get('web_unreachable', 0)} "
                f"probe_error={counts.get('probe_error', 0)} "
                f"egress={snapshot.get('egress_mode', '')} "
                f"doh={snapshot.get('doh_provider', '')}"
            )
            db.audit("site_probe_run", account="", detail=detail)
        except Exception:  # noqa: BLE001 - 审计失败不影响轮次结果
            pass
        self._release_active(run)

    def _release_active(self, run: ProbeRun) -> None:
        with self._lock:
            if self._active is run:
                self._active = None
            while len(self._runs) > self._max_terminal_runs:
                oldest_key = next(iter(self._runs))
                oldest = self._runs[oldest_key]
                if not oldest.is_terminal():
                    break
                del self._runs[oldest_key]

    def get_run(self, run_id: str) -> dict[str, Any]:
        with self._lock:
            run = self._runs.get(run_id)
        if run is None:
            raise NotFoundError(f"拨测轮次不存在: {run_id}")
        return run.snapshot()

    def cancel_run(self, run_id: str) -> dict[str, Any]:
        with self._lock:
            run = self._runs.get(run_id)
        if run is None:
            raise NotFoundError(f"拨测轮次不存在: {run_id}")
        if not run.is_active() or not run.request_cancel():
            raise StateConflictError("拨测轮次已结束，不能取消")
        return run.snapshot()

    # ---- 定时调度 ----

    def _compute_next_due(
        self, settings: dict[str, Any], now: datetime
    ) -> datetime:
        interval = timedelta(
            minutes=max(1, int(settings["schedule_interval_minutes"]))
        )
        last_started = _parse_iso(self._store.last_scheduled_started_at())
        if last_started is None:
            return now
        due = last_started + interval
        return due if due > now else now

    def tick_schedule(self, now: Optional[datetime] = None) -> Optional[str]:
        """检查定时条件；到期且无活动轮次时启动 scheduled 轮次，返回 run_id。"""
        current = _as_utc(now)
        with self._lock:
            settings = self._store.get_settings()
            if not settings["schedule_enabled"]:
                self._next_due_at = None
                return None
            interval = timedelta(
                minutes=max(1, int(settings["schedule_interval_minutes"]))
            )
            if self._next_due_at is None:
                self._next_due_at = self._compute_next_due(settings, current)
            if current < self._next_due_at:
                return None
            if self._active is not None and self._active.is_active():
                self._next_due_at = current + interval
                return None
            if not self._store.list_enabled_sites():
                self._next_due_at = current + interval
                return None
            try:
                snapshot = self._start_run_locked(
                    scope="all",
                    site_ids=[],
                    trigger="scheduled",
                    now=current,
                )
            except InvalidInputError as exc:
                logger.warning("定时拨测本轮跳过：%s", exc.detail)
                self._next_due_at = current + interval
                return None
            except StateConflictError:
                self._next_due_at = current + interval
                return None
            return str(snapshot["run_id"])

    def shutdown(self) -> None:
        """停止接受新轮次并取消进行中的执行（测试或重新配置用）。"""
        with self._lock:
            active = self._active
            self._active = None
            self._runs.clear()
            self._next_due_at = None
        if active is not None and active.is_active():
            active.request_cancel()
        self._pool.shutdown(wait=False, cancel_futures=True)
