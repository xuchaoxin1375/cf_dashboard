# -*- coding: utf-8 -*-
"""网站拨测历史分析：口径过滤、可用率、时间桶聚合与站点明细组装。

只读 site_probe_runs 与 site_probe_run_items，不写数据库、不写审计、不发起探测。
统计口径见 webui/SITE_PROBE_DESIGN.md 与 webui/API_CONTRACT.md。
"""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from .. import db
from ..errors import InvalidInputError, NotFoundError
from .contracts import (
    ANALYTICS_BUCKET_SECONDS,
    ANALYTICS_MAX_RUN_POINTS,
    ANALYTICS_RANGE_SECONDS,
    ANALYTICS_TRIGGERS,
    DEFAULT_OK_STANDARD,
    DEFAULT_RUN_LIST_LIMIT,
    HISTORY_RETENTION_DAYS,
    MAX_RUN_LIST_LIMIT,
    MAX_TZ_OFFSET_MINUTES,
    MIN_TZ_OFFSET_MINUTES,
    OK_STANDARDS,
    VERDICTS,
)

_INTEGER_PATTERN = re.compile(r"^[+-]?\d+$")


def _as_utc(value: datetime) -> datetime:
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
        return _as_utc(datetime.fromisoformat(text))
    except ValueError:
        return None


