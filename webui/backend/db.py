# -*- coding: utf-8 -*-
"""持久化：标准库 sqlite3（WAL），库文件放账号配置同目录 cf_web.db。

表：
- jobs_history：终态 upsert，供任务页历史查询。
- audit_log：execute 提交与单条增删改审计。
- zone_directory_accounts：跨账号域名目录的按账号快照与最近尝试状态。
- zone_directory_settings：域名目录自动拉取开关、间隔与同步速度的单行设置。
- site_probe_sites / site_probe_runs / site_probe_results / site_probe_settings /
  site_probe_proxies：网站拨测站点清单、终态轮次、逐站结果、单行设置与拨测代理。

旧库迁移：缺列则 ALTER TABLE 补列，数据保留（回归 no such column: kind）。
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any

_lock = threading.Lock()
_db_path: str = ""

JOBS_COLUMNS = [
    ("id", "TEXT PRIMARY KEY"),
    ("mode", "TEXT"),
    ("status", "TEXT"),
    ("label", "TEXT"),
    ("accounts", "TEXT"),
    ("exit_code", "INTEGER"),
    ("created_at", "TEXT"),
    ("finished_at", "TEXT"),
]

AUDIT_COLUMNS = [
    ("id", "INTEGER PRIMARY KEY AUTOINCREMENT"),
    ("ts", "TEXT"),
    ("kind", "TEXT"),
    ("account", "TEXT"),
    ("detail", "TEXT"),
]

ZONE_DIRECTORY_COLUMNS = [
    ("account", "TEXT PRIMARY KEY"),
    ("config_fingerprint", "TEXT"),
    ("zones_json", "TEXT"),
    ("zone_count", "INTEGER"),
    ("synced_at", "TEXT"),
    ("last_attempt_at", "TEXT"),
    ("last_error", "TEXT"),
]

ZONE_DIRECTORY_SETTINGS_COLUMNS = [
    ("id", "INTEGER PRIMARY KEY CHECK (id = 1)"),
    ("auto_sync_enabled", "INTEGER NOT NULL DEFAULT 0"),
    ("auto_sync_interval_minutes", "INTEGER NOT NULL DEFAULT 60"),
    ("sync_account_workers", "INTEGER NOT NULL DEFAULT 8"),
    ("sync_request_interval", "REAL NOT NULL DEFAULT 0.5"),
    ("updated_at", "TEXT NOT NULL DEFAULT ''"),
]


def db_path_for_config(config_path: str) -> str:
    parent = os.path.dirname(os.path.abspath(config_path))
    return os.path.join(parent, "cf_web.db")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_table(
    conn: sqlite3.Connection, table: str, columns: list[tuple[str, str]]
) -> None:
    existing: set[str] = set()
    try:
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
        existing = {str(r["name"]) for r in rows}
    except sqlite3.OperationalError:
        existing = set()
    if not existing:
        defs = ", ".join(
            f"{name} {ddl}" if "PRIMARY KEY" in ddl else f"{name} {ddl}"
            for name, ddl in columns
        )
        # 主键列定义已含类型，直接拼接
        conn.execute(f"CREATE TABLE IF NOT EXISTS {table} ({defs})")
        return
    for name, ddl in columns:
        if name not in existing:
            coltype = ddl.replace(" PRIMARY KEY", "")
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {coltype}")


def _ensure_column(
    conn: sqlite3.Connection, table: str, name: str, ddl: str
) -> None:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    existing = {str(r["name"]) for r in rows}
    if name not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def _ensure_site_probe_tables(conn: sqlite3.Connection) -> None:
    """增量创建网站拨测表与索引，并补充新增列。"""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS site_probe_sites ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, host TEXT NOT NULL UNIQUE,"
        " note TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1,"
        " created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT '')"
    )
    _ensure_column(
        conn, "site_probe_sites", "source",
        "TEXT NOT NULL DEFAULT 'manual'",
    )
    _ensure_column(
        conn, "site_probe_sites", "source_label",
        "TEXT NOT NULL DEFAULT ''",
    )
    _ensure_column(
        conn, "site_probe_sites", "probe_mode_override",
        "TEXT NOT NULL DEFAULT 'inherit'",
    )
    _ensure_column(
        conn, "site_probe_sites", "probe_path_override",
        "TEXT NOT NULL DEFAULT ''",
    )
    _ensure_column(
        conn, "site_probe_sites", "egress_override",
        "TEXT NOT NULL DEFAULT 'inherit'",
    )
    _ensure_column(
        conn, "site_probe_sites", "ok_standard_override",
        "TEXT NOT NULL DEFAULT 'inherit'",
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS site_probe_runs ("
        "id TEXT PRIMARY KEY, trigger TEXT NOT NULL, status TEXT NOT NULL,"
        " scope TEXT NOT NULL, lane TEXT NOT NULL DEFAULT 'batch',"
        " egress_mode TEXT NOT NULL, doh_provider TEXT NOT NULL,"
        " probe_mode TEXT NOT NULL DEFAULT 'minimal',"
        " ok_standard TEXT NOT NULL DEFAULT 'any_http',"
        " concurrency INTEGER NOT NULL DEFAULT 32,"
        " total INTEGER NOT NULL, counts_json TEXT NOT NULL,"
        " started_at TEXT NOT NULL, finished_at TEXT NOT NULL,"
        " elapsed_ms INTEGER NOT NULL, error TEXT NOT NULL DEFAULT '')"
    )
    _ensure_column(
        conn, "site_probe_runs", "lane", "TEXT NOT NULL DEFAULT 'batch'"
    )
    _ensure_column(
        conn, "site_probe_runs", "probe_mode",
        "TEXT NOT NULL DEFAULT 'minimal'",
    )
    _ensure_column(
        conn, "site_probe_runs", "ok_standard",
        "TEXT NOT NULL DEFAULT 'any_http'",
    )
    _ensure_column(
        conn, "site_probe_runs", "egress_override",
        "TEXT NOT NULL DEFAULT 'inherit'",
    )
    _ensure_column(
        conn, "site_probe_runs", "retry_of",
        "TEXT NOT NULL DEFAULT ''",
    )
    _ensure_column(
        conn, "site_probe_runs", "proxy_urls_json",
        "TEXT NOT NULL DEFAULT '[]'",
    )
    run_columns = {
        str(row["name"])
        for row in conn.execute("PRAGMA table_info(site_probe_runs)").fetchall()
    }
    if "concurrency" not in run_columns:
        conn.execute(
            "ALTER TABLE site_probe_runs ADD COLUMN concurrency"
            " INTEGER NOT NULL DEFAULT 4"
        )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_site_probe_runs_started_at"
        " ON site_probe_runs(started_at)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS site_probe_run_items ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,"
        " position INTEGER NOT NULL, site_id INTEGER, host TEXT NOT NULL,"
        " status TEXT NOT NULL, verdict TEXT NOT NULL DEFAULT '',"
        " result_json TEXT NOT NULL DEFAULT '',"
        " egress_mode TEXT NOT NULL DEFAULT 'direct',"
        " probe_mode TEXT NOT NULL DEFAULT 'minimal',"
        " probe_path TEXT NOT NULL DEFAULT '/robots.txt',"
        " ok_standard TEXT NOT NULL DEFAULT 'any_http',"
        " proxy_url TEXT NOT NULL DEFAULT '',"
        " incomplete_reason TEXT NOT NULL DEFAULT '',"
        " UNIQUE(run_id, position))"
    )
    _ensure_column(
        conn, "site_probe_run_items", "probe_mode",
        "TEXT NOT NULL DEFAULT 'minimal'",
    )
    _ensure_column(
        conn, "site_probe_run_items", "probe_path",
        "TEXT NOT NULL DEFAULT '/robots.txt'",
    )
    _ensure_column(
        conn, "site_probe_run_items", "ok_standard",
        "TEXT NOT NULL DEFAULT 'any_http'",
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_site_probe_run_items_run"
        " ON site_probe_run_items(run_id, position)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_site_probe_run_items_host"
        " ON site_probe_run_items(host)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS site_probe_results ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,"
        " site_id INTEGER NOT NULL, host TEXT NOT NULL, checked_at TEXT NOT NULL,"
        " verdict TEXT NOT NULL, ok_standard TEXT NOT NULL DEFAULT 'any_http',"
        " reasons_json TEXT NOT NULL, dns_json TEXT NOT NULL,"
        " robots_json TEXT NOT NULL, home_json TEXT NOT NULL)"
    )
    _ensure_column(
        conn, "site_probe_results", "ok_standard",
        "TEXT NOT NULL DEFAULT 'any_http'",
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_site_probe_results_site_time"
        " ON site_probe_results(site_id, checked_at DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_site_probe_results_run"
        " ON site_probe_results(run_id)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS site_probe_settings ("
        "id INTEGER PRIMARY KEY CHECK (id = 1),"
        " schedule_enabled INTEGER NOT NULL DEFAULT 0,"
        " schedule_interval_minutes INTEGER NOT NULL DEFAULT 60,"
        " egress_mode TEXT NOT NULL DEFAULT 'direct',"
        " doh_provider TEXT NOT NULL DEFAULT 'cloudflare',"
        " probe_mode TEXT NOT NULL DEFAULT 'minimal',"
        " ok_standard TEXT NOT NULL DEFAULT 'any_http',"
        " probe_concurrency INTEGER NOT NULL DEFAULT 32,"
        " single_probe_concurrency INTEGER NOT NULL DEFAULT 4,"
        " updated_at TEXT NOT NULL DEFAULT '')"
    )
    _ensure_column(
        conn, "site_probe_settings", "probe_mode",
        "TEXT NOT NULL DEFAULT 'minimal'",
    )
    _ensure_column(
        conn, "site_probe_settings", "ok_standard",
        "TEXT NOT NULL DEFAULT 'any_http'",
    )
    _ensure_column(
        conn, "site_probe_settings", "single_probe_concurrency",
        "INTEGER NOT NULL DEFAULT 4",
    )
    settings_columns = {
        str(row["name"])
        for row in conn.execute(
            "PRAGMA table_info(site_probe_settings)"
        ).fetchall()
    }
    if "probe_concurrency" not in settings_columns:
        conn.execute(
            "ALTER TABLE site_probe_settings ADD COLUMN probe_concurrency"
            " INTEGER NOT NULL DEFAULT 32"
        )
        # 一次性迁移旧默认 head 为新的轻量默认 minimal；单站覆盖保留。
        conn.execute(
            "UPDATE site_probe_settings SET probe_mode='minimal'"
            " WHERE probe_mode='head'"
        )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS site_probe_proxies ("
        "id TEXT PRIMARY KEY, url TEXT NOT NULL UNIQUE,"
        " enabled INTEGER NOT NULL DEFAULT 1,"
        " position INTEGER NOT NULL DEFAULT 0,"
        " created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT '')"
    )


def _create_jobs_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS jobs_history ("
        "id TEXT PRIMARY KEY, mode TEXT, status TEXT, label TEXT, accounts TEXT,"
        " exit_code INTEGER, created_at TEXT, finished_at TEXT)"
    )


def _ensure_jobs_table(conn: sqlite3.Connection) -> None:
    """迁移旧版以 job_id 为主键的 jobs_history，再补齐当前列。

    旧库把主键命名为 job_id，并在后续版本中增量补过 id/mode 列；这种表
    无法用 ON CONFLICT(id) 写入。这里重建为当前 schema，并保留历史数据。
    """
    rows = conn.execute("PRAGMA table_info(jobs_history)").fetchall()
    columns = {str(r["name"]) for r in rows}
    if not columns:
        _create_jobs_table(conn)
        return
    if "job_id" in columns:
        conn.execute("ALTER TABLE jobs_history RENAME TO jobs_history_old")
        _create_jobs_table(conn)
        id_expr = "COALESCE(NULLIF(id, ''), job_id)" if "id" in columns else "job_id"
        if "mode" in columns and "kind" in columns:
            mode_expr = "COALESCE(NULLIF(mode, ''), kind)"
        elif "mode" in columns:
            mode_expr = "mode"
        elif "kind" in columns:
            mode_expr = "kind"
        else:
            mode_expr = "''"
        status_expr = "status" if "status" in columns else "''"
        label_expr = "label" if "label" in columns else "''"
        exit_expr = "exit_code" if "exit_code" in columns else "NULL"
        created_expr = "created_at" if "created_at" in columns else "''"
        finished_expr = "finished_at" if "finished_at" in columns else "''"
        conn.execute(
            "INSERT INTO jobs_history"
            "(id, mode, status, label, accounts, exit_code, created_at, finished_at)"
            f" SELECT {id_expr}, {mode_expr}, {status_expr}, {label_expr}, '',"
            f" {exit_expr}, {created_expr}, {finished_expr} FROM jobs_history_old"
        )
        conn.execute("DROP TABLE jobs_history_old")
        return
    _ensure_table(conn, "jobs_history", JOBS_COLUMNS)


def init_db(config_path: str) -> str:
    """初始化库文件并执行迁移，返回库路径。"""
    global _db_path
    _db_path = db_path_for_config(config_path)
    with _lock:
        conn = _connect()
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            _ensure_jobs_table(conn)
            _ensure_table(conn, "audit_log", AUDIT_COLUMNS)
            _ensure_table(conn, "zone_directory_accounts", ZONE_DIRECTORY_COLUMNS)
            _ensure_table(
                conn,
                "zone_directory_settings",
                ZONE_DIRECTORY_SETTINGS_COLUMNS,
            )
            _ensure_site_probe_tables(conn)
            conn.commit()
        finally:
            conn.close()
    return _db_path


def _require_db() -> str:
    if not _db_path:
        raise RuntimeError("db 未初始化")
    return _db_path


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def upsert_history(entry: dict[str, Any]) -> None:
    """终态 upsert：同 id 覆盖，保证历史只有一条终态。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_jobs_table(conn)
            conn.execute(
                "INSERT INTO jobs_history(id, mode, status, label, accounts, exit_code, created_at, finished_at)"
                " VALUES(?,?,?,?,?,?,?,?)"
                " ON CONFLICT(id) DO UPDATE SET mode=excluded.mode, status=excluded.status,"
                " label=excluded.label, accounts=excluded.accounts, exit_code=excluded.exit_code,"
                " finished_at=excluded.finished_at",
                (
                    str(entry.get("id", "")),
                    str(entry.get("mode", "")),
                    str(entry.get("status", "")),
                    str(entry.get("label", "")),
                    str(entry.get("accounts", "")),
                    entry.get("exit_code"),
                    str(entry.get("created_at", "")),
                    str(entry.get("finished_at", "")),
                ),
            )
            conn.commit()
        finally:
            conn.close()


