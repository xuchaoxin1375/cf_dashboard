# -*- coding: utf-8 -*-
"""网站拨测管理器：站点清单、批量/单站双通道、终态落库与定时调度决策。"""

from __future__ import annotations

import logging
from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from secrets import token_hex
from threading import RLock
from typing import Any, Callable, Optional, cast

from .. import db
from ..errors import InvalidInputError, NotFoundError, StateConflictError
from .contracts import (
    DEFAULT_OK_STANDARD,
    DEFAULT_PROBE_CONCURRENCY,
    DEFAULT_PROBE_MODE,
    DEFAULT_PROBE_PATH,
    DEFAULT_RUN_LIST_LIMIT,
    DEFAULT_SINGLE_PROBE_CONCURRENCY,
    DEFAULT_SOURCE,
    EGRESS_OVERRIDES,
    LEGACY_PROBE_CONCURRENCY,
    MAX_BULK_SITES,
    MAX_HISTORY_LIMIT,
    MAX_NOTE_CHARS,
    MAX_PROBE_CONCURRENCY,
    MAX_PROBE_PROXIES,
    MAX_RUN_LIST_LIMIT,
    MAX_SCHEDULE_INTERVAL_MINUTES,
    MAX_SINGLE_PROBE_CONCURRENCY,
    MAX_SOURCE_CHARS,
    MAX_SOURCE_LABEL_CHARS,
    MAX_TERMINAL_RUNS,
    MIN_PROBE_CONCURRENCY,
    MIN_SCHEDULE_INTERVAL_MINUTES,
    MIN_SINGLE_PROBE_CONCURRENCY,
    OK_STANDARDS,
    OK_STANDARD_OVERRIDES,
    PROBE_MODES,
    PROBE_MODE_OVERRIDES,
    PROBE_PROXY_TEST_CONCURRENCY,
    VERDICTS,
    DoHProvider,
    EgressMode,
    EgressOverride,
    OkStandard,
    ProbeMode,
    RunLane,
    RunScope,
    Trigger,
)
from . import analytics as site_probe_analytics
from .checker import test_proxy_connectivity
from .discovery import discover_proxy_entries
from .egress import (
    EgressSnapshot,
    proxy_availability,
    resolve_effective_egress,
    resolve_effective_ok_standard,
    resolve_effective_probe_mode,
    sanitize_probe_proxy_url,
    validate_probe_proxy_url,
)
from .normalize import (
    normalize_host,
    normalize_probe_path,
    parse_bulk_content,
)
from .runner import run_probe_run
from .store import SiteProbeStore
from .task import ProbeRun

logger = logging.getLogger(__name__)

HOST_BUSY_PREFIX = "以下主机正在拨测中，请稍候："
BATCH_BUSY_MESSAGE = "已有拨测轮次正在运行，请等待完成或先取消"


