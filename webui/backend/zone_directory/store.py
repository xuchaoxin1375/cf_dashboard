# -*- coding: utf-8 -*-
"""跨账号域名目录快照存储：内存快照、SQLite 写穿、配置对账与账号单飞锁。"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from threading import Lock, RLock
from typing import Any, Callable, Optional

from .. import db, engine_adapter
from . import gateway
from .contracts import TTL_SECONDS

MAX_ERROR_CHARS = 500


def _utc_now() -> str:
    """目录快照与尝试时间使用毫秒精度 UTC ISO 字符串。"""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class FetchCancelled(Exception):
    """同步账号在提交快照前收到取消请求。"""


def account_fingerprint(account: dict[str, Any]) -> str:
    """计算账号配置的不可逆摘要，不保存密钥原文。"""
    payload = {
        "name": gateway.account_name(account),
        "auth_method": str(account.get("auth_method") or ""),
        "email": str(account.get("email") or ""),
        "token": str(account.get("token") or ""),
        "key": str(account.get("key") or ""),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _copy_zones(zones: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "id": str(zone.get("id") or ""),
            "name": str(zone.get("name") or ""),
            "status": str(zone.get("status") or ""),
            "name_servers": [str(item) for item in (zone.get("name_servers") or [])],
        }
        for zone in zones
    ]


def _zone_matches(item: dict[str, Any], zone_id: str, zone_name: str) -> bool:
    item_id = str(item.get("id") or "")
    if zone_id and item_id:
        return item_id == zone_id
    return str(item.get("name") or "").lower() == zone_name.lower()


class ZoneSnapshotStore:
    """按账号保存目录快照，并协调单账号回源与写操作失效。"""

    def __init__(self, ttl_seconds: int = TTL_SECONDS) -> None:
        self.ttl_seconds = max(0, int(ttl_seconds))
        self._lock = RLock()
        self._snapshots: dict[str, dict[str, Any]] = {}
        self._commit_versions: dict[str, int] = {}
        self._fetch_locks: dict[str, Lock] = {}
        self._revision = 0
        self._loaded = False
        self._load_from_db()

    # ---- 持久化加载与配置对账 ----

    def _load_from_db(self) -> None:
        with self._lock:
            if self._loaded:
                return
            try:
                rows = db.load_zone_directory_rows()
            except Exception:  # noqa: BLE001 - 数据库未初始化时延迟到下次读取
                return
            for row in rows:
                name = str(row.get("account") or "")
                if not name:
                    continue
                synced_at = str(row.get("synced_at") or "")
                zones: list[dict[str, Any]] = []
                if synced_at:
                    try:
                        parsed = json.loads(str(row.get("zones_json") or "[]"))
                    except (TypeError, ValueError):
                        parsed = []
                        synced_at = ""
                    zones = gateway.normalize_zones(parsed)
                self._snapshots[name] = {
                    "account": name,
                    "config_fingerprint": str(row.get("config_fingerprint") or ""),
                    "zones": zones,
                    "synced_at": synced_at,
                    "last_attempt_at": str(row.get("last_attempt_at") or ""),
                    "last_error": str(row.get("last_error") or ""),
                }
            self._loaded = True

    def ensure_loaded(self) -> None:
        if not self._loaded:
            self._load_from_db()

    def reconcile(self, accounts: list[dict[str, Any]]) -> None:
        """按当前配置删除已移除账号与指纹不匹配的快照。"""
        self.ensure_loaded()
        config = {
            gateway.account_name(account): account_fingerprint(account)
            for account in accounts
        }
        with self._lock:
            changed = False
            for name in list(self._snapshots):
                snapshot = self._snapshots[name]
                if name in config and snapshot.get("config_fingerprint") == config[name]:
                    continue
                self._snapshots.pop(name, None)
                self._commit_versions[name] = self._commit_versions.get(name, 0) + 1
                changed = True
                try:
                    db.delete_zone_directory_account(name)
                except Exception:  # noqa: BLE001 - 删除失败不阻塞目录读取
                    pass
            if changed:
                self._revision += 1

    # ---- 新鲜度与快照读取 ----

    @staticmethod
    def _parse_time(value: str) -> Optional[datetime]:
        text = str(value or "").strip()
        if not text:
            return None
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    def _is_fresh_unlocked(self, snapshot: Optional[dict[str, Any]], now: datetime) -> bool:
        if snapshot is None:
            return False
        synced = self._parse_time(str(snapshot.get("synced_at") or ""))
        if synced is None:
            return False
        age = (now - synced).total_seconds()
        return age < self.ttl_seconds

    def _needs_sync_unlocked(
        self,
        account: dict[str, Any],
        snapshot: Optional[dict[str, Any]],
        now: datetime,
    ) -> bool:
        if snapshot is None or not snapshot.get("synced_at"):
            return True
        if snapshot.get("config_fingerprint") != account_fingerprint(account):
            return True
        return not self._is_fresh_unlocked(snapshot, now)

    @property
    def revision(self) -> int:
        self.ensure_loaded()
        with self._lock:
            return self._revision

    # ---- 写入与失效 ----

    def _commit_snapshot_unlocked(
        self,
        name: str,
        fingerprint: str,
        zones: list[dict[str, Any]],
        *,
        synced_at: str,
        last_attempt_at: str,
        last_error: str = "",
    ) -> tuple[int, str]:
        self._snapshots[name] = {
            "account": name,
            "config_fingerprint": fingerprint,
            "zones": _copy_zones(zones),
            "synced_at": synced_at,
            "last_attempt_at": last_attempt_at,
            "last_error": last_error,
        }
        self._commit_versions[name] = self._commit_versions.get(name, 0) + 1
        self._revision += 1
        revision = self._revision
        db_error = ""
        try:
            db.upsert_zone_directory_snapshot(
                {
                    "account": name,
                    "config_fingerprint": fingerprint,
                    "zones_json": json.dumps(zones, ensure_ascii=False),
                    "zone_count": len(zones),
                    "synced_at": synced_at,
                    "last_attempt_at": last_attempt_at,
                    "last_error": last_error,
                }
            )
        except Exception as exc:  # noqa: BLE001 - 写库失败不推翻内存成功
            db_error = str(exc).strip() or "写入本地数据库失败"
        return revision, db_error

    def commit_snapshot(
        self,
        account: dict[str, Any],
        zones: list[dict[str, Any]],
        *,
        synced_at: str = "",
        last_attempt_at: str = "",
        last_error: str = "",
    ) -> dict[str, Any]:
        """提交账号快照并写穿 SQLite；返回 revision 与写库错误。"""
        self.ensure_loaded()
        name = gateway.account_name(account)
        fingerprint = account_fingerprint(account)
        normalized = gateway.normalize_zones(zones)
        now = _utc_now()
        synced = synced_at or now
        attempted = last_attempt_at or synced
        with self._lock:
            revision, db_error = self._commit_snapshot_unlocked(
                name,
                fingerprint,
                normalized,
                synced_at=synced,
                last_attempt_at=attempted,
                last_error=last_error,
            )
        return {
            "revision": revision,
            "db_error": db_error,
            "synced_at": synced,
            "zones": _copy_zones(normalized),
        }

    def record_failure(
        self,
        account_name: str,
        fingerprint: str,
        error: str,
        *,
        attempted_at: str = "",
    ) -> None:
        """记录一次失败尝试，保留已有成功快照并递增 revision。"""
        self.ensure_loaded()
        raw = (str(error or "").strip() or "读取域名列表失败")[:MAX_ERROR_CHARS]
        attempted = attempted_at or _utc_now()
        with self._lock:
            snapshot = self._snapshots.get(account_name)
            if snapshot is not None and snapshot.get("config_fingerprint") != fingerprint:
                self._drop_snapshot_unlocked(account_name)
                snapshot = None
            if snapshot is None:
                snapshot = {
                    "account": account_name,
                    "config_fingerprint": fingerprint,
                    "zones": [],
                    "synced_at": "",
                    "last_attempt_at": "",
                    "last_error": "",
                }
                self._snapshots[account_name] = snapshot
            snapshot["last_attempt_at"] = attempted
            snapshot["last_error"] = raw
            self._revision += 1
            try:
                db.upsert_zone_directory_snapshot(
                    {
                        "account": account_name,
                        "config_fingerprint": fingerprint,
                        "zones_json": json.dumps(
                            snapshot.get("zones") or [], ensure_ascii=False
                        ),
                        "zone_count": len(snapshot.get("zones") or []),
                        "synced_at": str(snapshot.get("synced_at") or ""),
                        "last_attempt_at": attempted,
                        "last_error": raw,
                    }
                )
            except Exception:  # noqa: BLE001 - 失败记录写库失败不影响内存状态
                pass

    def _drop_snapshot_unlocked(self, name: str) -> None:
        self._snapshots.pop(name, None)
        self._commit_versions[name] = self._commit_versions.get(name, 0) + 1
        self._revision += 1
        try:
            db.delete_zone_directory_account(name)
        except Exception:  # noqa: BLE001
            pass

    def invalidate(self, account: Optional[str] = None) -> None:
        """失效单个账号或全部目录快照，并删除 SQLite 行。"""
        self.ensure_loaded()
        with self._lock:
            if account is None:
                names = list(self._snapshots)
                self._snapshots.clear()
                for name in names:
                    self._commit_versions[name] = self._commit_versions.get(name, 0) + 1
                self._revision += 1
                try:
                    db.delete_zone_directory_accounts_except([])
                except Exception:  # noqa: BLE001
                    pass
                return
            name = str(account)
            self._snapshots.pop(name, None)
            self._commit_versions[name] = self._commit_versions.get(name, 0) + 1
            self._revision += 1
            try:
                db.delete_zone_directory_account(name)
            except Exception:  # noqa: BLE001
                pass

    def remove_zone_from_snapshot(
        self, account_name: str, zone_id: str, zone_name: str
    ) -> bool:
        """删除成功后从账号快照精确移除该项并写穿 SQLite。"""
        self.ensure_loaded()
        with self._lock:
            snapshot = self._snapshots.get(account_name)
            if snapshot is None or not snapshot.get("synced_at"):
                return False
            zones = list(snapshot.get("zones") or [])
            remaining = [
                zone
                for zone in zones
                if not _zone_matches(zone, zone_id, zone_name)
            ]
            if len(remaining) == len(zones):
                return False
            snapshot["zones"] = remaining
            self._commit_versions[account_name] = (
                self._commit_versions.get(account_name, 0) + 1
            )
            self._revision += 1
            try:
                db.upsert_zone_directory_snapshot(
                    {
                        "account": account_name,
                        "config_fingerprint": str(
                            snapshot.get("config_fingerprint") or ""
                        ),
                        "zones_json": json.dumps(remaining, ensure_ascii=False),
                        "zone_count": len(remaining),
                        "synced_at": str(snapshot.get("synced_at") or ""),
                        "last_attempt_at": str(
                            snapshot.get("last_attempt_at") or ""
                        ),
                        "last_error": str(snapshot.get("last_error") or ""),
                    }
                )
            except Exception:  # noqa: BLE001 - 删除结果不因写库失败回滚
                pass
            return True

    # ---- 单账号读取与同步读取 ----

    def fetch_for_sync(
        self,
        account: dict[str, Any],
        *,
        force: bool,
        fetch_fn: Callable[[], list[dict[str, Any]]],
        is_cancelled: Optional[Callable[[], bool]] = None,
    ) -> dict[str, Any]:
        """在账号单飞锁内读取或采用新鲜快照，成功后提交并写穿 SQLite。

        失败时只向上抛出异常，由调用方决定是否记录 last_error；取消时抛出
        FetchCancelled 且不提交快照。
        """
        self.ensure_loaded()
        name = gateway.account_name(account)
        fingerprint = account_fingerprint(account)
        cancelled = is_cancelled or (lambda: False)
        with self._lock:
            fetch_lock = self._fetch_locks.setdefault(name, Lock())
            before_version = self._commit_versions.get(name, 0)
        with fetch_lock:
            if cancelled():
                raise FetchCancelled()
            with self._lock:
                snapshot = self._snapshots.get(name)
                if (
                    snapshot is not None
                    and snapshot.get("config_fingerprint") != fingerprint
                ):
                    self._drop_snapshot_unlocked(name)
                    snapshot = None
                now = datetime.now(timezone.utc)
                fresh = self._is_fresh_unlocked(snapshot, now)
                version = self._commit_versions.get(name, 0)
                if fresh and (not force or version != before_version):
                    assert snapshot is not None
                    return {
                        "adopted": True,
                        "zones": _copy_zones(snapshot.get("zones") or []),
                        "synced_at": str(snapshot.get("synced_at") or ""),
                        "db_error": "",
                        "revision": self._revision,
                    }
            if cancelled():
                raise FetchCancelled()
            raw_zones = fetch_fn()
            if cancelled():
                raise FetchCancelled()
            normalized = gateway.normalize_zones(raw_zones)
            now_iso = _utc_now()
            with self._lock:
                revision, db_error = self._commit_snapshot_unlocked(
                    name,
                    fingerprint,
                    normalized,
                    synced_at=now_iso,
                    last_attempt_at=now_iso,
                    last_error="",
                )
            return {
                "adopted": False,
                "zones": _copy_zones(normalized),
                "synced_at": now_iso,
                "db_error": db_error,
                "revision": revision,
            }

    def get_zones(self, account: dict[str, Any]) -> list[dict[str, Any]]:
        """单账号读取入口：新鲜命中快照，缺失或过期时单飞回源。"""
        self.ensure_loaded()
        name = gateway.account_name(account)
        fingerprint = account_fingerprint(account)
        try:
            result = self.fetch_for_sync(
                account,
                force=False,
                fetch_fn=lambda: gateway.fetch_zones(account),
            )
        except FetchCancelled as exc:
            raise engine_adapter.EngineError("读取域名列表已取消") from exc
        except Exception as exc:  # noqa: BLE001 - 统一记录失败并转 EngineError
            if isinstance(exc, engine_adapter.EngineError):
                message = str(exc) or "读取域名列表失败"
            else:
                message = f"读取域名列表失败: {exc}"
            self.record_failure(name, fingerprint, message)
            if isinstance(exc, engine_adapter.EngineError):
                raise
            raise engine_adapter.EngineError(message) from exc
        return list(result["zones"])

    # ---- 目录视图与待同步筛选 ----

    def needs_sync_accounts(
        self, accounts: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """返回当前配置中无快照或已过期的账号，保持配置顺序。"""
        self.reconcile(accounts)
        now = datetime.now(timezone.utc)
        with self._lock:
            result: list[dict[str, Any]] = []
            for account in accounts:
                name = gateway.account_name(account)
                snapshot = self._snapshots.get(name)
                if self._needs_sync_unlocked(account, snapshot, now):
                    result.append(account)
            return result

    def directory_view(
        self,
        accounts: list[dict[str, Any]],
        *,
        syncing: bool = False,
        syncing_accounts: Optional[set[str]] = None,
    ) -> tuple[dict[str, Any], dict[str, int]]:
        """对账后生成目录视图与 CSV 覆盖统计。"""
        self.reconcile(accounts)
        now = datetime.now(timezone.utc)
        syncing_set = set(syncing_accounts or set())
        with self._lock:
            account_rows: list[dict[str, Any]] = []
            items: list[dict[str, Any]] = []
            covered = 0
            missing = 0
            stale_count = 0
            for account in accounts:
                name = gateway.account_name(account)
                fingerprint = account_fingerprint(account)
                snapshot = self._snapshots.get(name)
                has_snapshot = snapshot is not None and bool(
                    snapshot.get("synced_at")
                )
                zones = (
                    list(snapshot.get("zones") or [])
                    if has_snapshot and snapshot is not None
                    else []
                )
                fresh = (
                    self._is_fresh_unlocked(snapshot, now)
                    if has_snapshot
                    else False
                )
                stale = not has_snapshot or not fresh
                needs_sync = stale or (
                    snapshot is not None
                    and snapshot.get("config_fingerprint") != fingerprint
                )
                active_count = sum(
                    1 for zone in zones if str(zone.get("status") or "") == "active"
                )
                pending_count = sum(
                    1 for zone in zones if str(zone.get("status") or "") == "pending"
                )
                moved_count = sum(
                    1 for zone in zones if str(zone.get("status") or "") == "moved"
                )
                account_rows.append(
                    {
                        "account": name,
                        "zone_count": len(zones),
                        "active_count": active_count,
                        "pending_count": pending_count,
                        "moved_count": moved_count,
                        "synced_at": str(snapshot.get("synced_at") or "")
                        if snapshot is not None
                        else "",
                        "last_attempt_at": str(
                            snapshot.get("last_attempt_at") or ""
                        )
                        if snapshot is not None
                        else "",
                        "last_error": str(snapshot.get("last_error") or "")
                        if snapshot is not None
                        else "",
                        "stale": stale,
                        "needs_sync": needs_sync,
                        "syncing": name in syncing_set,
                    }
                )
                if has_snapshot:
                    covered += 1
                    if stale:
                        stale_count += 1
                else:
                    missing += 1
                for zone in sorted(
                    zones,
                    key=lambda item: (
                        str(item.get("name") or "").lower(),
                        str(item.get("id") or ""),
                    ),
                ):
                    items.append(
                        {
                            "account": name,
                            "name": str(zone.get("name") or ""),
                            "status": str(zone.get("status") or ""),
                            "id": str(zone.get("id") or ""),
                            "name_servers": [
                                str(ns) for ns in (zone.get("name_servers") or [])
                            ],
                        }
                    )
            snapshot_payload = {
                "revision": self._revision,
                "generated_at": _utc_now(),
                "ttl_seconds": self.ttl_seconds,
                "syncing": bool(syncing),
                "accounts": account_rows,
                "total": len(items),
                "items": items,
            }
            coverage = {
                "revision": self._revision,
                "covered": covered,
                "missing": missing,
                "stale": stale_count,
            }
            return snapshot_payload, coverage