def _server_tz_offset_minutes(now: datetime) -> int:
    local = _as_utc(now).astimezone()
    offset = local.utcoffset()
    if offset is None:
        return 0
    return int(offset.total_seconds() // 60)


def parse_range(value: Optional[str]) -> str:
    text = str(value if value is not None else "").strip().lower()
    if not text:
        return "24h"
    if text not in ANALYTICS_RANGE_SECONDS:
        raise InvalidInputError("统计范围仅支持 24h、7d 或 30d")
    return text


def parse_trigger(value: Optional[str]) -> str:
    text = str(value if value is not None else "").strip().lower()
    if not text:
        return "all"
    if text not in ANALYTICS_TRIGGERS:
        raise InvalidInputError("触发筛选仅支持 all、scheduled 或 manual")
    return text


def parse_tz_offset(value: Optional[str], default: int) -> int:
    text = str(value if value is not None else "").strip()
    if not text:
        return default
    if not _INTEGER_PATTERN.match(text):
        raise InvalidInputError("时区偏移必须为整数分钟")
    parsed = int(text)
    if parsed < MIN_TZ_OFFSET_MINUTES or parsed > MAX_TZ_OFFSET_MINUTES:
        raise InvalidInputError(
            f"时区偏移需在 {MIN_TZ_OFFSET_MINUTES} 到 "
            f"{MAX_TZ_OFFSET_MINUTES} 分钟之间"
        )
    return parsed


def _int_value(value: Any, default: int = 0) -> int:
    if isinstance(value, bool):
        return int(value)
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _counts_from_json(raw: Any) -> dict[str, int]:
    parsed: Any = {}
    if isinstance(raw, str) and raw:
        try:
            parsed = json.loads(raw)
        except (TypeError, ValueError):
            parsed = {}
    if not isinstance(parsed, dict):
        parsed = {}
    return {
        key: max(0, _int_value(parsed.get(key, 0), 0)) for key in VERDICTS
    }


def _empty_counts() -> dict[str, int]:
    return {key: 0 for key in VERDICTS}


def _aggregate_counts(target: dict[str, int], counts: dict[str, int]) -> None:
    for key in VERDICTS:
        target[key] += counts.get(key, 0)


def _ok_standard(value: Any) -> str:
    text = str(value or "")
    return text if text in OK_STANDARDS else DEFAULT_OK_STANDARD


def _site_abnormal(counts: dict[str, int]) -> int:
    return (
        counts.get("suspected_suspended", 0)
        + counts.get("dns_error", 0)
        + counts.get("web_unreachable", 0)
        + counts.get("http_status_error", 0)
    )


def _availability(counts: dict[str, int]) -> Optional[float]:
    completed = sum(max(0, counts.get(key, 0)) for key in VERDICTS)
    if completed <= 0:
        return None
    return round(counts.get("ok", 0) / completed, 4)


def _run_metrics(row: dict[str, Any]) -> dict[str, Any]:
    counts = _counts_from_json(row.get("counts_json"))
    started_at = str(row.get("started_at") or "")
    finished_at = str(row.get("finished_at") or "") or started_at
    availability = _availability(counts)
    return {
        "run_id": str(row.get("id", "")),
        "trigger": str(row.get("trigger") or "manual"),
        "started_at": started_at,
        "finished_at": finished_at,
        "ok_standard": _ok_standard(row.get("ok_standard")),
        "elapsed_ms": max(0, _int_value(row.get("elapsed_ms"), 0)),
        "total": max(0, _int_value(row.get("total"), 0)),
        "completed": sum(counts.values()),
        "counts": counts,
        "site_abnormal": _site_abnormal(counts),
        "availability": availability,
        "_valid": availability is not None,
    }


def _public_run_item(metrics: dict[str, Any]) -> dict[str, Any]:
    return {
        "run_id": metrics["run_id"],
        "trigger": metrics["trigger"],
        "started_at": metrics["started_at"],
        "finished_at": metrics["finished_at"],
        "ok_standard": metrics["ok_standard"],
        "elapsed_ms": metrics["elapsed_ms"],
        "total": metrics["total"],
        "completed": metrics["completed"],
        "counts": dict(metrics["counts"]),
        "site_abnormal": metrics["site_abnormal"],
        "availability": metrics["availability"],
    }


def _load_window_runs(
    window_start: datetime,
    window_end: datetime,
    trigger: str,
) -> list[dict[str, Any]]:
    rows = db.list_site_probe_analytics_run_rows(
        _iso(window_start),
        _iso(window_end),
        "" if trigger == "all" else trigger,
    )
    return [_run_metrics(row) for row in rows]


def _summary(runs: list[dict[str, Any]]) -> dict[str, Any]:
    counts = _empty_counts()
    total = 0
    valid_run_count = 0
    for run in runs:
        _aggregate_counts(counts, run["counts"])
        total += run["total"]
        if run["_valid"]:
            valid_run_count += 1
    latest = runs[-1] if runs else None
    return {
        "run_count": len(runs),
        "valid_run_count": valid_run_count,
        "total": total,
        "completed": sum(counts.values()),
        "counts": dict(counts),
        "site_abnormal": _site_abnormal(counts),
        "availability": _availability(counts),
        "latest_run_id": str(latest["run_id"]) if latest else "",
        "latest_run_at": str(latest["started_at"]) if latest else "",
        "latest_availability": latest["availability"] if latest else None,
    }


def _bucket_seconds_for_window(window_seconds: int) -> int:
    for candidate in ANALYTICS_BUCKET_SECONDS:
        if candidate * ANALYTICS_MAX_RUN_POINTS >= window_seconds:
            return candidate
    return ANALYTICS_BUCKET_SECONDS[-1]


def _bucket_floor(
    value: datetime, bucket_seconds: int, tz_offset_minutes: int
) -> datetime:
    offset_seconds = tz_offset_minutes * 60
    local_seconds = math.floor(_as_utc(value).timestamp()) + offset_seconds
    bucket_local = (local_seconds // bucket_seconds) * bucket_seconds
    return datetime.fromtimestamp(
        bucket_local - offset_seconds, tz=timezone.utc
    )


def _bucket_points(
    runs: list[dict[str, Any]],
    *,
    window_start: datetime,
    window_end: datetime,
    bucket_seconds: int,
    tz_offset_minutes: int,
) -> list[dict[str, Any]]:
    first_bucket = _bucket_floor(window_start, bucket_seconds, tz_offset_minutes)
    last_bucket = _bucket_floor(window_end, bucket_seconds, tz_offset_minutes)
    buckets: dict[datetime, dict[str, Any]] = {}
    cursor = first_bucket
    while cursor <= last_bucket:
        buckets[cursor] = {
            "run_count": 0,
            "total": 0,
            "counts": _empty_counts(),
        }
        cursor += timedelta(seconds=bucket_seconds)
    for run in runs:
        started = _parse_iso(run["started_at"])
        if started is None:
            continue
        key = _bucket_floor(started, bucket_seconds, tz_offset_minutes)
        bucket = buckets.get(key)
        if bucket is None:
            continue
        bucket["run_count"] += 1
        bucket["total"] += run["total"]
        _aggregate_counts(bucket["counts"], run["counts"])
    points: list[dict[str, Any]] = []
    for bucket_start in sorted(buckets):
        bucket = buckets[bucket_start]
        counts = bucket["counts"]
        points.append(
            {
                "start": _iso(bucket_start),
                "end": _iso(bucket_start + timedelta(seconds=bucket_seconds)),
                "run_id": "",
                "trigger": "",
                "run_count": bucket["run_count"],
                "total": bucket["total"],
                "completed": sum(counts.values()),
                "counts": dict(counts),
                "site_abnormal": _site_abnormal(counts),
                "availability": _availability(counts),
            }
        )
    return points


def availability(
    *,
    range_value: Optional[str] = "24h",
    trigger: Optional[str] = "all",
    tz_offset_minutes: Optional[str] = None,
    now: datetime,
) -> dict[str, Any]:
    range_key = parse_range(range_value)
    trigger_key = parse_trigger(trigger)
    now_utc = _as_utc(now)
    tz_offset = parse_tz_offset(
        tz_offset_minutes, _server_tz_offset_minutes(now_utc)
    )
    window_seconds = ANALYTICS_RANGE_SECONDS[range_key]
    window_end = now_utc
    window_start = now_utc - timedelta(seconds=window_seconds)
    runs = _load_window_runs(window_start, window_end, trigger_key)
    summary = _summary(runs)
    if len(runs) <= ANALYTICS_MAX_RUN_POINTS:
        granularity = "run"
        bucket_seconds = 0
        points = [
            {
                "start": run["started_at"],
                "end": run["finished_at"],
                "run_id": run["run_id"],
                "trigger": run["trigger"],
                "run_count": 1,
                "total": run["total"],
                "completed": run["completed"],
                "counts": dict(run["counts"]),
                "site_abnormal": run["site_abnormal"],
                "availability": run["availability"],
            }
            for run in runs
        ]
    else:
        granularity = "bucket"
        bucket_seconds = _bucket_seconds_for_window(window_seconds)
        points = _bucket_points(
            runs,
            window_start=window_start,
            window_end=window_end,
            bucket_seconds=bucket_seconds,
            tz_offset_minutes=tz_offset,
        )
    return {
        "range": range_key,
        "trigger": trigger_key,
        "window_start": _iso(window_start),
        "window_end": _iso(window_end),
        "generated_at": _iso(now_utc),
        "timezone_offset_minutes": tz_offset,
        "granularity": granularity,
        "bucket_seconds": bucket_seconds,
        "retention_days": HISTORY_RETENTION_DAYS,
        "points": points,
        "summary": summary,
    }


def runs(
    *,
    range_value: Optional[str] = "24h",
    trigger: Optional[str] = "all",
    limit: int = DEFAULT_RUN_LIST_LIMIT,
    offset: int = 0,
    now: datetime,
) -> dict[str, Any]:
    range_key = parse_range(range_value)
    trigger_key = parse_trigger(trigger)
    clamped_limit = max(1, min(MAX_RUN_LIST_LIMIT, _int_value(limit, 20)))
    clamped_offset = max(0, _int_value(offset, 0))
    now_utc = _as_utc(now)
    window_end = now_utc
    window_start = now_utc - timedelta(
        seconds=ANALYTICS_RANGE_SECONDS[range_key]
    )
    window_runs = _load_window_runs(window_start, window_end, trigger_key)
    ordered = sorted(
        window_runs,
        key=lambda item: (item["started_at"], item["run_id"]),
        reverse=True,
    )
    page = ordered[clamped_offset : clamped_offset + clamped_limit]
    return {
        "items": [_public_run_item(item) for item in page],
        "total": len(ordered),
        "limit": clamped_limit,
        "offset": clamped_offset,
        "window_start": _iso(window_start),
        "window_end": _iso(window_end),
    }


def _in_analytics_scope(row: dict[str, Any]) -> bool:
    return (
        str(row.get("status") or "") == "done"
        and str(row.get("lane") or "") == "batch"
        and str(row.get("scope") or "") == "all"
        and str(row.get("retry_of") or "") == ""
    )


def _parse_result(raw: Any) -> Optional[dict[str, Any]]:
    if not isinstance(raw, str) or not raw:
        return None
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _stage_elapsed_ms(result: dict[str, Any]) -> int:
    total = 0
    dns = result.get("dns")
    if not isinstance(dns, dict):
        dns = {}
    robots = result.get("robots")
    if not isinstance(robots, dict):
        robots = {}
    home = result.get("home")
    if not isinstance(home, dict):
        home = {}

    def _stage_value(stage: dict[str, Any]) -> int:
        value = stage.get("elapsed_ms")
        if isinstance(value, bool):
            return 0
        return max(0, _int_value(value, 0))

    if str(dns.get("status") or "") != "skipped":
        total += _stage_value(dns)
    for stage in (robots, home):
        if not stage.get("skipped"):
            total += _stage_value(stage)
    return total


def _result_elapsed_ms(result: dict[str, Any]) -> int:
    value = result.get("elapsed_ms")
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return _stage_elapsed_ms(result)


def _reasons(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []
    reasons: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        code = str(item.get("code") or "")
        message = str(item.get("message") or "")
        if code or message:
            reasons.append({"code": code, "message": message})
    return reasons


def run_sites(run_id: str) -> dict[str, Any]:
    run_text = str(run_id or "").strip()
    row = db.get_site_probe_run_row(run_text) if run_text else None
    if row is None:
        raise NotFoundError(f"拨测轮次不存在: {run_text}")
    if not _in_analytics_scope(row):
        raise NotFoundError("轮次不属于历史分析口径，仅统计已完成的全量批量轮次")
    run_item = _public_run_item(_run_metrics(row))
    current_hosts = {
        str(site.get("host") or "").lower()
        for site in db.list_site_probe_sites()
    }
    items: list[dict[str, Any]] = []
    for item_row in db.list_site_probe_run_item_rows(run_text):
        status = str(item_row.get("status") or "pending")
        host = str(item_row.get("host") or "")
        verdict = str(item_row.get("verdict") or "")
        item_standard = _ok_standard(item_row.get("ok_standard"))
        reasons: list[dict[str, str]] = []
        elapsed_ms = 0
        if status == "done":
            result = _parse_result(item_row.get("result_json"))
            if result is not None:
                verdict = str(result.get("verdict") or verdict)
                item_standard = _ok_standard(
                    result.get("ok_standard") or item_standard
                )
                reasons = _reasons(result.get("reasons"))
                elapsed_ms = _result_elapsed_ms(result)
        else:
            verdict = ""
        site_id_raw = item_row.get("site_id")
        site_id = (
            int(site_id_raw) if site_id_raw is not None else None
        )
        items.append(
            {
                "site_id": site_id,
                "host": host,
                "in_sites": host.lower() in current_hosts,
                "status": status,
                "verdict": verdict,
                "ok_standard": item_standard,
                "reasons": reasons,
                "elapsed_ms": elapsed_ms,
            }
        )
    return {"run": run_item, "items": items}
