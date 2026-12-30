# -*- coding: utf-8 -*-
"""网站拨测存储门面：调用 db.py 读写，组装站点列表、最新结果与轮次历史。

只负责序列化与视图组装；SQL 集中在 webui/backend/db.py。
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Optional

from .. import db
from .contracts import (
    DEFAULT_DOH_PROVIDER,
    DEFAULT_EGRESS_MODE,
    DEFAULT_OK_STANDARD,
    DEFAULT_PROBE_CONCURRENCY,
    DEFAULT_PROBE_MODE,
    DEFAULT_PROBE_PATH,
    DEFAULT_SCHEDULE_ENABLED,
    DEFAULT_SCHEDULE_INTERVAL_MINUTES,
    DEFAULT_SINGLE_PROBE_CONCURRENCY,
    HISTORY_RETENTION_DAYS,
    INTERRUPTED_ITEM_REASON,
    LEGACY_PROBE_CONCURRENCY,
    OK_STANDARDS,
    VERDICTS,
    VerdictCounts,
)


def _normalize_ok_standard(value: Any) -> str:
    text = str(value or "")
    return text if text in OK_STANDARDS else DEFAULT_OK_STANDARD


def _json_loads(value: Any, fallback: Any) -> Any:
    if not isinstance(value, str) or not value:
        return fallback
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _aggregate_signatures(robots: dict[str, Any], home: dict[str, Any]) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for stage in (robots, home):
        for hit in stage.get("signatures") or []:
            if not isinstance(hit, dict):
                continue
            key = (
                str(hit.get("code", "")),
                str(hit.get("label", "")),
                str(hit.get("source", "")),
            )
            if key not in seen:
                seen.add(key)
                hits.append(
                    {
                        "code": key[0],
                        "label": key[1],
                        "source": key[2] or "body",
                    }
                )
    return hits


def _result_elapsed_ms(result: dict[str, Any]) -> int:
    """按已执行阶段耗时求和；旧结果缺少顶层字段时由此补齐。"""
    dns = result.get("dns")
    robots = result.get("robots")
    home = result.get("home")
    if not isinstance(dns, dict):
        dns = {}
    if not isinstance(robots, dict):
        robots = {}
    if not isinstance(home, dict):
        home = {}
    total = 0

    def _value(stage: dict[str, Any]) -> int:
        try:
            return max(0, int(stage.get("elapsed_ms") or 0))
        except (TypeError, ValueError):
            return 0

    if str(dns.get("status") or "") != "skipped":
        total += _value(dns)
    for stage in (robots, home):
        if not stage.get("skipped"):
            total += _value(stage)
    return total


def _result_from_row(row: dict[str, Any]) -> dict[str, Any]:
    robots = _json_loads(row.get("robots_json"), {})
    home = _json_loads(row.get("home_json"), {})
    if not isinstance(robots, dict):
        robots = {}
    if not isinstance(home, dict):
        home = {}
    result: dict[str, Any] = {
        "site_id": int(row.get("site_id", 0)),
        "host": str(row.get("host", "")),
        "run_id": str(row.get("run_id", "")),
        "trigger": str(row.get("trigger") or "manual"),
        "egress_mode": str(row.get("egress_mode") or "direct"),
        "probe_mode": str(row.get("probe_mode") or DEFAULT_PROBE_MODE),
        "probe_path": str(robots.get("path") or DEFAULT_PROBE_PATH),
        "ok_standard": _normalize_ok_standard(row.get("ok_standard")),
        "checked_at": str(row.get("checked_at", "")),
        "verdict": str(row.get("verdict", "")),
        "reasons": _json_loads(row.get("reasons_json"), []),
        "dns": _json_loads(row.get("dns_json"), {}),
        "robots": robots,
        "home": home,
        "signatures": _aggregate_signatures(robots, home),
    }
    result["elapsed_ms"] = _result_elapsed_ms(result)
    return result


def _result_row_from_result(run_id: str, result: dict[str, Any]) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "site_id": result.get("site_id"),
        "host": str(result.get("host", "")),
        "checked_at": str(result.get("checked_at", "")),
        "verdict": str(result.get("verdict", "")),
        "ok_standard": _normalize_ok_standard(result.get("ok_standard")),
        "reasons_json": _json_dumps(result.get("reasons") or []),
        "dns_json": _json_dumps(result.get("dns") or {}),
        "robots_json": _json_dumps(result.get("robots") or {}),
        "home_json": _json_dumps(result.get("home") or {}),
    }


def _item_retryable(status: str, verdict: str) -> bool:
    if status == "cancelled":
        return True
    return status == "done" and verdict == "probe_error"


def empty_verdict_counts() -> dict[str, int]:
    return {verdict: 0 for verdict in VERDICTS}


class SiteProbeStore:
    """网站拨测持久化门面。"""

    def get_settings(self) -> dict[str, Any]:
        row = db.get_site_probe_settings()
        if row is None:
            return {
                "schedule_enabled": DEFAULT_SCHEDULE_ENABLED,
                "schedule_interval_minutes": DEFAULT_SCHEDULE_INTERVAL_MINUTES,
                "egress_mode": DEFAULT_EGRESS_MODE,
                "doh_provider": DEFAULT_DOH_PROVIDER,
                "probe_mode": DEFAULT_PROBE_MODE,
                "ok_standard": DEFAULT_OK_STANDARD,
                "probe_concurrency": DEFAULT_PROBE_CONCURRENCY,
                "single_probe_concurrency": DEFAULT_SINGLE_PROBE_CONCURRENCY,
                "updated_at": "",
            }
        return {
            "schedule_enabled": bool(row.get("schedule_enabled", False)),
            "schedule_interval_minutes": int(
                row.get("schedule_interval_minutes")
                or DEFAULT_SCHEDULE_INTERVAL_MINUTES
            ),
            "egress_mode": str(row.get("egress_mode") or DEFAULT_EGRESS_MODE),
            "doh_provider": str(row.get("doh_provider") or DEFAULT_DOH_PROVIDER),
            "probe_mode": str(row.get("probe_mode") or DEFAULT_PROBE_MODE),
            "ok_standard": _normalize_ok_standard(row.get("ok_standard")),
            "probe_concurrency": int(
                row.get("probe_concurrency") or DEFAULT_PROBE_CONCURRENCY
            ),
            "single_probe_concurrency": int(
                row.get("single_probe_concurrency")
                or DEFAULT_SINGLE_PROBE_CONCURRENCY
            ),
            "updated_at": str(row.get("updated_at", "")),
        }

    def save_settings(
        self,
        *,
        schedule_enabled: bool,
        schedule_interval_minutes: int,
        egress_mode: str,
        doh_provider: str,
        probe_mode: str,
        updated_at: str,
        ok_standard: str = DEFAULT_OK_STANDARD,
        probe_concurrency: int = DEFAULT_PROBE_CONCURRENCY,
        single_probe_concurrency: int = DEFAULT_SINGLE_PROBE_CONCURRENCY,
    ) -> dict[str, Any]:
        return db.upsert_site_probe_settings(
            schedule_enabled=schedule_enabled,
            schedule_interval_minutes=schedule_interval_minutes,
            egress_mode=egress_mode,
            doh_provider=doh_provider,
            probe_mode=probe_mode,
            ok_standard=ok_standard,
            probe_concurrency=probe_concurrency,
            single_probe_concurrency=single_probe_concurrency,
            updated_at=updated_at,
        )

    def list_proxies(self) -> list[dict[str, Any]]:
        return db.list_site_probe_proxies()

    def save_proxies(
        self, entries: list[dict[str, Any]], updated_at: str
    ) -> list[dict[str, Any]]:
        db.replace_site_probe_proxies(entries, updated_at)
        return db.list_site_probe_proxies()

    def list_sites(self) -> list[dict[str, Any]]:
        return db.list_site_probe_sites()

    def get_site(self, site_id: int) -> Optional[dict[str, Any]]:
        return db.get_site_probe_site(site_id)

    def list_enabled_sites(self) -> list[dict[str, Any]]:
        return [site for site in db.list_site_probe_sites() if site["enabled"]]

    def _build_site_view(
        self,
        site: dict[str, Any],
        latest_row: Optional[dict[str, Any]],
    ) -> dict[str, Any]:
        latest = _result_from_row(latest_row) if latest_row is not None else None
        consecutive = 0
        first_failure_at = ""
        if latest is not None and latest["verdict"] != "ok":
            consecutive, first_failure_at = db.site_probe_consecutive_failures(
                int(site["id"])
            )
        probe_path_override = str(site.get("probe_path_override") or "")
        return {
            "id": int(site["id"]),
            "host": str(site["host"]),
            "note": str(site["note"]),
            "enabled": bool(site["enabled"]),
            "source": str(site.get("source") or "manual"),
            "source_label": str(site.get("source_label") or ""),
            "probe_mode_override": str(
                site.get("probe_mode_override") or "inherit"
            ),
            "probe_path_override": probe_path_override,
            "probe_path": probe_path_override or DEFAULT_PROBE_PATH,
            "ok_standard_override": str(
                site.get("ok_standard_override") or "inherit"
            ),
            "egress_override": str(site.get("egress_override") or "inherit"),
            "created_at": str(site["created_at"]),
            "updated_at": str(site["updated_at"]),
            "latest_result": latest,
            "consecutive_failures": int(consecutive),
            "first_failure_at": first_failure_at,
        }

    def list_site_views(self) -> list[dict[str, Any]]:
        sites = db.list_site_probe_sites()
        latest_rows = db.list_site_probe_latest_result_rows()
        by_site = {int(row["site_id"]): row for row in latest_rows}
        return [
            self._build_site_view(site, by_site.get(int(site["id"])))
            for site in sites
        ]

    def sites_with_latest_result(self) -> set[int]:
        """返回已有最新拨测结果的站点 ID 集合（用于 all 轮次未拨测优先排序）。"""
        return {
            int(row["site_id"])
            for row in db.list_site_probe_latest_result_rows()
            if row.get("site_id") is not None
        }

    def get_site_view(self, site_id: int) -> Optional[dict[str, Any]]:
        site = db.get_site_probe_site(site_id)
        if site is None:
            return None
        rows = db.list_site_probe_result_rows(site_id, 1)
        latest_row = rows[0] if rows else None
        return self._build_site_view(site, latest_row)

    def history(self, site_id: int, limit: int) -> list[dict[str, Any]]:
        rows = db.list_site_probe_result_rows(site_id, limit)
        return [_result_from_row(row) for row in rows]

    @staticmethod
    def _run_summary_from_row(row: dict[str, Any]) -> dict[str, Any]:
        counts_raw = _json_loads(row.get("counts_json"), {})
        if not isinstance(counts_raw, dict):
            counts_raw = {}
        counts = VerdictCounts(
            **{key: int(counts_raw.get(key, 0) or 0) for key in VERDICTS}
        )
        return {
            "run_id": str(row.get("id", "")),
            "trigger": str(row.get("trigger") or "manual"),
            "status": str(row.get("status") or "done"),
            "scope": str(row.get("scope") or "all"),
            "lane": str(row.get("lane") or "batch"),
            "egress_mode": str(row.get("egress_mode") or "direct"),
            "egress_override": str(row.get("egress_override") or "inherit"),
            "retry_of": str(row.get("retry_of") or ""),
            "doh_provider": str(row.get("doh_provider") or "cloudflare"),
            "probe_mode": str(row.get("probe_mode") or DEFAULT_PROBE_MODE),
            "ok_standard": _normalize_ok_standard(row.get("ok_standard")),
            "concurrency": int(
                row.get("concurrency") or LEGACY_PROBE_CONCURRENCY
            ),
            "total": int(row.get("total", 0) or 0),
            "counts": counts.model_dump(),
            "retryable_count": int(row.get("retryable_count", 0) or 0),
            "started_at": str(row.get("started_at", "") or ""),
            "finished_at": str(row.get("finished_at", "") or ""),
            "elapsed_ms": int(row.get("elapsed_ms", 0) or 0),
            "error": str(row.get("error", "") or ""),
        }

    def latest_run_summary(self) -> Optional[dict[str, Any]]:
        row = db.get_latest_site_probe_run()
        if row is None:
            return None
        return self._run_summary_from_row(row)

    def list_runs(
        self,
        *,
        status: str = "",
        q: str = "",
        limit: int = 20,
        offset: int = 0,
        sort: str = "",
        order: str = "",
    ) -> dict[str, Any]:
        rows, total = db.list_site_probe_runs(
            status=status,
            q=q,
            limit=limit,
            offset=offset,
            sort=sort,
            order=order,
        )
        return {
            "items": [self._run_summary_from_row(row) for row in rows],
            "total": int(total),
            "limit": int(limit),
            "offset": int(offset),
        }

    def get_persisted_run(self, run_id: str) -> Optional[dict[str, Any]]:
        row = db.get_site_probe_run_row(run_id)
        if row is None:
            return None
        item_rows = db.list_site_probe_run_item_rows(run_id)
        counts = empty_verdict_counts()
        processed = 0
        retryable_count = 0
        items: list[dict[str, Any]] = []
        for item_row in item_rows:
            status = str(item_row["status"])
            verdict = str(item_row["verdict"] or "")
            item_standard = _normalize_ok_standard(
                item_row.get("ok_standard")
            )
            result: Optional[dict[str, Any]] = None
            if status == "done":
                parsed = _json_loads(item_row["result_json"], None)
                if isinstance(parsed, dict):
                    result = dict(parsed)
                    if not isinstance(result.get("elapsed_ms"), int):
                        result["elapsed_ms"] = _result_elapsed_ms(result)
                    result["ok_standard"] = _normalize_ok_standard(
                        result.get("ok_standard") or item_standard
                    )
                    item_standard = str(result["ok_standard"])
                    verdict = str(parsed.get("verdict") or verdict)
                if verdict in counts:
                    counts[verdict] += 1
                processed += 1
            retryable = _item_retryable(status, verdict)
            if retryable:
                retryable_count += 1
            items.append(
                {
                    "site_id": item_row["site_id"],
                    "host": str(item_row["host"]),
                    "status": status,
                    "verdict": verdict if status == "done" else "",
                    "result": result if status == "done" else None,
                    "egress_mode": str(item_row["egress_mode"] or "direct"),
                    "probe_mode": str(
                        item_row["probe_mode"] or DEFAULT_PROBE_MODE
                    ),
                    "probe_path": str(
                        item_row.get("probe_path") or DEFAULT_PROBE_PATH
                    ),
                    "ok_standard": item_standard,
                    "incomplete_reason": str(
                        item_row["incomplete_reason"] or ""
                    ),
                    "retryable": retryable,
                }
            )
        return {
            "run_id": str(row["id"]),
            "trigger": str(row["trigger"] or "manual"),
            "status": str(row["status"] or "done"),
            "scope": str(row["scope"] or "all"),
            "lane": str(row.get("lane") or "batch"),
            "egress_mode": str(row["egress_mode"] or "direct"),
            "egress_override": str(row["egress_override"] or "inherit"),
            "retry_of": str(row["retry_of"] or ""),
            "doh_provider": str(row["doh_provider"] or "cloudflare"),
            "probe_mode": str(row["probe_mode"] or DEFAULT_PROBE_MODE),
            "ok_standard": _normalize_ok_standard(row.get("ok_standard")),
            "concurrency": int(
                row.get("concurrency") or LEGACY_PROBE_CONCURRENCY
            ),
            "total": int(row["total"] or len(items)),
            "processed": processed,
            "counts": counts,
            "retryable_count": retryable_count,
            "current_hosts": [],
            "items": items,
            "started_at": str(row["started_at"] or ""),
            "finished_at": str(row["finished_at"] or ""),
            "elapsed_ms": int(row["elapsed_ms"] or 0),
            "error": str(row["error"] or ""),
            "can_cancel": False,
        }

    def get_run_frozen(self, run_id: str) -> Optional[dict[str, Any]]:
        """读取重建重试所需的原始冻结数据（含每项代理地址，仅内部使用）。"""
        row = db.get_site_probe_run_row(run_id)
        if row is None:
            return None
        item_rows = db.list_site_probe_run_item_rows(run_id)
        proxy_urls = _json_loads(row.get("proxy_urls_json"), [])
        if not isinstance(proxy_urls, list):
            proxy_urls = []
        row["proxy_urls"] = [
            str(value) for value in proxy_urls if str(value or "").strip()
        ]
        row["items"] = item_rows
        return row

    def last_scheduled_started_at(self) -> str:
        return db.get_last_scheduled_site_probe_started_at()

    def create_run(
        self,
        snapshot: dict[str, Any],
        internal_items: list[dict[str, Any]],
        proxy_urls: tuple[str, ...],
        now: datetime,
    ) -> None:
        counts = snapshot.get("counts") or {}
        counts_payload = {
            key: int(counts.get(key, 0) or 0) for key in VERDICTS
        }
        run_data = {
            "id": str(snapshot["run_id"]),
            "trigger": str(snapshot["trigger"]),
            "status": "running",
            "scope": str(snapshot["scope"]),
            "lane": str(snapshot.get("lane") or "batch"),
            "egress_mode": str(snapshot["egress_mode"]),
            "egress_override": str(
                snapshot.get("egress_override") or "inherit"
            ),
            "retry_of": str(snapshot.get("retry_of") or ""),
            "doh_provider": str(snapshot["doh_provider"]),
            "probe_mode": str(
                snapshot.get("probe_mode") or DEFAULT_PROBE_MODE
            ),
            "ok_standard": _normalize_ok_standard(
                snapshot.get("ok_standard")
            ),
            "concurrency": int(
                snapshot.get("concurrency") or DEFAULT_PROBE_CONCURRENCY
            ),
            "proxy_urls_json": _json_dumps(list(proxy_urls)),
            "total": int(snapshot["total"]),
            "counts_json": _json_dumps(counts_payload),
            "started_at": str(snapshot.get("started_at", "")),
            "finished_at": "",
            "elapsed_ms": 0,
            "error": "",
        }
        item_rows = []
        for position, item in enumerate(internal_items):
            site_id = item.get("site_id")
            item_rows.append(
                {
                    "run_id": run_data["id"],
                    "position": position,
                    "site_id": int(site_id) if site_id is not None else None,
                    "host": str(item["host"]),
                    "status": "pending",
                    "verdict": "",
                    "result_json": "",
                    "egress_mode": str(item.get("egress_mode") or "direct"),
                    "probe_mode": str(
                        item.get("probe_mode") or DEFAULT_PROBE_MODE
                    ),
                    "probe_path": str(
                        item.get("probe_path") or DEFAULT_PROBE_PATH
                    ),
                    "ok_standard": _normalize_ok_standard(
                        item.get("ok_standard")
                    ),
                    "proxy_url": str(item.get("proxy_url") or ""),
                    "incomplete_reason": "",
                }
            )
        db.create_site_probe_run(run_data, item_rows)

    def record_item_done(
        self,
        run_id: str,
        position: int,
        result: dict[str, Any],
    ) -> None:
        # 逐项完成先落运行项快照；站点最新结果与历史统一在终态落库时写入，
        # 避免终态写库失败时留下与轮次状态不一致的半成品。
        db.save_site_probe_item_done(
            run_id,
            position,
            verdict=str(result.get("verdict") or ""),
            result_json=_json_dumps(result),
            result_row=None,
        )

    def save_terminal_run(
        self, snapshot: dict[str, Any], now: datetime
    ) -> None:
        """把终态快照、逐项快照与已完成站点结果写入 SQLite 并清理过期历史。"""
        run_id = str(snapshot["run_id"])
        existing_run = db.get_site_probe_run_row(run_id)
        existing_items = {
            int(row["position"]): row
            for row in db.list_site_probe_run_item_rows(run_id)
        }
        counts = snapshot.get("counts") or {}
        counts_payload = {
            key: int(counts.get(key, 0) or 0) for key in VERDICTS
        }
        run_data = {
            "id": run_id,
            "trigger": str(snapshot["trigger"]),
            "status": str(snapshot["status"]),
            "scope": str(snapshot["scope"]),
            "lane": str(snapshot.get("lane") or "batch"),
            "egress_mode": str(snapshot["egress_mode"]),
            "egress_override": str(
                snapshot.get("egress_override") or "inherit"
            ),
            "retry_of": str(snapshot.get("retry_of") or ""),
            "doh_provider": str(snapshot["doh_provider"]),
            "probe_mode": str(
                snapshot.get("probe_mode") or DEFAULT_PROBE_MODE
            ),
            "ok_standard": _normalize_ok_standard(
                snapshot.get("ok_standard")
                or (existing_run or {}).get("ok_standard")
            ),
            "concurrency": int(
                snapshot.get("concurrency")
                or (existing_run or {}).get("concurrency")
                or LEGACY_PROBE_CONCURRENCY
            ),
            "proxy_urls_json": str(
                (existing_run or {}).get("proxy_urls_json") or "[]"
            ),
            "total": int(snapshot["total"]),
            "counts_json": _json_dumps(counts_payload),
            "started_at": str(snapshot.get("started_at", "")),
            "finished_at": str(snapshot.get("finished_at", "")),
            "elapsed_ms": int(snapshot.get("elapsed_ms", 0) or 0),
            "error": str(snapshot.get("error", "") or ""),
        }
        item_rows: list[dict[str, Any]] = []
        results: list[dict[str, Any]] = []
        for position, item in enumerate(snapshot.get("items") or []):
            existing = existing_items.get(position, {})
            status = str(item.get("status") or "cancelled")
            result = item.get("result") if status == "done" else None
            if not isinstance(result, dict):
                result = None
            verdict = str(
                item.get("verdict") or (result or {}).get("verdict") or ""
            )
            item_standard = _normalize_ok_standard(
                item.get("ok_standard")
                or (result or {}).get("ok_standard")
                or existing.get("ok_standard")
            )
            if result is not None:
                result = dict(result)
                result["ok_standard"] = _normalize_ok_standard(
                    result.get("ok_standard") or item_standard
                )
                item_standard = str(result["ok_standard"])
            site_id = item.get("site_id")
            item_rows.append(
                {
                    "position": position,
                    "site_id": int(site_id)
                    if site_id is not None
                    else None,
                    "host": str(item.get("host", "")),
                    "status": status,
                    "verdict": verdict if status == "done" else "",
                    "result_json": _json_dumps(result) if result else "",
                    "egress_mode": str(
                        item.get("egress_mode")
                        or existing.get("egress_mode")
                        or "direct"
                    ),
                    "probe_mode": str(
                        item.get("probe_mode")
                        or existing.get("probe_mode")
                        or DEFAULT_PROBE_MODE
                    ),
                    "probe_path": str(
                        item.get("probe_path")
                        or existing.get("probe_path")
                        or DEFAULT_PROBE_PATH
                    ),
                    "ok_standard": item_standard,
                    "proxy_url": str(existing.get("proxy_url") or ""),
                    "incomplete_reason": str(
                        item.get("incomplete_reason") or ""
                    )
                    if status != "done"
                    else "",
                }
            )
            if result is not None and site_id is not None:
                results.append(_result_row_from_result(run_id, result))
        cutoff = (
            now - timedelta(days=HISTORY_RETENTION_DAYS)
        ).isoformat(timespec="milliseconds")
        db.finalize_site_probe_run(run_data, item_rows, results, cutoff)

    def recover_interrupted_runs(self, now: datetime) -> int:
        recovered_at = now.isoformat(timespec="milliseconds")
        cutoff = (
            now - timedelta(days=HISTORY_RETENTION_DAYS)
        ).isoformat(timespec="milliseconds")
        return db.recover_interrupted_site_probe_runs(
            recovered_at, cutoff, INTERRUPTED_ITEM_REASON
        )