def _clean_proxy_inputs(
    entries: list[dict[str, Any]],
) -> list[tuple[str, str, bool]]:
    if len(entries) > MAX_PROBE_PROXIES:
        raise InvalidInputError(f"代理数量最多 {MAX_PROBE_PROXIES} 个")
    normalized: list[tuple[str, str, bool]] = []
    for item in entries:
        if not isinstance(item, dict):
            raise InvalidInputError("代理条目格式错误")
        item_id = str(item.get("id") or "").strip()
        raw_url = item.get("url")
        url_text = str(raw_url).strip() if raw_url is not None else ""
        enabled = bool(item.get("enabled", True))
        normalized.append((item_id, url_text, enabled))
    return normalized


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
        proxy_rows_provider: Optional[Callable[[], list[dict[str, Any]]]] = None,
        workers: Optional[int] = None,
        max_terminal_runs: int = MAX_TERMINAL_RUNS,
        now_fn: Optional[Callable[[], datetime]] = None,
    ) -> None:
        self._store = store or SiteProbeStore()
        self._checker_factory: Callable[[EgressSnapshot], Any] = (
            checker_factory or self._default_checker_factory
        )
        self._proxy_rows_provider = (
            proxy_rows_provider or self._store.list_proxies
        )
        self._workers_override = (
            max(1, int(workers)) if workers is not None else None
        )
        self._max_terminal_runs = max(1, int(max_terminal_runs))
        self._now_fn = now_fn or (lambda: datetime.now(timezone.utc))
        self._pool = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="site-probe-run"
        )
        self._single_pool = ThreadPoolExecutor(
            max_workers=MAX_SINGLE_PROBE_CONCURRENCY,
            thread_name_prefix="site-probe-single",
        )
        self._lock = RLock()
        self._runs: "OrderedDict[str, ProbeRun]" = OrderedDict()
        self._active: Optional[ProbeRun] = None
        self._single_runs: "OrderedDict[str, ProbeRun]" = OrderedDict()
        self._single_queue: deque[str] = deque()
        self._single_inflight: set[str] = set()
        self._single_dispatching = False
        self._next_due_at: Optional[datetime] = None
        try:
            self._recovered_runs = self._store.recover_interrupted_runs(
                self._now_dt()
            )
        except Exception:  # noqa: BLE001 - 恢复失败不阻止服务启动
            logger.exception("恢复中断的网站拨测轮次失败")
            self._recovered_runs = 0

    @staticmethod
    def _default_checker_factory(egress: EgressSnapshot) -> Any:
        from .checker import ProbeChecker

        return ProbeChecker(egress)

    def _now_dt(self) -> datetime:
        return _as_utc(self._now_fn())

    def _iso_now(self) -> str:
        return _iso(self._now_dt())

    def _enabled_proxy_urls(self) -> list[str]:
        return [
            str(row.get("url") or "").strip()
            for row in self._proxy_rows_provider()
            if bool(row.get("enabled")) and str(row.get("url") or "").strip()
        ]

    def _require_enabled_proxy(self, message: str) -> None:
        if not self._enabled_proxy_urls():
            raise InvalidInputError(message)

    def _proxy_required_by_config(
        self,
        egress_mode: str,
        sites: Optional[list[dict[str, Any]]] = None,
    ) -> bool:
        if egress_mode == "proxy":
            return True
        rows = sites if sites is not None else self._store.list_sites()
        return any(
            str(site.get("egress_override") or "inherit") == "proxy"
            for site in rows
        )

    # ---- 站点清单 ----

    def add_site(
        self,
        host: str,
        note: str = "",
        *,
        source: str = DEFAULT_SOURCE,
        source_label: str = "",
    ) -> dict[str, Any]:
        try:
            normalized = normalize_host(host)
        except ValueError as exc:
            raise InvalidInputError(str(exc) or "主机名格式错误") from exc
        clean_note = str(note or "").strip()
        if len(clean_note) > MAX_NOTE_CHARS:
            raise InvalidInputError(f"备注最多 {MAX_NOTE_CHARS} 个字符")
        clean_source = str(source or "").strip() or DEFAULT_SOURCE
        if len(clean_source) > MAX_SOURCE_CHARS:
            raise InvalidInputError(f"来源标记最多 {MAX_SOURCE_CHARS} 个字符")
        clean_label = str(source_label or "").strip()
        if len(clean_label) > MAX_SOURCE_LABEL_CHARS:
            raise InvalidInputError(
                f"来源说明最多 {MAX_SOURCE_LABEL_CHARS} 个字符"
            )
        now = self._iso_now()
        site = db.insert_site_probe_site(
            normalized,
            clean_note,
            True,
            now,
            now,
            source=clean_source,
            source_label=clean_label,
        )
        if site is None:
            raise StateConflictError(f"站点已存在: {normalized}")
        view = self._store.get_site_view(int(site["id"]))
        if view is None:
            raise InvalidInputError("站点创建失败")
        return view

    def bulk_add(
        self,
        content: str,
        *,
        source: Optional[str] = None,
        source_label: Optional[str] = None,
    ) -> dict[str, Any]:
        try:
            parsed = parse_bulk_content(content)
        except ValueError as exc:
            raise InvalidInputError(str(exc) or "导入内容无效") from exc
        clean_source = str(source or "").strip() or DEFAULT_SOURCE
        if len(clean_source) > MAX_SOURCE_CHARS:
            raise InvalidInputError(f"来源标记最多 {MAX_SOURCE_CHARS} 个字符")
        clean_label = str(source_label or "").strip()
        if len(clean_label) > MAX_SOURCE_LABEL_CHARS:
            raise InvalidInputError(
                f"来源说明最多 {MAX_SOURCE_LABEL_CHARS} 个字符"
            )

        if not parsed.hosts:
            invalid_items = list(parsed.invalid)
            return {
                "added": 0,
                "existing": 0,
                "invalid": len(invalid_items),
                "invalid_items": invalid_items,
                "added_hosts": [],
                "existing_hosts": [],
            }

        existing_hosts = {site["host"] for site in self._store.list_sites()}
        new_hosts: list[str] = []
        existing_host_list: list[str] = []
        existing_seen: set[str] = set()
        seen_new: set[str] = set()
        existing_count = 0
        for host in parsed.hosts:
            if host in existing_hosts or host in seen_new:
                existing_count += 1
                if host not in existing_seen:
                    existing_seen.add(host)
                    existing_host_list.append(host)
            else:
                seen_new.add(host)
                new_hosts.append(host)

        now = self._iso_now()
        added = db.insert_site_probe_sites(
            new_hosts,
            now,
            now,
            source=clean_source,
            source_label=clean_label,
        )
        existing_count += max(0, len(new_hosts) - added)
        added_hosts = new_hosts
        if added < len(new_hosts):
            # 极端并发下补列实际写入的主机名，保证返回与库一致。
            current_hosts = {
                site["host"] for site in self._store.list_sites()
            }
            added_hosts = [host for host in new_hosts if host in current_hosts]
            for host in new_hosts:
                if host not in current_hosts and host not in existing_seen:
                    existing_seen.add(host)
                    existing_host_list.append(host)
        invalid_items = list(parsed.invalid)
        return {
            "added": int(added),
            "existing": int(existing_count),
            "invalid": len(invalid_items),
            "invalid_items": invalid_items,
            "added_hosts": added_hosts,
            "existing_hosts": existing_host_list,
        }

    def update_site(
        self,
        site_id: int,
        *,
        note: Optional[str] = None,
        enabled: Optional[bool] = None,
        probe_mode_override: Optional[str] = None,
        probe_path_override: Optional[str] = None,
        ok_standard_override: Optional[str] = None,
        egress_override: Optional[str] = None,
    ) -> dict[str, Any]:
        if (
            note is None
            and enabled is None
            and probe_mode_override is None
            and probe_path_override is None
            and ok_standard_override is None
            and egress_override is None
        ):
            raise InvalidInputError("请提供要修改的字段")
        if (
            probe_mode_override is not None
            and probe_mode_override not in PROBE_MODE_OVERRIDES
        ):
            raise InvalidInputError(f"不支持的探测方式覆盖: {probe_mode_override}")
        if (
            ok_standard_override is not None
            and ok_standard_override not in OK_STANDARD_OVERRIDES
        ):
            raise InvalidInputError(
                f"不支持的判定标准覆盖: {ok_standard_override}"
            )
        clean_probe_path: Optional[str] = None
        if probe_path_override is not None:
            try:
                clean_probe_path = normalize_probe_path(probe_path_override)
            except ValueError as exc:
                raise InvalidInputError(
                    str(exc) or "探测路径格式错误"
                ) from exc
        if (
            egress_override is not None
            and egress_override not in EGRESS_OVERRIDES
        ):
            raise InvalidInputError(f"不支持的出口覆盖: {egress_override}")
        existing = self._store.get_site(int(site_id))
        if existing is None:
            raise NotFoundError(f"站点不存在: {site_id}")
        prospective_egress = (
            egress_override
            if egress_override is not None
            else str(existing.get("egress_override") or "inherit")
        )
        if prospective_egress == "proxy":
            self._require_enabled_proxy(
                "该站点覆盖为走拨测代理，需要至少一个启用的拨测代理，"
                "请先在出口配置中添加并启用代理"
            )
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
            probe_mode_override=probe_mode_override,
            probe_path_override=clean_probe_path,
            ok_standard_override=ok_standard_override,
            egress_override=egress_override,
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

    def analytics_availability(
        self,
        *,
        range_value: str = "24h",
        trigger: str = "all",
        tz_offset_minutes: Optional[str] = None,
    ) -> dict[str, Any]:
        return site_probe_analytics.availability(
            range_value=range_value,
            trigger=trigger,
            tz_offset_minutes=tz_offset_minutes,
            now=self._now_dt(),
        )

    def analytics_runs(
        self,
        *,
        range_value: str = "24h",
        trigger: str = "all",
        limit: int = DEFAULT_RUN_LIST_LIMIT,
        offset: int = 0,
    ) -> dict[str, Any]:
        return site_probe_analytics.runs(
            range_value=range_value,
            trigger=trigger,
            limit=limit,
            offset=offset,
            now=self._now_dt(),
        )

    def analytics_run_sites(self, run_id: str) -> dict[str, Any]:
        return site_probe_analytics.run_sites(run_id)

    # ---- 总览与设置 ----

    def _settings_view_unlocked(
        self, settings: Optional[dict[str, Any]] = None
    ) -> dict[str, Any]:
        data = settings or self._store.get_settings()
        proxy = proxy_availability(self._proxy_rows_provider())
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
            "probe_mode": str(
                data.get("probe_mode") or DEFAULT_PROBE_MODE
            ),
            "ok_standard": (
                str(data.get("ok_standard"))
                if str(data.get("ok_standard") or "") in OK_STANDARDS
                else DEFAULT_OK_STANDARD
            ),
            "probe_concurrency": int(
                data.get("probe_concurrency") or DEFAULT_PROBE_CONCURRENCY
            ),
            "single_probe_concurrency": int(
                data.get("single_probe_concurrency")
                or DEFAULT_SINGLE_PROBE_CONCURRENCY
            ),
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
        probe_mode: str,
        ok_standard: Optional[str] = None,
        probe_concurrency: int = DEFAULT_PROBE_CONCURRENCY,
        single_probe_concurrency: int = DEFAULT_SINGLE_PROBE_CONCURRENCY,
    ) -> dict[str, Any]:
        if (
            int(schedule_interval_minutes) < MIN_SCHEDULE_INTERVAL_MINUTES
            or int(schedule_interval_minutes) > MAX_SCHEDULE_INTERVAL_MINUTES
        ):
            raise InvalidInputError(
                f"定时间隔需在 {MIN_SCHEDULE_INTERVAL_MINUTES} 到 "
                f"{MAX_SCHEDULE_INTERVAL_MINUTES} 分钟之间"
            )
        if isinstance(probe_concurrency, bool) or not isinstance(
            probe_concurrency, int
        ):
            raise InvalidInputError(
                f"探测并发需为 {MIN_PROBE_CONCURRENCY} 到 "
                f"{MAX_PROBE_CONCURRENCY} 的整数"
            )
        if (
            probe_concurrency < MIN_PROBE_CONCURRENCY
            or probe_concurrency > MAX_PROBE_CONCURRENCY
        ):
            raise InvalidInputError(
                f"探测并发需为 {MIN_PROBE_CONCURRENCY} 到 "
                f"{MAX_PROBE_CONCURRENCY} 的整数"
            )
        if isinstance(single_probe_concurrency, bool) or not isinstance(
            single_probe_concurrency, int
        ):
            raise InvalidInputError(
                f"单站并发需为 {MIN_SINGLE_PROBE_CONCURRENCY} 到 "
                f"{MAX_SINGLE_PROBE_CONCURRENCY} 的整数"
            )
        if (
            single_probe_concurrency < MIN_SINGLE_PROBE_CONCURRENCY
            or single_probe_concurrency > MAX_SINGLE_PROBE_CONCURRENCY
        ):
            raise InvalidInputError(
                f"单站并发需为 {MIN_SINGLE_PROBE_CONCURRENCY} 到 "
                f"{MAX_SINGLE_PROBE_CONCURRENCY} 的整数"
            )
        if egress_mode not in {"direct", "proxy"}:
            raise InvalidInputError(f"不支持的出口模式: {egress_mode}")
        if doh_provider not in {"cloudflare", "google"}:
            raise InvalidInputError(f"不支持的 DoH 解析器: {doh_provider}")
        if probe_mode not in PROBE_MODES:
            raise InvalidInputError(f"不支持的探测方式: {probe_mode}")
        if ok_standard is not None and ok_standard not in OK_STANDARDS:
            raise InvalidInputError(f"不支持的正常判定标准: {ok_standard}")
        mode_value = cast(EgressMode, egress_mode)
        provider_value = cast(DoHProvider, doh_provider)
        probe_mode_value = cast(ProbeMode, probe_mode)
        requested_standard = (
            cast(OkStandard, ok_standard) if ok_standard is not None else None
        )
        if self._proxy_required_by_config(mode_value):
            self._require_enabled_proxy(
                "当前默认出口或单站覆盖使用拨测代理，至少需要一个启用的拨测代理，"
                "请先在出口配置中添加并启用代理，或改为直连"
            )
        with self._lock:
            if requested_standard is None:
                current = str(
                    self._store.get_settings().get("ok_standard") or ""
                )
                standard_value: OkStandard = (
                    cast(OkStandard, current)
                    if current in OK_STANDARDS
                    else DEFAULT_OK_STANDARD
                )
            else:
                standard_value = requested_standard
            saved = self._store.save_settings(
                schedule_enabled=bool(schedule_enabled),
                schedule_interval_minutes=int(schedule_interval_minutes),
                egress_mode=mode_value,
                doh_provider=provider_value,
                probe_mode=probe_mode_value,
                ok_standard=standard_value,
                probe_concurrency=int(probe_concurrency),
                single_probe_concurrency=int(single_probe_concurrency),
                updated_at=self._iso_now(),
            )
            self._next_due_at = None
            self._dispatch_single_locked()
            return self._settings_view_unlocked(saved)

    # ---- 拨测代理 ----

    @staticmethod
    def _proxy_config_view(
        proxy_rows: list[dict[str, Any]],
    ) -> dict[str, Any]:
        enabled_count = sum(1 for row in proxy_rows if bool(row.get("enabled")))
        return {
            "entries": [
                {
                    "id": str(row["id"]),
                    "url": sanitize_probe_proxy_url(str(row.get("url", ""))),
                    "enabled": bool(row.get("enabled")),
                }
                for row in proxy_rows
            ],
            "enabled_count": enabled_count,
            "total": len(proxy_rows),
            "active": enabled_count > 0,
        }

    def get_proxy_config(self) -> dict[str, Any]:
        with self._lock:
            return self._proxy_config_view(self._proxy_rows_provider())

    def update_proxies(
        self, entries: list[dict[str, Any]]
    ) -> dict[str, Any]:
        normalized = _clean_proxy_inputs(entries)
        with self._lock:
            now = self._iso_now()
            existing_rows = self._proxy_rows_provider()
            existing_by_id = {
                str(row["id"]): row for row in existing_rows
            }
            resolved: list[dict[str, Any]] = []
            by_url: dict[str, dict[str, Any]] = {}
            seen_ids: set[str] = set()
            for item_id, url_text, enabled in normalized:
                if item_id:
                    current = existing_by_id.get(item_id)
                    if current is None or item_id in seen_ids:
                        raise InvalidInputError(
                            "代理条目不存在或重复，请刷新后重试"
                        )
                    seen_ids.add(item_id)
                    url = str(current.get("url") or "")
                    if url_text:
                        try:
                            url = validate_probe_proxy_url(url_text)
                        except ValueError as exc:
                            raise InvalidInputError(
                                str(exc) or "代理地址格式错误"
                            ) from exc
                    row = {
                        "id": item_id,
                        "url": url,
                        "enabled": enabled,
                        "created_at": str(current.get("created_at") or now),
                    }
                else:
                    if not url_text:
                        raise InvalidInputError("新增拨测代理必须提供地址")
                    try:
                        url = validate_probe_proxy_url(url_text)
                    except ValueError as exc:
                        raise InvalidInputError(
                            str(exc) or "代理地址格式错误"
                        ) from exc
                    new_id = f"pp-{token_hex(6)}"
                    while new_id in existing_by_id or new_id in seen_ids:
                        new_id = f"pp-{token_hex(6)}"
                    seen_ids.add(new_id)
                    row = {
                        "id": new_id,
                        "url": url,
                        "enabled": enabled,
                        "created_at": now,
                    }
                if url in by_url:
                    if enabled:
                        by_url[url]["enabled"] = True
                    continue
                by_url[url] = row
                resolved.append(row)
            if len(resolved) > MAX_PROBE_PROXIES:
                raise InvalidInputError(
                    f"代理数量最多 {MAX_PROBE_PROXIES} 个"
                )
            settings = self._store.get_settings()
            enabled_count = sum(
                1 for row in resolved if bool(row["enabled"])
            )
            if enabled_count == 0 and self._proxy_required_by_config(
                str(settings.get("egress_mode") or "direct")
            ):
                raise InvalidInputError(
                    "当前默认出口或单站覆盖使用拨测代理，至少保留一个启用的拨测代理，"
                    "或先切换为直连"
                )
            saved_rows = self._store.save_proxies(resolved, now)
            try:
                db.audit(
                    "site_probe_proxy_config",
                    account="",
                    detail=(
                        f"total={len(saved_rows)} enabled={enabled_count}"
                    ),
                )
            except Exception:  # noqa: BLE001 - 审计失败不影响代理保存
                pass
            return self._proxy_config_view(saved_rows)

    def discover_proxies(
        self, doh_provider: str = "cloudflare", verify_connectivity: bool = False
    ) -> dict[str, Any]:
        if doh_provider not in {"cloudflare", "google"}:
            raise InvalidInputError(f"不支持的 DoH 解析器: {doh_provider}")
        provider = cast(DoHProvider, doh_provider)
        return discover_proxy_entries(provider, verify=verify_connectivity)

    def test_proxies(
        self,
        entries: list[dict[str, Any]],
        doh_provider: str = "cloudflare",
    ) -> dict[str, Any]:
        if doh_provider not in {"cloudflare", "google"}:
            raise InvalidInputError(f"不支持的 DoH 解析器: {doh_provider}")
        normalized = _clean_proxy_inputs(entries)
        if not normalized:
            raise InvalidInputError("请提供要测试的代理")
        provider = cast(DoHProvider, doh_provider)
        with self._lock:
            existing_by_id = {
                str(row["id"]): row for row in self._proxy_rows_provider()
            }

        jobs: list[tuple[int, str, str]] = []
        results: list[Optional[dict[str, Any]]] = [None] * len(normalized)
        for index, (item_id, url_text, _enabled) in enumerate(normalized):
            error = ""
            url = ""
            if item_id:
                current = existing_by_id.get(item_id)
                if current is None:
                    error = "代理条目不存在"
                else:
                    url = str(current.get("url") or "")
                    if url_text:
                        try:
                            url = validate_probe_proxy_url(url_text)
                        except ValueError as exc:
                            error = str(exc) or "代理地址格式错误"
            else:
                if not url_text:
                    error = "缺少代理地址"
                else:
                    try:
                        url = validate_probe_proxy_url(url_text)
                    except ValueError as exc:
                        error = str(exc) or "代理地址格式错误"
            if error:
                results[index] = {
                    "index": index,
                    "id": item_id,
                    "ok": False,
                    "elapsed_ms": 0,
                    "error": error,
                }
            else:
                jobs.append((index, item_id, url))

        if jobs:
            concurrency = max(
                1, min(PROBE_PROXY_TEST_CONCURRENCY, len(jobs))
            )
            with ThreadPoolExecutor(
                max_workers=concurrency, thread_name_prefix="site-probe-proxy-test"
            ) as executor:
                future_map = {
                    executor.submit(
                        test_proxy_connectivity, url, provider
                    ): (index, item_id)
                    for index, item_id, url in jobs
                }
                for future, (index, item_id) in future_map.items():
                    try:
                        ok, elapsed_ms, error = future.result()
                    except Exception:  # noqa: BLE001 - 单条测试异常不阻塞其他条目
                        ok, elapsed_ms, error = False, 0, "代理测试异常"
                    results[index] = {
                        "index": index,
                        "id": item_id,
                        "ok": bool(ok),
                        "elapsed_ms": int(elapsed_ms),
                        "error": str(error)[:200] if error else "",
                    }

        return {
            "results": [
                result
                for result in results
                if result is not None
            ],
            "checked_at": self._iso_now(),
        }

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
            active_singles: list[dict[str, Any]] = []
            for single_run in self._single_runs.values():
                candidate = single_run.snapshot()
                if candidate["status"] in {"running", "cancelling"}:
                    active_singles.append(candidate)
            latest_run = self._store.latest_run_summary()
            settings_view = self._settings_view_unlocked()
            return {
                "items": items,
                "counts": counts,
                "active_run": active_snapshot,
                "active_single_runs": active_singles,
                "latest_run": latest_run,
                "settings": settings_view,
            }

    # ---- 轮次 ----

    @staticmethod
    def _host_key(host: str) -> str:
        return str(host or "").strip().lower()

    def _occupied_hosts_locked(self) -> set[str]:
        """所有活动运行中 pending/running 项的主机名集合（小写规范化）。"""
        occupied: set[str] = set()
        runs: list[ProbeRun] = []
        if self._active is not None and self._active.is_active():
            runs.append(self._active)
        for single_run in self._single_runs.values():
            if single_run.is_active():
                runs.append(single_run)
        for run in runs:
            for host in run.occupying_hosts():
                key = self._host_key(host)
                if key:
                    occupied.add(key)
        return occupied

    def _conflicting_hosts_locked(self, hosts: list[str]) -> list[str]:
        occupied = self._occupied_hosts_locked()
        conflicts: list[str] = []
        seen: set[str] = set()
        for host in hosts:
            text = str(host or "").strip()
            key = self._host_key(text)
            if key and key in occupied and key not in seen:
                seen.add(key)
                conflicts.append(text)
        return conflicts

    def _single_concurrency_limit_locked(self) -> int:
        value = self._store.get_settings().get("single_probe_concurrency")
        if isinstance(value, bool) or not isinstance(value, int):
            return DEFAULT_SINGLE_PROBE_CONCURRENCY
        if (
            value < MIN_SINGLE_PROBE_CONCURRENCY
            or value > MAX_SINGLE_PROBE_CONCURRENCY
        ):
            return DEFAULT_SINGLE_PROBE_CONCURRENCY
        return value

    def _dispatch_single_locked(self) -> None:
        """按 single_probe_concurrency 上限从单站 FIFO 队列派发等待项。"""
        if self._single_dispatching:
            return
        self._single_dispatching = True
        try:
            limit = self._single_concurrency_limit_locked()
            while self._single_queue:
                if len(self._single_inflight) >= limit:
                    break
                run_id = self._single_queue.popleft()
                run = self._single_runs.get(run_id)
                if run is None or not run.is_active():
                    continue
                self._single_inflight.add(run_id)
                try:
                    self._single_pool.submit(self._run_job, run)
                except Exception as exc:  # noqa: BLE001 - 派发失败收敛为 failed
                    self._single_inflight.discard(run_id)
                    error = _safe_error_text(exc, run.egress.proxy_urls)
                    run.finish(fatal_error=f"启动拨测失败：{error}")
                    self._finalize(run)
        finally:
            self._single_dispatching = False

    def start_run(
        self,
        *,
        scope: str = "all",
        site_ids: Optional[list[int]] = None,
        hosts: Optional[list[str]] = None,
        egress_override: str = "inherit",
        trigger: str = "manual",
    ) -> dict[str, Any]:
        with self._lock:
            return self._start_run_locked(
                scope=scope,
                site_ids=site_ids or [],
                hosts=hosts or [],
                egress_override=egress_override,
                trigger=trigger,
                now=self._now_dt(),
            )

    @staticmethod
    def _normalize_run_hosts(hosts: list[str]) -> list[str]:
        raw_hosts = list(hosts or [])
        if not raw_hosts:
            raise InvalidInputError("请提供要立即拨测的主机")
        if len(raw_hosts) > MAX_BULK_SITES:
            raise InvalidInputError(f"单次最多拨测 {MAX_BULK_SITES} 个主机")
        normalized: list[str] = []
        seen: set[str] = set()
        for raw in raw_hosts:
            try:
                host = normalize_host(str(raw))
            except ValueError as exc:
                raise InvalidInputError(
                    f"主机名无效：{str(raw)[:80]}（{exc}）"
                ) from exc
            if host not in seen:
                seen.add(host)
                normalized.append(host)
        if not normalized:
            raise InvalidInputError("请提供要立即拨测的主机")
        return normalized

    def _start_run_locked(
        self,
        *,
        scope: str,
        site_ids: list[int],
        hosts: list[str],
        egress_override: str,
        trigger: str,
        now: datetime,
        retry_of: str = "",
    ) -> dict[str, Any]:
        if trigger not in {"manual", "scheduled"}:
            raise InvalidInputError(f"不支持的触发方式: {trigger}")
        if scope not in {"all", "selected", "hosts"}:
            raise InvalidInputError(f"不支持的拨测范围: {scope}")
        if egress_override not in EGRESS_OVERRIDES:
            raise InvalidInputError(f"不支持的单次出口选择: {egress_override}")
        settings = self._store.get_settings()
        all_sites = self._store.list_sites()
        by_id = {int(site["id"]): site for site in all_sites}
        by_host = {str(site["host"]): site for site in all_sites}

        raw_targets: list[tuple[Optional[int], str, str, str, str, str]] = []
        run_lane: RunLane = "batch"
        if scope == "selected":
            requested = self._normalize_site_ids(site_ids)
            missing = [site_id for site_id in requested if site_id not in by_id]
            if missing:
                raise InvalidInputError(
                    "站点不存在: " + ", ".join(str(i) for i in missing[:10])
                )
            for site_id in requested:
                site = by_id[site_id]
                raw_targets.append(
                    (
                        int(site["id"]),
                        str(site["host"]),
                        str(site.get("egress_override") or "inherit"),
                        str(site.get("probe_mode_override") or "inherit"),
                        str(site.get("probe_path_override") or ""),
                        str(site.get("ok_standard_override") or "inherit"),
                    )
                )
            if not raw_targets:
                raise InvalidInputError("请选择要拨测的站点")
            if trigger == "manual" and len(requested) == 1:
                run_lane = "single"
        elif scope == "hosts":
            normalized_hosts = self._normalize_run_hosts(hosts)
            for host in normalized_hosts:
                site = by_host.get(host)
                if site is None:
                    raw_targets.append(
                        (None, host, "inherit", "inherit", "", "inherit")
                    )
                else:
                    raw_targets.append(
                        (
                            int(site["id"]),
                            host,
                            str(site.get("egress_override") or "inherit"),
                            str(site.get("probe_mode_override") or "inherit"),
                            str(site.get("probe_path_override") or ""),
                            str(
                                site.get("ok_standard_override") or "inherit"
                            ),
                        )
                    )
            if trigger == "manual" and len(normalized_hosts) == 1:
                run_lane = "single"
        else:
            for site in all_sites:
                if not site["enabled"]:
                    continue
                raw_targets.append(
                    (
                        int(site["id"]),
                        str(site["host"]),
                        str(site.get("egress_override") or "inherit"),
                        str(site.get("probe_mode_override") or "inherit"),
                        str(site.get("probe_path_override") or ""),
                        str(site.get("ok_standard_override") or "inherit"),
                    )
                )
            if not raw_targets:
                raise InvalidInputError("没有启用的拨测站点")
            # all 批量轮次把未拨测站点稳定排在已拨测站点之前（组内保持清单顺序）。
            tested_ids = self._store.sites_with_latest_result()
            untested_targets = [
                target for target in raw_targets if target[0] not in tested_ids
            ]
            tested_targets = [
                target for target in raw_targets if target[0] in tested_ids
            ]
            raw_targets = untested_targets + tested_targets

        global_mode = str(settings["egress_mode"])
        global_probe = str(settings.get("probe_mode") or DEFAULT_PROBE_MODE)
        global_ok_standard = str(
            settings.get("ok_standard") or DEFAULT_OK_STANDARD
        )
        doh_provider = str(settings["doh_provider"])
        if self._workers_override is not None:
            concurrency = self._workers_override
        else:
            configured_concurrency = int(
                settings.get("probe_concurrency")
                or DEFAULT_PROBE_CONCURRENCY
            )
            if (
                configured_concurrency < MIN_PROBE_CONCURRENCY
                or configured_concurrency > MAX_PROBE_CONCURRENCY
            ):
                configured_concurrency = DEFAULT_PROBE_CONCURRENCY
            concurrency = configured_concurrency
        enabled_proxy_urls = self._enabled_proxy_urls()
        frozen_targets: list[dict[str, Any]] = []
        for index, (
            site_id,
            host,
            site_egress,
            site_probe,
            site_probe_path,
            site_ok_standard,
        ) in enumerate(raw_targets):
            effective_mode = resolve_effective_egress(
                global_mode,
                egress_override,
                site_egress,
            )
            effective_probe = resolve_effective_probe_mode(
                global_probe, site_probe
            )
            effective_standard = resolve_effective_ok_standard(
                global_ok_standard, site_ok_standard
            )
            try:
                effective_path = (
                    normalize_probe_path(site_probe_path)
                    or DEFAULT_PROBE_PATH
                )
            except ValueError:
                effective_path = DEFAULT_PROBE_PATH
            proxy_url = ""
            if effective_mode == "proxy":
                if not enabled_proxy_urls:
                    raise InvalidInputError(
                        "解析后需要走拨测代理，但当前没有启用的拨测代理，"
                        "请先在出口配置中添加并启用代理（不会回退直连）"
                    )
                proxy_url = enabled_proxy_urls[index % len(enabled_proxy_urls)]
            frozen_targets.append(
                {
                    "site_id": site_id,
                    "host": host,
                    "egress_mode": effective_mode,
                    "probe_mode": effective_probe,
                    "probe_path": effective_path,
                    "ok_standard": effective_standard,
                    "proxy_url": proxy_url,
                }
            )

        base_mode = resolve_effective_egress(
            global_mode, egress_override, "inherit"
        )
        base_probe = resolve_effective_probe_mode(global_probe, "inherit")
        base_standard = resolve_effective_ok_standard(
            global_ok_standard, "inherit"
        )
        uses_proxy = base_mode == "proxy" or any(
            item["egress_mode"] == "proxy" for item in frozen_targets
        )
        egress = EgressSnapshot(
            mode=base_mode,
            proxy_urls=tuple(enabled_proxy_urls) if uses_proxy else (),
            doh_provider=cast(DoHProvider, doh_provider),
            probe_mode=base_probe,
            ok_standard=base_standard,
        )
        run_id = f"sp-{token_hex(8)}"
        run = ProbeRun(
            run_id=run_id,
            targets=frozen_targets,
            trigger=cast(Trigger, trigger),
            scope=cast(RunScope, scope),
            egress=egress,
            doh_provider=doh_provider,
            started_at=_iso(now),
            egress_override=cast(EgressOverride, egress_override),
            retry_of=retry_of,
            concurrency=concurrency,
            lane=run_lane,
            ok_standard=base_standard,
        )
        return self._launch_run_locked(run, now, settings)

    def _launch_run_locked(
        self,
        run: ProbeRun,
        now: datetime,
        settings: dict[str, Any],
    ) -> dict[str, Any]:
        if (
            run.lane == "batch"
            and self._active is not None
            and self._active.is_active()
        ):
            raise StateConflictError(BATCH_BUSY_MESSAGE)
        conflicts = self._conflicting_hosts_locked(
            [host for _index, _site_id, host in run.targets()]
        )
        if conflicts:
            raise StateConflictError(
                HOST_BUSY_PREFIX + ", ".join(conflicts)
            )
        snapshot = run.snapshot()
        internal_items = [run.item_state(i) for i in range(run.total)]
        self._store.create_run(
            snapshot,
            internal_items,
            run.egress.proxy_urls,
            now,
        )
        self._runs[run.run_id] = run
        if run.lane == "batch":
            self._active = run
            if run.trigger == "scheduled":
                self._next_due_at = _as_utc(now) + timedelta(
                    minutes=int(settings["schedule_interval_minutes"])
                )
            try:
                self._pool.submit(self._run_job, run)
            except Exception as exc:
                error = _safe_error_text(exc, run.egress.proxy_urls)
                run.finish(fatal_error=f"启动拨测失败：{error}")
                self._finalize(run)
                raise
            return snapshot
        self._single_runs[run.run_id] = run
        self._single_queue.append(run.run_id)
        self._dispatch_single_locked()
        return snapshot

    def _run_job(self, run: ProbeRun) -> None:
        fatal_error = ""
        try:
            def on_item_done(index: int) -> None:
                state = run.item_state(index)
                result = state.get("result")
                if isinstance(result, dict):
                    self._store.record_item_done(run.run_id, index, result)

            run_probe_run(
                run,
                self._checker_factory,
                run.concurrency,
                on_item_done,
            )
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
                f"lane={snapshot.get('lane', 'batch')} "
                f"egress_override={snapshot.get('egress_override', 'inherit')} "
                f"retry_of={snapshot.get('retry_of', '')} "
                f"total={snapshot.get('total', 0)} "
                f"ok={counts.get('ok', 0)} "
                f"suspected_suspended={counts.get('suspected_suspended', 0)} "
                f"dns_error={counts.get('dns_error', 0)} "
                f"web_unreachable={counts.get('web_unreachable', 0)} "
                f"http_status_error={counts.get('http_status_error', 0)} "
                f"probe_error={counts.get('probe_error', 0)} "
                f"egress={snapshot.get('egress_mode', '')} "
                f"doh={snapshot.get('doh_provider', '')} "
                f"probe_mode={snapshot.get('probe_mode', '')} "
                f"ok_standard={snapshot.get('ok_standard', '')} "
                f"concurrency={snapshot.get('concurrency', '')}"
            )
            db.audit("site_probe_run", account="", detail=detail)
        except Exception:  # noqa: BLE001 - 审计失败不影响轮次结果
            pass
        self._release_active(run)

    def _release_active(self, run: ProbeRun) -> None:
        with self._lock:
            dispatch_single = False
            if run.lane == "single":
                if self._single_runs.get(run.run_id) is run:
                    del self._single_runs[run.run_id]
                self._single_inflight.discard(run.run_id)
                if run.run_id in self._single_queue:
                    try:
                        self._single_queue.remove(run.run_id)
                    except ValueError:
                        pass
                dispatch_single = True
            elif self._active is run:
                self._active = None
            while len(self._runs) > self._max_terminal_runs:
                oldest_key = next(iter(self._runs))
                oldest = self._runs[oldest_key]
                if not oldest.is_terminal():
                    break
                del self._runs[oldest_key]
            if dispatch_single:
                self._dispatch_single_locked()

    def get_run(self, run_id: str) -> dict[str, Any]:
        with self._lock:
            run = self._runs.get(run_id)
        if run is not None:
            return run.snapshot()
        persisted = self._store.get_persisted_run(run_id)
        if persisted is not None:
            return persisted
        raise NotFoundError(f"拨测轮次不存在: {run_id}")

    def list_runs(
        self,
        *,
        status: str = "",
        q: str = "",
        limit: int = DEFAULT_RUN_LIST_LIMIT,
        offset: int = 0,
        sort: str = "",
        order: str = "",
    ) -> dict[str, Any]:
        status_value = str(status or "").strip()
        if status_value and status_value not in {
            "done",
            "cancelled",
            "failed",
            "interrupted",
        }:
            raise InvalidInputError(f"不支持的轮次状态筛选: {status_value}")
        sort_value = str(sort or "").strip() or "started_at"
        if sort_value not in db.SITE_PROBE_RUN_SORT_FIELDS:
            raise InvalidInputError(f"不支持的轮次排序字段: {sort_value}")
        order_value = str(order or "").strip() or "desc"
        if order_value not in {"asc", "desc"}:
            raise InvalidInputError(f"不支持的轮次排序方向: {order_value}")
        clamped_limit = max(1, min(MAX_RUN_LIST_LIMIT, int(limit)))
        clamped_offset = max(0, int(offset))
        with self._lock:
            return self._store.list_runs(
                status=status_value,
                q=str(q or "").strip(),
                limit=clamped_limit,
                offset=clamped_offset,
                sort=sort_value,
                order=order_value,
            )

    def retry_run(self, run_id: str) -> dict[str, Any]:
        with self._lock:
            memory_run = self._runs.get(run_id)
            if memory_run is not None and memory_run.is_active():
                raise StateConflictError("拨测轮次尚未结束，不能重试")
            frozen: Optional[dict[str, Any]] = self._store.get_run_frozen(run_id)
            if frozen is None and memory_run is not None:
                original = memory_run.snapshot()
                frozen = {
                    "id": original["run_id"],
                    "status": original["status"],
                    "scope": original["scope"],
                    "egress_mode": original["egress_mode"],
                    "egress_override": original.get(
                        "egress_override", "inherit"
                    ),
                    "doh_provider": original["doh_provider"],
                    "probe_mode": original["probe_mode"],
                    "ok_standard": original.get("ok_standard")
                    or memory_run.ok_standard,
                    "concurrency": original.get("concurrency")
                    or memory_run.concurrency,
                    "proxy_urls": list(memory_run.egress.proxy_urls),
                    "items": [
                        {
                            "position": index,
                            **memory_run.item_state(index),
                            "incomplete_reason": str(
                                memory_run.item_state(index).get(
                                    "incomplete_reason", ""
                                )
                            ),
                        }
                        for index in range(memory_run.total)
                    ],
                }
            if frozen is None:
                raise NotFoundError(f"拨测轮次不存在: {run_id}")
            if str(frozen.get("status") or "") in {"running", "cancelling"}:
                raise StateConflictError("拨测轮次尚未结束，不能重试")
            retry_items = [
                item
                for item in frozen.get("items") or []
                if str(item.get("status") or "") == "cancelled"
                or (
                    str(item.get("status") or "") == "done"
                    and str(item.get("verdict") or "") == "probe_error"
                )
            ]
            if not retry_items:
                raise InvalidInputError("没有可重试的探测失败或未完成项")

            existing_site_ids = {
                int(site["id"]) for site in self._store.list_sites()
            }
            frozen_proxy_urls = [
                str(url)
                for url in (frozen.get("proxy_urls") or [])
                if str(url or "").strip()
            ]
            retry_targets: list[dict[str, Any]] = []
            for item in retry_items:
                raw_site_id = item.get("site_id")
                site_id: Optional[int] = (
                    int(raw_site_id) if raw_site_id is not None else None
                )
                if site_id is not None and site_id not in existing_site_ids:
                    site_id = None
                egress_mode = str(item.get("egress_mode") or "direct")
                if egress_mode not in {"direct", "proxy"}:
                    egress_mode = "direct"
                probe_mode = str(
                    item.get("probe_mode")
                    or frozen.get("probe_mode")
                    or DEFAULT_PROBE_MODE
                )
                if probe_mode not in PROBE_MODES:
                    probe_mode = DEFAULT_PROBE_MODE
                probe_path = str(
                    item.get("probe_path") or DEFAULT_PROBE_PATH
                )
                item_standard = str(
                    item.get("ok_standard")
                    or frozen.get("ok_standard")
                    or DEFAULT_OK_STANDARD
                )
                if item_standard not in OK_STANDARDS:
                    item_standard = DEFAULT_OK_STANDARD
                proxy_url = str(item.get("proxy_url") or "")
                if egress_mode == "proxy" and not proxy_url:
                    if frozen_proxy_urls:
                        position = int(item.get("position") or 0)
                        proxy_url = frozen_proxy_urls[
                            position % len(frozen_proxy_urls)
                        ]
                    else:
                        raise InvalidInputError(
                            "原轮次缺少冻结的代理配置，无法重试，请重新发起拨测"
                        )
                retry_targets.append(
                    {
                        "site_id": site_id,
                        "host": str(item.get("host") or ""),
                        "egress_mode": egress_mode,
                        "probe_mode": probe_mode,
                        "probe_path": probe_path,
                        "ok_standard": item_standard,
                        "proxy_url": proxy_url if egress_mode == "proxy" else "",
                    }
                )

            frozen_doh = str(frozen.get("doh_provider") or "cloudflare")
            if frozen_doh not in {"cloudflare", "google"}:
                frozen_doh = "cloudflare"
            frozen_base_mode: EgressMode = (
                "proxy"
                if str(frozen.get("egress_mode") or "direct") == "proxy"
                else "direct"
            )
            frozen_base_probe = str(
                frozen.get("probe_mode") or DEFAULT_PROBE_MODE
            )
            if frozen_base_probe not in PROBE_MODES:
                frozen_base_probe = DEFAULT_PROBE_MODE
            frozen_base_standard = str(
                frozen.get("ok_standard") or DEFAULT_OK_STANDARD
            )
            if frozen_base_standard not in OK_STANDARDS:
                frozen_base_standard = DEFAULT_OK_STANDARD
            frozen_override = str(
                frozen.get("egress_override") or "inherit"
            )
            if frozen_override not in EGRESS_OVERRIDES:
                frozen_override = "inherit"
            frozen_scope = str(frozen.get("scope") or "selected")
            if frozen_scope not in {"all", "selected", "hosts"}:
                frozen_scope = "selected"

            proxy_urls: list[str] = []
            for url in [
                *frozen_proxy_urls,
                *[
                    str(item["proxy_url"])
                    for item in retry_targets
                    if item["proxy_url"]
                ],
            ]:
                if url and url not in proxy_urls:
                    proxy_urls.append(url)
            egress = EgressSnapshot(
                mode=frozen_base_mode,
                proxy_urls=tuple(proxy_urls),
                doh_provider=cast(DoHProvider, frozen_doh),
                probe_mode=cast(ProbeMode, frozen_base_probe),
                ok_standard=cast(OkStandard, frozen_base_standard),
            )
            frozen_concurrency = int(
                frozen.get("concurrency") or LEGACY_PROBE_CONCURRENCY
            )
            if (
                frozen_concurrency < MIN_PROBE_CONCURRENCY
                or frozen_concurrency > MAX_PROBE_CONCURRENCY
            ):
                frozen_concurrency = LEGACY_PROBE_CONCURRENCY
            now = self._now_dt()
            settings = self._store.get_settings()
            retry_lane: RunLane = (
                "single" if len(retry_targets) == 1 else "batch"
            )
            run = ProbeRun(
                run_id=f"sp-{token_hex(8)}",
                targets=retry_targets,
                trigger="manual",
                scope=cast(RunScope, frozen_scope),
                egress=egress,
                doh_provider=frozen_doh,
                started_at=_iso(now),
                egress_override=cast(EgressOverride, frozen_override),
                retry_of=run_id,
                concurrency=frozen_concurrency,
                lane=retry_lane,
                ok_standard=cast(OkStandard, frozen_base_standard),
            )
            return self._launch_run_locked(run, now, settings)

    def cancel_run(self, run_id: str) -> dict[str, Any]:
        with self._lock:
            run = self._runs.get(run_id)
            if run is None:
                persisted = self._store.get_persisted_run(run_id)
                if persisted is None:
                    raise NotFoundError(f"拨测轮次不存在: {run_id}")
                raise StateConflictError("拨测轮次已结束，不能取消")
            if not run.is_active() or not run.request_cancel():
                raise StateConflictError("拨测轮次已结束，不能取消")
            if run.lane == "single" and run_id not in self._single_inflight:
                # 仍在单站 FIFO 排队、尚未派发：直接收敛终态并释放占用。
                run.finish()
                self._finalize(run)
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
            enabled_sites = self._store.list_enabled_sites()
            if not enabled_sites:
                self._next_due_at = current + interval
                return None
            # 仅因与活动单站占用主机重叠而无法启动：不推进到期时间，
            # 由后续 1 秒 tick 在占用释放后自动重试。
            if self._conflicting_hosts_locked(
                [str(site["host"]) for site in enabled_sites]
            ):
                return None
            try:
                snapshot = self._start_run_locked(
                    scope="all",
                    site_ids=[],
                    hosts=[],
                    egress_override="inherit",
                    trigger="scheduled",
                    now=current,
                )
            except InvalidInputError as exc:
                logger.warning("定时拨测本轮跳过：%s", exc.detail)
                self._next_due_at = current + interval
                return None
            except StateConflictError as exc:
                if str(exc.detail).startswith(HOST_BUSY_PREFIX):
                    return None
                self._next_due_at = current + interval
                return None
            return str(snapshot["run_id"])

    def shutdown(self) -> None:
        """停止接受新轮次并取消进行中的执行（测试或重新配置用）。"""
        with self._lock:
            active = self._active
            singles = list(self._single_runs.values())
            self._active = None
            self._single_runs.clear()
            self._single_queue.clear()
            self._single_inflight.clear()
            self._runs.clear()
            self._next_due_at = None
        runs: list[ProbeRun] = []
        if active is not None:
            runs.append(active)
        runs.extend(singles)
        for run in runs:
            if run.is_active():
                run.request_cancel()
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._single_pool.shutdown(wait=False, cancel_futures=True)