def list_history(limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_jobs_table(conn)
            rows = conn.execute(
                "SELECT id, mode, status, label, accounts, exit_code, created_at, finished_at"
                " FROM jobs_history ORDER BY finished_at DESC LIMIT ? OFFSET ?",
                (max(1, limit), max(0, offset)),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def count_history() -> int:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_jobs_table(conn)
            row = conn.execute("SELECT COUNT(*) AS n FROM jobs_history").fetchone()
            return int(row["n"] if row is not None else 0)
        finally:
            conn.close()


def audit(kind: str, account: str = "", detail: str = "") -> None:
    """记录审计行；kind 如 execute/single_create/single_delete。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_table(conn, "audit_log", AUDIT_COLUMNS)
            conn.execute(
                "INSERT INTO audit_log(ts, kind, account, detail) VALUES(?,?,?,?)",
                (utc_now(), kind, account, detail),
            )
            conn.commit()
        finally:
            conn.close()


def list_audit(limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_table(conn, "audit_log", AUDIT_COLUMNS)
            rows = conn.execute(
                "SELECT id, ts, kind, account, detail FROM audit_log"
                " ORDER BY id DESC LIMIT ? OFFSET ?",
                (max(1, limit), max(0, offset)),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def count_audit() -> int:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_table(conn, "audit_log", AUDIT_COLUMNS)
            row = conn.execute("SELECT COUNT(*) AS n FROM audit_log").fetchone()
            return int(row["n"] if row is not None else 0)
        finally:
            conn.close()


def load_zone_directory_rows() -> list[dict[str, Any]]:
    """读取全部账号目录快照行；无记录返回空列表。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_table(conn, "zone_directory_accounts", ZONE_DIRECTORY_COLUMNS)
            rows = conn.execute(
                "SELECT account, config_fingerprint, zones_json, zone_count,"
                " synced_at, last_attempt_at, last_error"
                " FROM zone_directory_accounts ORDER BY account"
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()


def upsert_zone_directory_snapshot(entry: dict[str, Any]) -> None:
    """写入账号目录快照或最近尝试状态。

    synced_at 非空表示完整快照，覆盖 zones_json/zone_count/synced_at；
    synced_at 为空时只更新最近尝试时间与错误，保留已有成功快照。
    """
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_table(conn, "zone_directory_accounts", ZONE_DIRECTORY_COLUMNS)
            conn.execute(
                "INSERT INTO zone_directory_accounts("
                "account, config_fingerprint, zones_json, zone_count,"
                " synced_at, last_attempt_at, last_error"
                ") VALUES(?,?,?,?,?,?,?)"
                " ON CONFLICT(account) DO UPDATE SET"
                " config_fingerprint=excluded.config_fingerprint,"
                " zones_json=CASE WHEN excluded.synced_at != ''"
                " THEN excluded.zones_json ELSE zone_directory_accounts.zones_json END,"
                " zone_count=CASE WHEN excluded.synced_at != ''"
                " THEN excluded.zone_count ELSE zone_directory_accounts.zone_count END,"
                " synced_at=CASE WHEN excluded.synced_at != ''"
                " THEN excluded.synced_at ELSE zone_directory_accounts.synced_at END,"
                " last_attempt_at=excluded.last_attempt_at,"
                " last_error=excluded.last_error",
                (
                    str(entry.get("account", "")),
                    str(entry.get("config_fingerprint", "")),
                    str(entry.get("zones_json", "[]")),
                    int(entry.get("zone_count", 0) or 0),
                    str(entry.get("synced_at", "")),
                    str(entry.get("last_attempt_at", "")),
                    str(entry.get("last_error", "")),
                ),
            )
            conn.commit()
        finally:
            conn.close()


def delete_zone_directory_account(account: str) -> None:
    """删除单个账号的目录快照行。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_table(conn, "zone_directory_accounts", ZONE_DIRECTORY_COLUMNS)
            conn.execute(
                "DELETE FROM zone_directory_accounts WHERE account=?",
                (str(account),),
            )
            conn.commit()
        finally:
            conn.close()


def delete_zone_directory_accounts_except(accounts: list[str]) -> None:
    """删除不在保留列表中的账号目录快照行。"""
    _require_db()
    keep = [str(name) for name in accounts]
    with _lock:
        conn = _connect()
        try:
            _ensure_table(conn, "zone_directory_accounts", ZONE_DIRECTORY_COLUMNS)
            if not keep:
                conn.execute("DELETE FROM zone_directory_accounts")
            else:
                placeholders = ",".join("?" for _ in keep)
                conn.execute(
                    f"DELETE FROM zone_directory_accounts WHERE account NOT IN ({placeholders})",
                    keep,
                )
            conn.commit()
        finally:
            conn.close()


def get_zone_directory_settings() -> dict[str, Any] | None:
    """读取目录自动拉取设置单行；无记录返回 None。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_table(
                conn,
                "zone_directory_settings",
                ZONE_DIRECTORY_SETTINGS_COLUMNS,
            )
            row = conn.execute(
                "SELECT auto_sync_enabled, auto_sync_interval_minutes,"
                " sync_account_workers, sync_request_interval, updated_at"
                " FROM zone_directory_settings WHERE id = 1"
            ).fetchone()
            if row is None:
                return None
            return {
                "auto_sync_enabled": bool(row["auto_sync_enabled"]),
                "auto_sync_interval_minutes": int(
                    row["auto_sync_interval_minutes"]
                ),
                "sync_account_workers": int(row["sync_account_workers"]),
                "sync_request_interval": float(row["sync_request_interval"]),
                "updated_at": str(row["updated_at"] or ""),
            }
        finally:
            conn.close()


def upsert_zone_directory_settings(
    *,
    auto_sync_enabled: bool,
    auto_sync_interval_minutes: int,
    sync_account_workers: int,
    sync_request_interval: float,
    updated_at: str,
) -> dict[str, Any]:
    """写入目录自动拉取与同步速度设置单行并返回保存值。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_table(
                conn,
                "zone_directory_settings",
                ZONE_DIRECTORY_SETTINGS_COLUMNS,
            )
            conn.execute(
                "INSERT INTO zone_directory_settings("
                "id, auto_sync_enabled, auto_sync_interval_minutes,"
                " sync_account_workers, sync_request_interval, updated_at"
                ") VALUES(1,?,?,?,?,?)"
                " ON CONFLICT(id) DO UPDATE SET"
                " auto_sync_enabled=excluded.auto_sync_enabled,"
                " auto_sync_interval_minutes=excluded.auto_sync_interval_minutes,"
                " sync_account_workers=excluded.sync_account_workers,"
                " sync_request_interval=excluded.sync_request_interval,"
                " updated_at=excluded.updated_at",
                (
                    1 if auto_sync_enabled else 0,
                    int(auto_sync_interval_minutes),
                    int(sync_account_workers),
                    float(sync_request_interval),
                    str(updated_at or ""),
                ),
            )
            conn.commit()
            return {
                "auto_sync_enabled": bool(auto_sync_enabled),
                "auto_sync_interval_minutes": int(auto_sync_interval_minutes),
                "sync_account_workers": int(sync_account_workers),
                "sync_request_interval": float(sync_request_interval),
                "updated_at": str(updated_at or ""),
            }
        finally:
            conn.close()


def delete_zone_directory_settings() -> None:
    """删除目录自动拉取设置单行（恢复默认值用）。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_table(
                conn,
                "zone_directory_settings",
                ZONE_DIRECTORY_SETTINGS_COLUMNS,
            )
            conn.execute("DELETE FROM zone_directory_settings WHERE id = 1")
            conn.commit()
        finally:
            conn.close()


# ---- 网站拨测存储 ----


_SITE_PROBE_SITE_COLUMNS = (
    "id, host, note, enabled, source, source_label,"
    " probe_mode_override, probe_path_override, ok_standard_override,"
    " egress_override, created_at, updated_at"
)


def _site_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "host": str(row["host"]),
        "note": str(row["note"] or ""),
        "enabled": bool(row["enabled"]),
        "source": str(row["source"] or "manual"),
        "source_label": str(row["source_label"] or ""),
        "probe_mode_override": str(
            row["probe_mode_override"] or "inherit"
        ),
        "probe_path_override": str(row["probe_path_override"] or ""),
        "ok_standard_override": str(
            row["ok_standard_override"] or "inherit"
        ),
        "egress_override": str(row["egress_override"] or "inherit"),
        "created_at": str(row["created_at"] or ""),
        "updated_at": str(row["updated_at"] or ""),
    }


def list_site_probe_sites() -> list[dict[str, Any]]:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            rows = conn.execute(
                f"SELECT {_SITE_PROBE_SITE_COLUMNS}"
                " FROM site_probe_sites ORDER BY id ASC"
            ).fetchall()
            return [_site_row(row) for row in rows]
        finally:
            conn.close()


def get_site_probe_site(site_id: int) -> dict[str, Any] | None:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            row = conn.execute(
                f"SELECT {_SITE_PROBE_SITE_COLUMNS}"
                " FROM site_probe_sites WHERE id=?",
                (int(site_id),),
            ).fetchone()
            return _site_row(row) if row is not None else None
        finally:
            conn.close()


def insert_site_probe_site(
    host: str,
    note: str,
    enabled: bool,
    created_at: str,
    updated_at: str,
    source: str = "manual",
    source_label: str = "",
) -> dict[str, Any] | None:
    """插入单个站点；主机名重复返回 None。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            cursor = conn.execute(
                "INSERT INTO site_probe_sites("
                "host, note, enabled, source, source_label,"
                " created_at, updated_at) VALUES(?,?,?,?,?,?,?)",
                (
                    host,
                    note,
                    1 if enabled else 0,
                    source or "manual",
                    source_label,
                    created_at,
                    updated_at,
                ),
            )
            site_id = int(cursor.lastrowid or 0)
            conn.commit()
            return {
                "id": site_id,
                "host": host,
                "note": note,
                "enabled": bool(enabled),
                "source": source or "manual",
                "source_label": source_label,
                "probe_mode_override": "inherit",
                "probe_path_override": "",
                "ok_standard_override": "inherit",
                "egress_override": "inherit",
                "created_at": created_at,
                "updated_at": updated_at,
            }
        except sqlite3.IntegrityError:
            conn.rollback()
            return None
        finally:
            conn.close()


def insert_site_probe_sites(
    hosts: list[str],
    created_at: str,
    updated_at: str,
    source: str = "manual",
    source_label: str = "",
) -> int:
    """批量插入主机名，已存在条目忽略；返回实际新增数量。"""
    if not hosts:
        return 0
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            inserted = 0
            for host in hosts:
                cursor = conn.execute(
                    "INSERT OR IGNORE INTO site_probe_sites("
                    "host, note, enabled, source, source_label,"
                    " created_at, updated_at) VALUES(?,?,?,?,?,?,?)",
                    (
                        host,
                        "",
                        1,
                        source or "manual",
                        source_label,
                        created_at,
                        updated_at,
                    ),
                )
                inserted += max(0, int(cursor.rowcount))
            conn.commit()
            return inserted
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def update_site_probe_site(
    site_id: int,
    *,
    note: str | None,
    enabled: bool | None,
    updated_at: str,
    probe_mode_override: str | None = None,
    probe_path_override: str | None = None,
    ok_standard_override: str | None = None,
    egress_override: str | None = None,
) -> dict[str, Any] | None:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            sets: list[str] = ["updated_at=?"]
            params: list[Any] = [updated_at]
            if note is not None:
                sets.append("note=?")
                params.append(note)
            if enabled is not None:
                sets.append("enabled=?")
                params.append(1 if enabled else 0)
            if probe_mode_override is not None:
                sets.append("probe_mode_override=?")
                params.append(probe_mode_override)
            if probe_path_override is not None:
                sets.append("probe_path_override=?")
                params.append(probe_path_override)
            if ok_standard_override is not None:
                sets.append("ok_standard_override=?")
                params.append(ok_standard_override)
            if egress_override is not None:
                sets.append("egress_override=?")
                params.append(egress_override)
            params.append(int(site_id))
            conn.execute(
                f"UPDATE site_probe_sites SET {', '.join(sets)} WHERE id=?",
                params,
            )
            row = conn.execute(
                f"SELECT {_SITE_PROBE_SITE_COLUMNS}"
                " FROM site_probe_sites WHERE id=?",
                (int(site_id),),
            ).fetchone()
            conn.commit()
            return _site_row(row) if row is not None else None
        finally:
            conn.close()


def bulk_update_site_probe_status(
    site_ids: list[int], enabled: bool, updated_at: str
) -> int:
    if not site_ids:
        return 0
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            placeholders = ",".join("?" for _ in site_ids)
            cursor = conn.execute(
                f"UPDATE site_probe_sites SET enabled=?, updated_at=?"
                f" WHERE id IN ({placeholders})",
                [1 if enabled else 0, updated_at, *[int(i) for i in site_ids]],
            )
            conn.commit()
            return max(0, int(cursor.rowcount))
        finally:
            conn.close()


def delete_site_probe_sites(site_ids: list[int]) -> int:
    """删除站点并连带删除其全部结果；返回删除的站点数量。"""
    if not site_ids:
        return 0
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            placeholders = ",".join("?" for _ in site_ids)
            params = [int(i) for i in site_ids]
            conn.execute(
                f"DELETE FROM site_probe_results WHERE site_id IN ({placeholders})",
                params,
            )
            cursor = conn.execute(
                f"DELETE FROM site_probe_sites WHERE id IN ({placeholders})",
                params,
            )
            conn.commit()
            return max(0, int(cursor.rowcount))
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def list_site_probe_latest_result_rows() -> list[dict[str, Any]]:
    """返回每个站点最新一条结果（关联轮次触发方式与出口模式）。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            rows = conn.execute(
                "SELECT r.id, r.run_id, r.site_id, r.host, r.checked_at,"
                " r.verdict, r.ok_standard, r.reasons_json, r.dns_json,"
                " r.robots_json, r.home_json,"
                " COALESCE(run.trigger, 'manual') AS trigger,"
                " COALESCE(run.egress_mode, 'direct') AS egress_mode,"
                " COALESCE(run.probe_mode, 'minimal') AS probe_mode"
                " FROM site_probe_results r"
                " LEFT JOIN site_probe_runs run ON run.id = r.run_id"
                " WHERE r.id = ("
                " SELECT r2.id FROM site_probe_results r2"
                " WHERE r2.site_id = r.site_id"
                " ORDER BY r2.checked_at DESC, r2.id DESC LIMIT 1)"
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()


def list_site_probe_result_rows(
    site_id: int, limit: int
) -> list[dict[str, Any]]:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            rows = conn.execute(
                "SELECT r.id, r.run_id, r.site_id, r.host, r.checked_at,"
                " r.verdict, r.ok_standard, r.reasons_json, r.dns_json,"
                " r.robots_json, r.home_json,"
                " COALESCE(run.trigger, 'manual') AS trigger,"
                " COALESCE(run.egress_mode, 'direct') AS egress_mode,"
                " COALESCE(run.probe_mode, 'minimal') AS probe_mode"
                " FROM site_probe_results r"
                " LEFT JOIN site_probe_runs run ON run.id = r.run_id"
                " WHERE r.site_id = ?"
                " ORDER BY r.checked_at DESC, r.id DESC LIMIT ?",
                (int(site_id), max(1, int(limit))),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()


def site_probe_consecutive_failures(site_id: int) -> tuple[int, str]:
    """向后读取结果，累计最近连续非 ok 次数与首次异常时间。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            rows = conn.execute(
                "SELECT verdict, checked_at FROM site_probe_results"
                " WHERE site_id = ? ORDER BY checked_at DESC, id DESC",
                (int(site_id),),
            ).fetchall()
            count = 0
            first_failure_at = ""
            for row in rows:
                if str(row["verdict"]) == "ok":
                    break
                count += 1
                first_failure_at = str(row["checked_at"] or "")
            return count, first_failure_at
        finally:
            conn.close()


def _site_probe_run_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "trigger": str(row["trigger"] or "manual"),
        "status": str(row["status"] or "done"),
        "scope": str(row["scope"] or "all"),
        "lane": str(row["lane"] or "batch"),
        "egress_mode": str(row["egress_mode"] or "direct"),
        "egress_override": str(row["egress_override"] or "inherit"),
        "retry_of": str(row["retry_of"] or ""),
        "doh_provider": str(row["doh_provider"] or "cloudflare"),
        "probe_mode": str(row["probe_mode"] or "minimal"),
        "ok_standard": str(row["ok_standard"] or "any_http"),
        "concurrency": int(row["concurrency"] or 4),
        "proxy_urls_json": str(row["proxy_urls_json"] or "[]"),
        "total": int(row["total"] or 0),
        "counts_json": str(row["counts_json"] or "{}"),
        "started_at": str(row["started_at"] or ""),
        "finished_at": str(row["finished_at"] or ""),
        "elapsed_ms": int(row["elapsed_ms"] or 0),
        "error": str(row["error"] or ""),
    }


def _site_probe_run_item_row(row: sqlite3.Row) -> dict[str, Any]:
    site_id = row["site_id"]
    return {
        "run_id": str(row["run_id"]),
        "position": int(row["position"] or 0),
        "site_id": int(site_id) if site_id is not None else None,
        "host": str(row["host"] or ""),
        "status": str(row["status"] or "pending"),
        "verdict": str(row["verdict"] or ""),
        "result_json": str(row["result_json"] or ""),
        "egress_mode": str(row["egress_mode"] or "direct"),
        "probe_mode": str(row["probe_mode"] or "minimal"),
        "probe_path": str(row["probe_path"] or "/robots.txt"),
        "ok_standard": str(row["ok_standard"] or "any_http"),
        "proxy_url": str(row["proxy_url"] or ""),
        "incomplete_reason": str(row["incomplete_reason"] or ""),
    }


_SITE_PROBE_RUN_COLUMNS = (
    "id, trigger, status, scope, lane, egress_mode, egress_override, retry_of,"
    " doh_provider, probe_mode, ok_standard, concurrency, proxy_urls_json,"
    " total, counts_json, started_at, finished_at, elapsed_ms, error"
)


def _site_probe_run_count_sort_sql(field: str) -> str:
    return (
        "COALESCE(CAST(json_extract("
        "CASE WHEN json_valid(counts_json) THEN counts_json ELSE '{}' END,"
        f" '$.{field}') AS INTEGER), 0)"
    )


_SITE_PROBE_RUN_SORT_SQL: dict[str, str] = {
    "started_at": "started_at",
    "finished_at": "finished_at",
    "trigger": (
        "CASE trigger WHEN 'scheduled' THEN 0 WHEN 'manual' THEN 1 ELSE 2 END"
    ),
    "retry_of": "retry_of",
    "status": (
        "CASE status WHEN 'done' THEN 0 WHEN 'cancelled' THEN 1"
        " WHEN 'interrupted' THEN 2 WHEN 'failed' THEN 3 ELSE 4 END"
    ),
    "scope": (
        "CASE scope WHEN 'all' THEN 0 WHEN 'selected' THEN 1"
        " WHEN 'hosts' THEN 2 ELSE 3 END"
    ),
    "total": "total",
    "ok": _site_probe_run_count_sort_sql("ok"),
    "suspected_suspended": _site_probe_run_count_sort_sql(
        "suspected_suspended"
    ),
    "dns_error": _site_probe_run_count_sort_sql("dns_error"),
    "web_unreachable": _site_probe_run_count_sort_sql("web_unreachable"),
    "http_status_error": _site_probe_run_count_sort_sql(
        "http_status_error"
    ),
    "probe_error": _site_probe_run_count_sort_sql("probe_error"),
    "egress_mode": (
        "CASE egress_mode WHEN 'direct' THEN 0"
        " WHEN 'proxy' THEN 1 ELSE 2 END"
    ),
    "egress_override": (
        "CASE egress_override WHEN 'inherit' THEN 0"
        " WHEN 'direct' THEN 1 WHEN 'proxy' THEN 2 ELSE 3 END"
    ),
    "probe_mode": (
        "CASE probe_mode WHEN 'minimal' THEN 0 WHEN 'head' THEN 1"
        " WHEN 'standard' THEN 2 ELSE 3 END"
    ),
    "ok_standard": (
        "CASE ok_standard WHEN 'any_http' THEN 0"
        " WHEN 'http_200' THEN 1 ELSE 2 END"
    ),
    "concurrency": "concurrency",
    "doh_provider": (
        "CASE doh_provider WHEN 'cloudflare' THEN 0"
        " WHEN 'google' THEN 1 ELSE 2 END"
    ),
    "elapsed_ms": "elapsed_ms",
    "retryable_count": "retryable_count",
}
SITE_PROBE_RUN_SORT_FIELDS: frozenset[str] = frozenset(
    _SITE_PROBE_RUN_SORT_SQL
)
_SITE_PROBE_RUN_ITEM_COLUMNS = (
    "run_id, position, site_id, host, status, verdict, result_json,"
    " egress_mode, probe_mode, probe_path, ok_standard, proxy_url,"
    " incomplete_reason"
)


def _cleanup_site_probe_history(
    conn: sqlite3.Connection, cutoff: str
) -> None:
    conn.execute(
        "DELETE FROM site_probe_results WHERE checked_at < ?",
        (cutoff,),
    )
    conn.execute(
        "DELETE FROM site_probe_runs WHERE started_at < ?",
        (cutoff,),
    )
    conn.execute(
        "DELETE FROM site_probe_run_items WHERE run_id NOT IN"
        " (SELECT id FROM site_probe_runs)"
    )
    conn.execute(
        "DELETE FROM site_probe_results WHERE run_id NOT IN"
        " (SELECT id FROM site_probe_runs)"
    )


def _insert_site_probe_result_if_missing(
    conn: sqlite3.Connection,
    item: dict[str, Any],
    existing_sites: set[int],
) -> None:
    site_id_raw = item.get("site_id")
    if site_id_raw is None:
        return
    site_id = int(site_id_raw)
    # 运行期间被删除的站点不再写入孤儿结果。
    if site_id not in existing_sites:
        return
    run_id = str(item["run_id"])
    exists = conn.execute(
        "SELECT 1 FROM site_probe_results"
        " WHERE run_id = ? AND site_id = ? LIMIT 1",
        (run_id, site_id),
    ).fetchone()
    if exists is not None:
        return
    conn.execute(
        "INSERT INTO site_probe_results("
        "run_id, site_id, host, checked_at, verdict, ok_standard,"
        " reasons_json, dns_json, robots_json, home_json"
        ") VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            run_id,
            site_id,
            str(item["host"]),
            str(item["checked_at"]),
            str(item["verdict"]),
            str(item.get("ok_standard") or "any_http"),
            str(item["reasons_json"]),
            str(item["dns_json"]),
            str(item["robots_json"]),
            str(item["home_json"]),
        ),
    )


def create_site_probe_run(
    run: dict[str, Any], items: list[dict[str, Any]]
) -> None:
    """轮次创建即持久化轮次与全部运行项；单事务写入。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            conn.execute(
                "INSERT INTO site_probe_runs("
                "id, trigger, status, scope, lane, egress_mode, egress_override,"
                " retry_of, doh_provider, probe_mode, ok_standard, concurrency,"
                " proxy_urls_json, total,"
                " counts_json, started_at, finished_at, elapsed_ms, error"
                ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    str(run["id"]),
                    str(run["trigger"]),
                    str(run["status"]),
                    str(run["scope"]),
                    str(run.get("lane") or "batch"),
                    str(run["egress_mode"]),
                    str(run.get("egress_override") or "inherit"),
                    str(run.get("retry_of") or ""),
                    str(run["doh_provider"]),
                    str(run.get("probe_mode") or "minimal"),
                    str(run.get("ok_standard") or "any_http"),
                    int(run.get("concurrency") or 32),
                    str(run.get("proxy_urls_json") or "[]"),
                    int(run["total"]),
                    str(run["counts_json"]),
                    str(run["started_at"]),
                    str(run.get("finished_at") or ""),
                    int(run.get("elapsed_ms") or 0),
                    str(run.get("error", "")),
                ),
            )
            for item in items:
                site_id_raw = item.get("site_id")
                conn.execute(
                    "INSERT INTO site_probe_run_items("
                    "run_id, position, site_id, host, status, verdict,"
                    " result_json, egress_mode, probe_mode, probe_path,"
                    " ok_standard, proxy_url, incomplete_reason)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        str(item["run_id"]),
                        int(item["position"]),
                        int(site_id_raw)
                        if site_id_raw is not None
                        else None,
                        str(item["host"]),
                        str(item.get("status") or "pending"),
                        str(item.get("verdict") or ""),
                        str(item.get("result_json") or ""),
                        str(item.get("egress_mode") or "direct"),
                        str(item.get("probe_mode") or "minimal"),
                        str(item.get("probe_path") or "/robots.txt"),
                        str(item.get("ok_standard") or "any_http"),
                        str(item.get("proxy_url") or ""),
                        str(item.get("incomplete_reason") or ""),
                    ),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def save_site_probe_item_done(
    run_id: str,
    position: int,
    *,
    verdict: str,
    result_json: str,
    result_row: dict[str, Any] | None,
) -> None:
    """逐项完成即写入运行项快照与对应站点结果，供服务重启后保留。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            conn.execute(
                "UPDATE site_probe_run_items SET status='done', verdict=?,"
                " result_json=?, incomplete_reason=''"
                " WHERE run_id=? AND position=?",
                (verdict, result_json, run_id, int(position)),
            )
            if result_row is not None:
                existing_sites = {
                    int(row["id"])
                    for row in conn.execute(
                        "SELECT id FROM site_probe_sites"
                    ).fetchall()
                }
                _insert_site_probe_result_if_missing(
                    conn, result_row, existing_sites
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def finalize_site_probe_run(
    run: dict[str, Any],
    items: list[dict[str, Any]],
    results: list[dict[str, Any]],
    cutoff: str,
) -> None:
    """终态写入轮次、逐项快照与站点结果，并清理早于 cutoff 的历史。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            run_id = str(run["id"])
            existing = conn.execute(
                "SELECT 1 FROM site_probe_runs WHERE id = ?", (run_id,)
            ).fetchone()
            if existing is None:
                conn.execute(
                    "INSERT INTO site_probe_runs("
                    "id, trigger, status, scope, lane, egress_mode, egress_override,"
                    " retry_of, doh_provider, probe_mode, ok_standard, concurrency,"
                    " proxy_urls_json,"
                    " total, counts_json, started_at, finished_at, elapsed_ms,"
                    " error) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        run_id,
                        str(run["trigger"]),
                        str(run["status"]),
                        str(run["scope"]),
                        str(run.get("lane") or "batch"),
                        str(run["egress_mode"]),
                        str(run.get("egress_override") or "inherit"),
                        str(run.get("retry_of") or ""),
                        str(run["doh_provider"]),
                        str(run.get("probe_mode") or "minimal"),
                        str(run.get("ok_standard") or "any_http"),
                        int(run.get("concurrency") or 4),
                        str(run.get("proxy_urls_json") or "[]"),
                        int(run["total"]),
                        str(run["counts_json"]),
                        str(run["started_at"]),
                        str(run.get("finished_at") or ""),
                        int(run.get("elapsed_ms") or 0),
                        str(run.get("error", "")),
                    ),
                )
            else:
                conn.execute(
                    "UPDATE site_probe_runs SET trigger=?, status=?, scope=?,"
                    " lane=?, egress_mode=?, egress_override=?, retry_of=?,"
                    " doh_provider=?, probe_mode=?, ok_standard=?, concurrency=?,"
                    " proxy_urls_json=?, total=?,"
                    " counts_json=?, started_at=?, finished_at=?, elapsed_ms=?,"
                    " error=? WHERE id=?",
                    (
                        str(run["trigger"]),
                        str(run["status"]),
                        str(run["scope"]),
                        str(run.get("lane") or "batch"),
                        str(run["egress_mode"]),
                        str(run.get("egress_override") or "inherit"),
                        str(run.get("retry_of") or ""),
                        str(run["doh_provider"]),
                        str(run.get("probe_mode") or "minimal"),
                        str(run.get("ok_standard") or "any_http"),
                        int(run.get("concurrency") or 4),
                        str(run.get("proxy_urls_json") or "[]"),
                        int(run["total"]),
                        str(run["counts_json"]),
                        str(run["started_at"]),
                        str(run.get("finished_at") or ""),
                        int(run.get("elapsed_ms") or 0),
                        str(run.get("error", "")),
                        run_id,
                    ),
                )
            for position, item in enumerate(items):
                site_id_raw = item.get("site_id")
                position_value = int(item.get("position", position))
                updated = conn.execute(
                    "UPDATE site_probe_run_items SET site_id=?, host=?,"
                    " status=?, verdict=?, result_json=?, egress_mode=?,"
                    " probe_mode=?, probe_path=?, ok_standard=?, proxy_url=?,"
                    " incomplete_reason=?"
                    " WHERE run_id=? AND position=?",
                    (
                        int(site_id_raw)
                        if site_id_raw is not None
                        else None,
                        str(item["host"]),
                        str(item.get("status") or "cancelled"),
                        str(item.get("verdict") or ""),
                        str(item.get("result_json") or ""),
                        str(item.get("egress_mode") or "direct"),
                        str(item.get("probe_mode") or "minimal"),
                        str(item.get("probe_path") or "/robots.txt"),
                        str(item.get("ok_standard") or "any_http"),
                        str(item.get("proxy_url") or ""),
                        str(item.get("incomplete_reason") or ""),
                        run_id,
                        position_value,
                    ),
                )
                if int(updated.rowcount or 0) == 0:
                    conn.execute(
                        "INSERT INTO site_probe_run_items("
                        "run_id, position, site_id, host, status, verdict,"
                        " result_json, egress_mode, probe_mode, probe_path,"
                        " ok_standard, proxy_url, incomplete_reason)"
                        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            run_id,
                            position_value,
                            int(site_id_raw)
                            if site_id_raw is not None
                            else None,
                            str(item["host"]),
                            str(item.get("status") or "cancelled"),
                            str(item.get("verdict") or ""),
                            str(item.get("result_json") or ""),
                            str(item.get("egress_mode") or "direct"),
                            str(item.get("probe_mode") or "minimal"),
                            str(item.get("probe_path") or "/robots.txt"),
                            str(item.get("ok_standard") or "any_http"),
                            str(item.get("proxy_url") or ""),
                            str(item.get("incomplete_reason") or ""),
                        ),
                    )
            existing_sites = {
                int(row["id"])
                for row in conn.execute("SELECT id FROM site_probe_sites").fetchall()
            }
            for item in results:
                _insert_site_probe_result_if_missing(
                    conn, item, existing_sites
                )
            _cleanup_site_probe_history(conn, cutoff)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def save_site_probe_run(
    run: dict[str, Any],
    results: list[dict[str, Any]],
    cutoff: str,
) -> None:
    """兼容旧调用：一次性写入终态轮次与结果并清理过期历史。"""
    run_items = [
        {
            "run_id": str(run["id"]),
            "position": index,
            "site_id": item.get("site_id"),
            "host": str(item.get("host", "")),
            "status": "done",
            "verdict": str(item.get("verdict", "")),
            "result_json": "",
            "egress_mode": str(run.get("egress_mode") or "direct"),
            "probe_mode": str(run.get("probe_mode") or "minimal"),
            "probe_path": "/robots.txt",
            "ok_standard": str(run.get("ok_standard") or "any_http"),
            "proxy_url": "",
            "incomplete_reason": "",
        }
        for index, item in enumerate(results)
    ]
    created_run = {
        "id": str(run["id"]),
        "trigger": str(run["trigger"]),
        "status": str(run["status"]),
        "scope": str(run["scope"]),
        "lane": str(run.get("lane") or "batch"),
        "egress_mode": str(run["egress_mode"]),
        "egress_override": str(run.get("egress_override") or "inherit"),
        "retry_of": str(run.get("retry_of") or ""),
        "doh_provider": str(run["doh_provider"]),
        "probe_mode": str(run.get("probe_mode") or "minimal"),
        "ok_standard": str(run.get("ok_standard") or "any_http"),
        "concurrency": int(run.get("concurrency") or 4),
        "proxy_urls_json": str(run.get("proxy_urls_json") or "[]"),
        "total": int(run["total"]),
        "counts_json": str(run["counts_json"]),
        "started_at": str(run["started_at"]),
        "finished_at": str(run.get("finished_at", "")),
        "elapsed_ms": int(run.get("elapsed_ms", 0)),
        "error": str(run.get("error", "")),
    }
    finalize_site_probe_run(created_run, run_items, results, cutoff)


def get_site_probe_run_row(run_id: str) -> dict[str, Any] | None:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            row = conn.execute(
                f"SELECT {_SITE_PROBE_RUN_COLUMNS}"
                " FROM site_probe_runs WHERE id = ?",
                (str(run_id),),
            ).fetchone()
            return _site_probe_run_row(row) if row is not None else None
        finally:
            conn.close()


def list_site_probe_run_item_rows(run_id: str) -> list[dict[str, Any]]:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            rows = conn.execute(
                f"SELECT {_SITE_PROBE_RUN_ITEM_COLUMNS}"
                " FROM site_probe_run_items WHERE run_id = ?"
                " ORDER BY position ASC, id ASC",
                (str(run_id),),
            ).fetchall()
            return [_site_probe_run_item_row(row) for row in rows]
        finally:
            conn.close()


def list_site_probe_runs(
    *,
    status: str = "",
    q: str = "",
    limit: int = 20,
    offset: int = 0,
    sort: str = "",
    order: str = "",
) -> tuple[list[dict[str, Any]], int]:
    """分页列出终态/中断轮次并附带可重试项计数。"""
    _require_db()
    sort_value = str(sort or "").strip() or "started_at"
    order_value = str(order or "").strip() or "desc"
    if sort_value not in _SITE_PROBE_RUN_SORT_SQL:
        raise ValueError(f"不支持的轮次排序字段: {sort_value}")
    if order_value not in {"asc", "desc"}:
        raise ValueError(f"不支持的轮次排序方向: {order_value}")
    direction = "ASC" if order_value == "asc" else "DESC"
    sort_sql = _SITE_PROBE_RUN_SORT_SQL[sort_value]
    if sort_value == "started_at":
        order_sql = f"started_at {direction}, rowid {direction}"
    else:
        order_sql = (
            f"{sort_sql} {direction}, started_at DESC, rowid DESC"
        )
    where = [
        "status IN ('done', 'cancelled', 'failed', 'interrupted')"
    ]
    params: list[Any] = []
    if status:
        where.append("status = ?")
        params.append(status)
    keyword = str(q or "").strip().lower()
    if keyword:
        where.append(
            "(instr(lower(id), ?) > 0 OR EXISTS ("
            "SELECT 1 FROM site_probe_run_items i"
            " WHERE i.run_id = site_probe_runs.id"
            " AND instr(lower(i.host), ?) > 0))"
        )
        params.extend([keyword, keyword])
    where_sql = " AND ".join(where)
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            total_row = conn.execute(
                f"SELECT COUNT(*) AS n FROM site_probe_runs WHERE {where_sql}",
                params,
            ).fetchone()
            total = int(total_row["n"] if total_row is not None else 0)
            rows = conn.execute(
                f"SELECT {_SITE_PROBE_RUN_COLUMNS},"
                " (SELECT COUNT(*) FROM site_probe_run_items i"
                "  WHERE i.run_id = site_probe_runs.id AND"
                "  (i.status != 'done' OR (i.status = 'done'"
                "   AND i.verdict = 'probe_error'))) AS retryable_count"
                f" FROM site_probe_runs WHERE {where_sql}"
                f" ORDER BY {order_sql} LIMIT ? OFFSET ?",
                [*params, int(limit), int(offset)],
            ).fetchall()
            result: list[dict[str, Any]] = []
            for row in rows:
                data = _site_probe_run_row(row)
                data["retryable_count"] = int(row["retryable_count"] or 0)
                result.append(data)
            return result, total
        finally:
            conn.close()


def list_site_probe_analytics_run_rows(
    window_start: str,
    window_end: str,
    trigger: str = "",
) -> list[dict[str, Any]]:
    """只读查询历史分析口径内的轮次（已完成的全量批量轮次）。"""
    _require_db()
    where = [
        "status = 'done'",
        "lane = 'batch'",
        "scope = 'all'",
        "retry_of = ''",
        "started_at >= ?",
        "started_at <= ?",
    ]
    params: list[Any] = [str(window_start), str(window_end)]
    trigger_value = str(trigger or "").strip()
    if trigger_value:
        where.append("trigger = ?")
        params.append(trigger_value)
    where_sql = " AND ".join(where)
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            rows = conn.execute(
                f"SELECT {_SITE_PROBE_RUN_COLUMNS} FROM site_probe_runs"
                f" WHERE {where_sql} ORDER BY started_at ASC, rowid ASC",
                params,
            ).fetchall()
            return [_site_probe_run_row(row) for row in rows]
        finally:
            conn.close()


def recover_interrupted_site_probe_runs(
    recovered_at: str, cutoff: str, incomplete_reason: str
) -> int:
    """把启动时仍为活动状态的轮次标为 interrupted，保留已完成项。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            rows = conn.execute(
                f"SELECT {_SITE_PROBE_RUN_COLUMNS} FROM site_probe_runs"
                " WHERE status IN ('running', 'cancelling')"
            ).fetchall()
            recovered = 0
            for row in rows:
                run = _site_probe_run_row(row)
                item_rows = conn.execute(
                    f"SELECT {_SITE_PROBE_RUN_ITEM_COLUMNS}"
                    " FROM site_probe_run_items WHERE run_id = ?"
                    " ORDER BY position ASC, id ASC",
                    (run["id"],),
                ).fetchall()
                counts: dict[str, int] = {
                    "ok": 0,
                    "suspected_suspended": 0,
                    "dns_error": 0,
                    "web_unreachable": 0,
                    "http_status_error": 0,
                    "probe_error": 0,
                }
                done_count = 0
                for item_row in item_rows:
                    item = _site_probe_run_item_row(item_row)
                    if item["status"] == "done":
                        done_count += 1
                        verdict = item["verdict"]
                        if not verdict and item["result_json"]:
                            try:
                                parsed = json.loads(item["result_json"])
                                if isinstance(parsed, dict):
                                    verdict = str(
                                        parsed.get("verdict") or ""
                                    )
                            except (TypeError, ValueError):
                                verdict = item["verdict"]
                        if verdict in counts:
                            counts[verdict] += 1
                    else:
                        conn.execute(
                            "UPDATE site_probe_run_items SET status='cancelled',"
                            " verdict='', result_json='', incomplete_reason=?"
                            " WHERE run_id=? AND position=?",
                            (
                                incomplete_reason,
                                run["id"],
                                int(item["position"]),
                            ),
                        )
                elapsed_ms = int(run.get("elapsed_ms") or 0)
                try:
                    started = datetime.fromisoformat(run["started_at"])
                    finished = datetime.fromisoformat(recovered_at)
                    if started.tzinfo is None:
                        started = started.replace(tzinfo=timezone.utc)
                    if finished.tzinfo is None:
                        finished = finished.replace(tzinfo=timezone.utc)
                    elapsed_ms = max(
                        0, int((finished - started).total_seconds() * 1000)
                    )
                except (TypeError, ValueError):
                    pass
                conn.execute(
                    "UPDATE site_probe_runs SET status='interrupted',"
                    " counts_json=?, finished_at=?, elapsed_ms=?, error=''"
                    " WHERE id=?",
                    (
                        json.dumps(
                            counts, ensure_ascii=False, separators=(",", ":")
                        ),
                        recovered_at,
                        elapsed_ms,
                        run["id"],
                    ),
                )
                recovered += 1
            _cleanup_site_probe_history(conn, cutoff)
            conn.commit()
            return recovered
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def get_latest_site_probe_run() -> dict[str, Any] | None:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            row = conn.execute(
                f"SELECT {_SITE_PROBE_RUN_COLUMNS},"
                " (SELECT COUNT(*) FROM site_probe_run_items i"
                "  WHERE i.run_id = site_probe_runs.id AND"
                "  (i.status != 'done' OR (i.status = 'done'"
                "   AND i.verdict = 'probe_error'))) AS retryable_count"
                " FROM site_probe_runs"
                " WHERE status IN ('done', 'cancelled', 'failed', 'interrupted')"
                " ORDER BY finished_at DESC, rowid DESC LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            data = _site_probe_run_row(row)
            data["retryable_count"] = int(row["retryable_count"] or 0)
            return data
        finally:
            conn.close()


def get_last_scheduled_site_probe_started_at() -> str:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            row = conn.execute(
                "SELECT MAX(started_at) AS ts FROM site_probe_runs"
                " WHERE trigger = 'scheduled'"
            ).fetchone()
            if row is None or row["ts"] is None:
                return ""
            return str(row["ts"] or "")
        finally:
            conn.close()


def get_site_probe_settings() -> dict[str, Any] | None:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            row = conn.execute(
                "SELECT schedule_enabled, schedule_interval_minutes,"
                " egress_mode, doh_provider, probe_mode, ok_standard,"
                " probe_concurrency, single_probe_concurrency, updated_at"
                " FROM site_probe_settings WHERE id = 1"
            ).fetchone()
            if row is None:
                return None
            return {
                "schedule_enabled": bool(row["schedule_enabled"]),
                "schedule_interval_minutes": int(
                    row["schedule_interval_minutes"]
                ),
                "egress_mode": str(row["egress_mode"] or "direct"),
                "doh_provider": str(row["doh_provider"] or "cloudflare"),
                "probe_mode": str(row["probe_mode"] or "minimal"),
                "ok_standard": str(row["ok_standard"] or "any_http"),
                "probe_concurrency": int(row["probe_concurrency"] or 32),
                "single_probe_concurrency": int(
                    row["single_probe_concurrency"] or 4
                ),
                "updated_at": str(row["updated_at"] or ""),
            }
        finally:
            conn.close()


def upsert_site_probe_settings(
    *,
    schedule_enabled: bool,
    schedule_interval_minutes: int,
    egress_mode: str,
    doh_provider: str,
    probe_mode: str,
    updated_at: str,
    ok_standard: str = "any_http",
    probe_concurrency: int = 32,
    single_probe_concurrency: int = 4,
) -> dict[str, Any]:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            conn.execute(
                "INSERT INTO site_probe_settings("
                "id, schedule_enabled, schedule_interval_minutes, egress_mode,"
                " doh_provider, probe_mode, ok_standard, probe_concurrency,"
                " single_probe_concurrency, updated_at)"
                " VALUES(1,?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(id) DO UPDATE SET"
                " schedule_enabled=excluded.schedule_enabled,"
                " schedule_interval_minutes=excluded.schedule_interval_minutes,"
                " egress_mode=excluded.egress_mode,"
                " doh_provider=excluded.doh_provider,"
                " probe_mode=excluded.probe_mode,"
                " ok_standard=excluded.ok_standard,"
                " probe_concurrency=excluded.probe_concurrency,"
                " single_probe_concurrency=excluded.single_probe_concurrency,"
                " updated_at=excluded.updated_at",
                (
                    1 if schedule_enabled else 0,
                    int(schedule_interval_minutes),
                    egress_mode,
                    doh_provider,
                    probe_mode,
                    ok_standard,
                    int(probe_concurrency),
                    int(single_probe_concurrency),
                    updated_at,
                ),
            )
            conn.commit()
            return {
                "schedule_enabled": bool(schedule_enabled),
                "schedule_interval_minutes": int(schedule_interval_minutes),
                "egress_mode": egress_mode,
                "doh_provider": doh_provider,
                "probe_mode": probe_mode,
                "ok_standard": ok_standard,
                "probe_concurrency": int(probe_concurrency),
                "single_probe_concurrency": int(single_probe_concurrency),
                "updated_at": updated_at,
            }
        finally:
            conn.close()


def list_site_probe_proxies() -> list[dict[str, Any]]:
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            rows = conn.execute(
                "SELECT id, url, enabled, position, created_at, updated_at"
                " FROM site_probe_proxies ORDER BY position ASC, rowid ASC"
            ).fetchall()
            return [
                {
                    "id": str(row["id"]),
                    "url": str(row["url"]),
                    "enabled": bool(row["enabled"]),
                    "position": int(row["position"] or 0),
                    "created_at": str(row["created_at"] or ""),
                    "updated_at": str(row["updated_at"] or ""),
                }
                for row in rows
            ]
        finally:
            conn.close()


def replace_site_probe_proxies(
    entries: list[dict[str, Any]], updated_at: str
) -> None:
    """整体替换拨测代理列表；单事务写入，失败回滚。"""
    _require_db()
    with _lock:
        conn = _connect()
        try:
            _ensure_site_probe_tables(conn)
            conn.execute("DELETE FROM site_probe_proxies")
            for position, entry in enumerate(entries):
                conn.execute(
                    "INSERT INTO site_probe_proxies("
                    "id, url, enabled, position, created_at, updated_at)"
                    " VALUES(?,?,?,?,?,?)",
                    (
                        str(entry["id"]),
                        str(entry["url"]),
                        1 if entry.get("enabled") else 0,
                        position,
                        str(entry.get("created_at") or updated_at),
                        updated_at,
                    ),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
