# -*- coding: utf-8 -*-
"""跨账号域名目录快照存储：内存快照、SQLite 写穿、配置对账与账号单飞锁。"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from threading import Lock, RLock
from typing import Any, Callable, Optional

from .. import db, engine_adapter
from ..errors import StateConflictError
from . import gateway
from .contracts import (
    DEFAULT_AUTO_SYNC_ENABLED,
    DEFAULT_AUTO_SYNC_INTERVAL_MINUTES,
    DEFAULT_SYNC_ACCOUNT_WORKERS,
    DEFAULT_SYNC_REQUEST_INTERVAL,
    MAX_AUTO_SYNC_INTERVAL_MINUTES,
    MAX_SYNC_ACCOUNT_WORKERS,
    MAX_SYNC_REQUEST_INTERVAL,
    MIN_AUTO_SYNC_INTERVAL_MINUTES,
    MIN_SYNC_ACCOUNT_WORKERS,
    MIN_SYNC_REQUEST_INTERVAL,
)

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
    return [gateway.copy_zone_fields(zone) for zone in zones]


def _stamp_zones(
    zones: list[dict[str, Any]], synced_at: str
) -> list[dict[str, Any]]:
    """复制规范化条目并写入统一的整号同步时间。"""
    stamped: list[dict[str, Any]] = []
    for zone in zones:
        item = gateway.copy_zone_fields(zone)
        item["synced_at"] = synced_at
        stamped.append(item)
    return stamped


def _zone_matches(item: dict[str, Any], zone_id: str, zone_name: str) -> bool:
    item_id = str(item.get("id") or "")
    if zone_id and item_id:
        return item_id == zone_id
    return str(item.get("name") or "").lower() == zone_name.lower()


class ZoneSnapshotStore:
    """按账号保存目录快照，并协调单账号回源与写操作失效。"""

    def __init__(self, ttl_seconds: Optional[int] = None) -> None:
        self._fixed_ttl_seconds = (
            max(0, int(ttl_seconds)) if ttl_seconds is not None else None
        )
        self._lock = RLock()
        self._snapshots: dict[str, dict[str, Any]] = {}
        self._commit_versions: dict[str, int] = {}
        self._fetch_locks: dict[str, Lock] = {}
        self._revision = 0
        self._loaded = False
        self._settings_loaded = False
        self._auto_sync_enabled = DEFAULT_AUTO_SYNC_ENABLED
        self._auto_sync_interval_minutes = DEFAULT_AUTO_SYNC_INTERVAL_MINUTES
        self._sync_account_workers = DEFAULT_SYNC_ACCOUNT_WORKERS
        self._sync_request_interval = DEFAULT_SYNC_REQUEST_INTERVAL
        self._settings_updated_at = ""
        self._load_from_db()
        self._ensure_settings_loaded()

    # ---- 持久化加载与配置对账 ----

    def _ensure_settings_loaded(self) -> None:
        if self._settings_loaded:
            return
        try:
            row = db.get_zone_directory_settings()
        except Exception:  # noqa: BLE001 - 数据库未初始化时使用默认设置
            return
        with self._lock:
            if row is None:
                self._auto_sync_enabled = DEFAULT_AUTO_SYNC_ENABLED
                self._auto_sync_interval_minutes = (
                    DEFAULT_AUTO_SYNC_INTERVAL_MINUTES
                )
                self._sync_account_workers = DEFAULT_SYNC_ACCOUNT_WORKERS
                self._sync_request_interval = DEFAULT_SYNC_REQUEST_INTERVAL
                self._settings_updated_at = ""
            else:
                self._auto_sync_enabled = bool(row.get("auto_sync_enabled"))
                self._auto_sync_interval_minutes = max(
                    MIN_AUTO_SYNC_INTERVAL_MINUTES,
                    min(
                        MAX_AUTO_SYNC_INTERVAL_MINUTES,
                        int(
                            row.get("auto_sync_interval_minutes")
                            or DEFAULT_AUTO_SYNC_INTERVAL_MINUTES
                        ),
                    ),
                )
                try:
                    workers = int(
                        row.get("sync_account_workers")
                        or DEFAULT_SYNC_ACCOUNT_WORKERS
                    )
                except (TypeError, ValueError):
                    workers = DEFAULT_SYNC_ACCOUNT_WORKERS
                self._sync_account_workers = max(
                    MIN_SYNC_ACCOUNT_WORKERS,
                    min(MAX_SYNC_ACCOUNT_WORKERS, workers),
                )
                raw_interval = row.get("sync_request_interval")
                try:
                    if raw_interval is None:
                        interval = float(DEFAULT_SYNC_REQUEST_INTERVAL)
                    else:
                        interval = float(raw_interval)
                except (TypeError, ValueError):
                    interval = DEFAULT_SYNC_REQUEST_INTERVAL
                if not math.isfinite(interval):
                    interval = DEFAULT_SYNC_REQUEST_INTERVAL
                self._sync_request_interval = max(
                    MIN_SYNC_REQUEST_INTERVAL,
                    min(MAX_SYNC_REQUEST_INTERVAL, interval),
                )
                self._settings_updated_at = str(row.get("updated_at") or "")
            self._settings_loaded = True

    @property
    def auto_sync_enabled(self) -> bool:
        self._ensure_settings_loaded()
        with self._lock:
            return bool(self._auto_sync_enabled)

    @property
    def auto_sync_interval_minutes(self) -> int:
        self._ensure_settings_loaded()
        with self._lock:
            return int(self._auto_sync_interval_minutes)

    @property
    def sync_account_workers(self) -> int:
        self._ensure_settings_loaded()
        with self._lock:
            return int(self._sync_account_workers)

    @property
    def sync_request_interval(self) -> float:
        self._ensure_settings_loaded()
        with self._lock:
            return float(self._sync_request_interval)

    @property
    def ttl_seconds(self) -> int:
        if self._fixed_ttl_seconds is not None:
            return self._fixed_ttl_seconds
        return max(1, self.auto_sync_interval_minutes * 60)

    def _ttl_seconds_unlocked(self) -> int:
        if self._fixed_ttl_seconds is not None:
            return self._fixed_ttl_seconds
        return max(1, int(self._auto_sync_interval_minutes) * 60)

    def settings_view(self) -> dict[str, Any]:
        """返回当前目录自动拉取与同步速度设置；无持久化记录时为默认值。"""
        self._ensure_settings_loaded()
        with self._lock:
            return {
                "auto_sync_enabled": bool(self._auto_sync_enabled),
                "auto_sync_interval_minutes": int(
                    self._auto_sync_interval_minutes
                ),
                "sync_account_workers": int(self._sync_account_workers),
                "sync_request_interval": float(self._sync_request_interval),
                "updated_at": str(self._settings_updated_at),
            }

    def save_settings(
        self,
        *,
        auto_sync_enabled: bool,
        auto_sync_interval_minutes: int,
        sync_account_workers: int,
        sync_request_interval: float,
    ) -> dict[str, Any]:
        """校验并保存目录自动拉取与同步速度设置，立即更新进程内生效策略。"""
        try:
            minutes = int(auto_sync_interval_minutes)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"自动拉取间隔需为 {MIN_AUTO_SYNC_INTERVAL_MINUTES}~"
                f"{MAX_AUTO_SYNC_INTERVAL_MINUTES} 分钟"
            ) from exc
        if (
            isinstance(auto_sync_interval_minutes, bool)
            or minutes != auto_sync_interval_minutes
            or minutes < MIN_AUTO_SYNC_INTERVAL_MINUTES
            or minutes > MAX_AUTO_SYNC_INTERVAL_MINUTES
        ):
            raise ValueError(
                f"自动拉取间隔需为 {MIN_AUTO_SYNC_INTERVAL_MINUTES}~"
                f"{MAX_AUTO_SYNC_INTERVAL_MINUTES} 分钟"
            )
        try:
            workers = int(sync_account_workers)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"同步账号并发需为 {MIN_SYNC_ACCOUNT_WORKERS}~"
                f"{MAX_SYNC_ACCOUNT_WORKERS} 的整数"
            ) from exc
        if (
            isinstance(sync_account_workers, bool)
            or workers != sync_account_workers
            or workers < MIN_SYNC_ACCOUNT_WORKERS
            or workers > MAX_SYNC_ACCOUNT_WORKERS
        ):
            raise ValueError(
                f"同步账号并发需为 {MIN_SYNC_ACCOUNT_WORKERS}~"
                f"{MAX_SYNC_ACCOUNT_WORKERS} 的整数"
            )
        try:
            interval = float(sync_request_interval)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"账号内请求间隔需为 {MIN_SYNC_REQUEST_INTERVAL:g}~"
                f"{MAX_SYNC_REQUEST_INTERVAL:g} 秒"
            ) from exc
        if (
            isinstance(sync_request_interval, bool)
            or not math.isfinite(interval)
            or interval < MIN_SYNC_REQUEST_INTERVAL
            or interval > MAX_SYNC_REQUEST_INTERVAL
            or (
                isinstance(sync_request_interval, str)
                and interval != sync_request_interval
            )
        ):
            raise ValueError(
                f"账号内请求间隔需为 {MIN_SYNC_REQUEST_INTERVAL:g}~"
                f"{MAX_SYNC_REQUEST_INTERVAL:g} 秒"
            )
        updated_at = _utc_now()
        saved = db.upsert_zone_directory_settings(
            auto_sync_enabled=bool(auto_sync_enabled),
            auto_sync_interval_minutes=minutes,
            sync_account_workers=workers,
            sync_request_interval=interval,
            updated_at=updated_at,
        )
        with self._lock:
            self._auto_sync_enabled = bool(saved["auto_sync_enabled"])
            self._auto_sync_interval_minutes = int(
                saved["auto_sync_interval_minutes"]
            )
            self._sync_account_workers = int(saved["sync_account_workers"])
            self._sync_request_interval = float(
                saved["sync_request_interval"]
            )
            self._settings_updated_at = str(saved["updated_at"])
            self._settings_loaded = True
        return self.settings_view()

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
                    for zone in zones:
                        if not str(zone.get("synced_at") or ""):
                            zone["synced_at"] = synced_at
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
        return age < self._ttl_seconds_unlocked()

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
        copied = _copy_zones(zones)
        self._snapshots[name] = {
            "account": name,
            "config_fingerprint": fingerprint,
            "zones": copied,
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
                    "zones_json": json.dumps(copied, ensure_ascii=False),
                    "zone_count": len(copied),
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
        stamped = _stamp_zones(normalized, synced)
        with self._lock:
            revision, db_error = self._commit_snapshot_unlocked(
                name,
                fingerprint,
                stamped,
                synced_at=synced,
                last_attempt_at=attempted,
                last_error=last_error,
            )
        return {
            "revision": revision,
            "db_error": db_error,
            "synced_at": synced,
            "zones": _copy_zones(stamped),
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
            stamped = _stamp_zones(normalized, now_iso)
            with self._lock:
                revision, db_error = self._commit_snapshot_unlocked(
                    name,
                    fingerprint,
                    stamped,
                    synced_at=now_iso,
                    last_attempt_at=now_iso,
                    last_error="",
                )
            return {
                "adopted": False,
                "zones": _copy_zones(stamped),
                "synced_at": now_iso,
                "db_error": db_error,
                "revision": revision,
            }

    def get_zones(self, account: dict[str, Any]) -> list[dict[str, Any]]:
        """单账号读取入口。

        自动拉取开启时新鲜命中快照，缺失或过期时单飞回源；关闭时严格
        只读缓存，快照存在且指纹匹配（即使过期）直接返回，缺失或指纹
        不匹配抛 StateConflictError 提示手动同步。
        """
        self.ensure_loaded()
        name = gateway.account_name(account)
        fingerprint = account_fingerprint(account)
        if not self.auto_sync_enabled:
            mismatch = False
            with self._lock:
                snapshot = self._snapshots.get(name)
                if (
                    snapshot is not None
                    and snapshot.get("config_fingerprint") != fingerprint
                ):
                    self._drop_snapshot_unlocked(name)
                    snapshot = None
                    mismatch = True
                if snapshot is not None and snapshot.get("synced_at"):
                    return _copy_zones(snapshot.get("zones") or [])
            if mismatch:
                raise StateConflictError(
                    "账号配置已变化，请先在域名管理页手动同步"
                )
            raise StateConflictError(
                "自动拉取已关闭，请先在域名管理页手动同步"
            )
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

    def lookup_zone_name(self, account_name: str, zone_id: str) -> str:
        """从当前目录快照查找域名展示名；找不到返回空字符串。"""
        self.ensure_loaded()
        target = str(zone_id or "").strip()
        if not target:
            return ""
        with self._lock:
            snapshot = self._snapshots.get(str(account_name))
            if snapshot is None:
                return ""
            for zone in snapshot.get("zones") or []:
                if str(zone.get("id") or "") == target:
                    return str(zone.get("name") or "")
        return ""

    def refresh_target_error(
        self, account: dict[str, Any], zone_id: str
    ) -> str:
        """检查账号快照能否刷新目标；可刷新返回空字符串，否则返回不可重试提示。"""
        self.ensure_loaded()
        name = gateway.account_name(account)
        fingerprint = account_fingerprint(account)
        target_id = str(zone_id or "").strip()
        with self._lock:
            snapshot = self._snapshots.get(name)
            if (
                snapshot is None
                or not snapshot.get("synced_at")
                or snapshot.get("config_fingerprint") != fingerprint
            ):
                return "账号目录快照不存在，请先完整同步该账号"
            if not any(
                str(item.get("id") or "") == target_id
                for item in snapshot.get("zones") or []
            ):
                return "域名已不在目录快照中，请重新同步该账号"
        return ""

    def refresh_zone_in_snapshot(
        self,
        account: dict[str, Any],
        zone_id: str,
        zone: dict[str, Any],
    ) -> dict[str, Any]:
        """用单个 zone 详情精确替换目标账号快照条目并写穿 SQLite。

        目标条目 synced_at 更新为本次刷新时间；仅更新已有成功快照中的
        匹配条目，保留其他条目与账号级 synced_at、last_attempt_at、
        last_error 与 zone_count；写库失败不推翻内存更新。
        """
        self.ensure_loaded()
        name = gateway.account_name(account)
        fingerprint = account_fingerprint(account)
        normalized = gateway.normalize_zone(zone)
        if normalized is None:
            return {
                "ok": False,
                "reason": "invalid_zone",
                "message": "返回的域名信息无效或缺少必填字段",
                "db_error": "",
                "revision": self.revision,
            }
        target_id = str(zone_id or "").strip()
        with self._lock:
            snapshot = self._snapshots.get(name)
            if (
                snapshot is None
                or not snapshot.get("synced_at")
                or snapshot.get("config_fingerprint") != fingerprint
            ):
                return {
                    "ok": False,
                    "reason": "missing_snapshot",
                    "message": "账号目录快照不存在，请先完整同步该账号",
                    "db_error": "",
                    "revision": self._revision,
                }
            zones = list(snapshot.get("zones") or [])
            index = next(
                (
                    pos
                    for pos, item in enumerate(zones)
                    if str(item.get("id") or "") == target_id
                ),
                -1,
            )
            if index < 0:
                return {
                    "ok": False,
                    "reason": "missing_item",
                    "message": "域名已不在目录快照中，请重新同步该账号",
                    "db_error": "",
                    "revision": self._revision,
                }
            refreshed_at = _utc_now()
            normalized["synced_at"] = refreshed_at
            zones[index] = normalized
            snapshot["zones"] = zones
            self._commit_versions[name] = (
                self._commit_versions.get(name, 0) + 1
            )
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
                        "synced_at": str(snapshot.get("synced_at") or ""),
                        "last_attempt_at": str(
                            snapshot.get("last_attempt_at") or ""
                        ),
                        "last_error": str(snapshot.get("last_error") or ""),
                    }
                )
            except Exception as exc:  # noqa: BLE001 - 写库失败不推翻内存更新
                db_error = str(exc).strip() or "写入本地数据库失败"
            return {
                "ok": True,
                "reason": "",
                "message": "",
                "db_error": db_error,
                "revision": revision,
                "synced_at": refreshed_at,
            }

    def remove_zone_from_refresh_snapshot(
        self,
        account: dict[str, Any],
        zone_id: str,
    ) -> dict[str, Any]:
        """刷新确认目标账号已无此域名时，精确移除失效条目并写穿 SQLite。

        仅移除已成功同步且指纹匹配快照中的匹配条目，保留账号级同步时间、
        最近尝试时间与最近错误；写库失败不推翻内存移除。
        """
        self.ensure_loaded()
        name = gateway.account_name(account)
        fingerprint = account_fingerprint(account)
        target_id = str(zone_id or "").strip()
        with self._lock:
            snapshot = self._snapshots.get(name)
            if (
                snapshot is None
                or not snapshot.get("synced_at")
                or snapshot.get("config_fingerprint") != fingerprint
            ):
                return {
                    "ok": False,
                    "reason": "missing_snapshot",
                    "message": "账号目录快照不存在，请先完整同步该账号",
                    "db_error": "",
                    "revision": self._revision,
                }
            zones = list(snapshot.get("zones") or [])
            remaining = [
                item
                for item in zones
                if str(item.get("id") or "") != target_id
            ]
            if len(remaining) == len(zones):
                return {
                    "ok": False,
                    "reason": "missing_item",
                    "message": "域名已不在目录快照中，请重新同步该账号",
                    "db_error": "",
                    "revision": self._revision,
                }
            snapshot["zones"] = remaining
            self._commit_versions[name] = (
                self._commit_versions.get(name, 0) + 1
            )
            self._revision += 1
            revision = self._revision
            db_error = ""
            try:
                db.upsert_zone_directory_snapshot(
                    {
                        "account": name,
                        "config_fingerprint": fingerprint,
                        "zones_json": json.dumps(remaining, ensure_ascii=False),
                        "zone_count": len(remaining),
                        "synced_at": str(snapshot.get("synced_at") or ""),
                        "last_attempt_at": str(
                            snapshot.get("last_attempt_at") or ""
                        ),
                        "last_error": str(snapshot.get("last_error") or ""),
                    }
                )
            except Exception as exc:  # noqa: BLE001 - 写库失败不推翻内存移除
                db_error = str(exc).strip() or "写入本地数据库失败"
            return {
                "ok": True,
                "reason": "",
                "message": "",
                "db_error": db_error,
                "revision": revision,
            }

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
                account_synced_at = (
                    str(snapshot.get("synced_at") or "")
                    if snapshot is not None
                    else ""
                )
                account_rows.append(
                    {
                        "account": name,
                        "zone_count": len(zones),
                        "active_count": active_count,
                        "pending_count": pending_count,
                        "moved_count": moved_count,
                        "synced_at": account_synced_at,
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
                    detail = gateway.copy_zone_fields(zone)
                    items.append(
                        {
                            "account": name,
                            "name": detail["name"],
                            "status": detail["status"],
                            "id": detail["id"],
                            "name_servers": detail["name_servers"],
                            "cf_account_id": detail["cf_account_id"],
                            "cf_account_name": detail["cf_account_name"],
                            "plan_name": detail["plan_name"],
                            "zone_type": detail["zone_type"],
                            "paused": detail["paused"],
                            "development_mode": detail["development_mode"],
                            "created_on": detail["created_on"],
                            "activated_on": detail["activated_on"],
                            "modified_on": detail["modified_on"],
                            "original_name_servers": detail["original_name_servers"],
                            "synced_at": str(detail.get("synced_at") or "")
                            or account_synced_at,
                        }
                    )
            snapshot_payload = {
                "revision": self._revision,
                "generated_at": _utc_now(),
                "ttl_seconds": self._ttl_seconds_unlocked(),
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
