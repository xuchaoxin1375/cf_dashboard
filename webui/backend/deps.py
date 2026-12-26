# -*- coding: utf-8 -*-
"""后端依赖注入：配置路径/口令/代理池/任务管理器单例。

供 app.py 路由与测试复用；configure 幂等，可重复调用切换配置。
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from secrets import token_hex
from threading import Lock
from typing import Any, Optional

from . import db, engine_adapter
from .auth_store import (
    PasswordRecord,
    default_auth_file,
    load_record,
    save_record,
    validate_password,
)
from .jobs.manager import JobManager


@dataclass
class ProxyEntry:
    """一条已保存的代理；url 含凭据，只在服务端保存。"""

    id: str
    url: str
    enabled: bool = True


@dataclass
class ProxyConfig:
    """当前进程的代理配置；总开关关闭时仍保留 entries。"""

    enabled: bool = False
    mode: str = "round-robin"
    entries: list[ProxyEntry] = field(default_factory=list)
    lock: Lock = field(default_factory=Lock, repr=False, compare=False)


def new_proxy_id() -> str:
    return token_hex(6)


_config_path: str = ""
_password: str = ""
_auth_file: str = ""
_auth_record: Optional[PasswordRecord] = None
_verified_token_hash: bytes = b""
_proxy_pool: Any = None
_proxy_config: ProxyConfig = ProxyConfig()
_manager: Optional[JobManager] = None
_find_manager: Any = None
_find_batch_manager: Any = None
_zone_batch_manager: Any = None
_moved_removal_manager: Any = None
_list_removal_manager: Any = None
_zone_directory_manager: Any = None
_zone_refresh_manager: Any = None
_zone_export_manager: Any = None
_site_probe_manager: Any = None
_site_probe_scheduler: Any = None
_directory_config_path: str = ""


def configure(
    config_path: str,
    password: str = "",
    proxy_pool: Any = None,
    auth_file: str = "",
) -> None:
    """设置全局依赖并初始化 sqlite（WAL，库文件在配置同目录 cf_web.db）。

    password 是运行时口令，优先级高于 auth_file；
    只传 auth_file 时从哈希文件恢复口令。auth_file 不存在时视为未启用，
    但保留路径供页面修改口令时写入。
    """
    global _config_path, _password, _auth_file, _auth_record
    global _verified_token_hash, _proxy_pool, _proxy_config, _manager
    global _zone_directory_manager, _zone_refresh_manager, _zone_export_manager
    global _directory_config_path
    if config_path != _directory_config_path:
        reset_zone_directory_manager()
        reset_site_probe_manager()
        _directory_config_path = config_path
    _config_path = config_path
    _password = password or ""
    _auth_file = auth_file or ""
    _auth_record = None
    _verified_token_hash = b""
    if _auth_file and not _password:
        _auth_record = load_record(_auth_file)
    _proxy_pool = proxy_pool
    _proxy_config = ProxyConfig()
    if proxy_pool is not None:
        urls = list(getattr(proxy_pool, "urls", []) or [])
        _proxy_config.enabled = bool(urls)
        _proxy_config.mode = str(getattr(proxy_pool, "mode", "") or "round-robin")
        _proxy_config.entries = [
            ProxyEntry(id=new_proxy_id(), url=url, enabled=True) for url in urls
        ]
    if _manager is None:
        _manager = JobManager()
    if config_path:
        try:
            db.init_db(config_path)
        except Exception:
            pass


def get_config_path() -> str:
    return _config_path


def has_password() -> bool:
    """是否启用了访问口令（运行时或口令文件）。"""
    return bool(_password or _auth_record)


def verify_token(token: str | None) -> bool:
    """校验请求头口令；未启用口令时始终通过。

    口令文件模式每次 PBKDF2 校验成本较高，成功一次后缓存令牌摘要；
    口令变更或重新 configure 时清空。
    """
    global _verified_token_hash
    value = token or ""
    if _password:
        return bool(value) and hmac.compare_digest(value, _password)
    if _auth_record:
        normalized = value.strip()
        if not normalized:
            return False
        token_hash = hashlib.sha256(normalized.encode("utf-8")).digest()
        if _verified_token_hash and hmac.compare_digest(
            token_hash, _verified_token_hash
        ):
            return True
        if _auth_record.verify(normalized):
            _verified_token_hash = token_hash
            return True
        return False
    return True


def get_auth_file() -> str:
    """返回当前口令文件路径；未配置时为空。"""
    return _auth_file


def change_password(current: str, new: str) -> str:
    """校验当前口令并持久化新口令；返回写入的文件路径。

    先写文件再替换内存记录，写失败时旧口令继续有效。
    """
    global _password, _auth_file, _auth_record, _verified_token_hash
    if not has_password():
        raise ValueError("当前未启用访问口令")
    if not verify_token(current):
        raise ValueError("当前口令不正确")
    error = validate_password(new)
    if error:
        raise ValueError(error)
    normalized = new.strip()
    if _auth_record and _auth_record.verify(normalized):
        raise ValueError("新口令不能与当前口令相同")
    if not _auth_record and _password and hmac.compare_digest(
        normalized, _password
    ):
        raise ValueError("新口令不能与当前口令相同")

    path = _auth_file or default_auth_file()
    record = save_record(path, normalized)
    _auth_file = path
    _auth_record = record
    _password = ""
    _verified_token_hash = b""
    return path


def get_proxy_pool() -> Any:
    return _proxy_pool


def get_proxy_config() -> ProxyConfig:
    return _proxy_config


def set_proxy_pool(proxy_pool: Any) -> None:
    """替换全局代理池；新发起的请求生效，进行中的任务保留原池。"""
    global _proxy_pool
    _proxy_pool = proxy_pool


def get_manager() -> JobManager:
    global _manager
    if _manager is None:
        _manager = JobManager()
    return _manager


def get_find_manager() -> Any:
    """跨账号扫描注册表单例；延迟导入避免与 services.find 循环依赖。"""
    global _find_manager
    if _find_manager is None:
        from .services.find import FindScanManager

        _find_manager = FindScanManager()
    return _find_manager


def reset_find_manager() -> None:
    """测试或重新配置时释放扫描线程池。"""
    global _find_manager
    reset_find_batch_manager()
    if _find_manager is not None:
        try:
            _find_manager.shutdown()
        except Exception:
            pass
        _find_manager = None


def get_find_batch_manager() -> Any:
    """跨账号批量查找任务注册表单例；延迟导入避免与 services 循环依赖。"""
    global _find_batch_manager
    if _find_batch_manager is None:
        from .services.find_batch import FindBatchManager

        _find_batch_manager = FindBatchManager()
    return _find_batch_manager


def reset_find_batch_manager() -> None:
    """测试或重新配置时释放批量查找线程池与任务。"""
    global _find_batch_manager
    if _find_batch_manager is not None:
        try:
            _find_batch_manager.shutdown()
        except Exception:
            pass
        _find_batch_manager = None


def get_zone_batch_manager() -> Any:
    """批量建域任务注册表单例；延迟导入避免与路由循环依赖。"""
    global _zone_batch_manager
    if _zone_batch_manager is None:
        from .zone_batches.manager import ZoneBatchManager

        _zone_batch_manager = ZoneBatchManager()
    return _zone_batch_manager


def reset_zone_batch_manager() -> None:
    """测试或重新配置时释放批量建域线程池与任务。"""
    global _zone_batch_manager
    if _zone_batch_manager is not None:
        try:
            _zone_batch_manager.shutdown()
        except Exception:
            pass
        _zone_batch_manager = None


def get_moved_removal_manager() -> Any:
    """待迁移域名移除任务注册表单例；延迟导入避免与路由循环依赖。"""
    global _moved_removal_manager
    if _moved_removal_manager is None:
        from .zone_removals.manager import MovedRemovalManager

        _moved_removal_manager = MovedRemovalManager()
    return _moved_removal_manager


def reset_moved_removal_manager() -> None:
    """测试或重新配置时释放待迁移域名移除线程池与任务。"""
    global _moved_removal_manager
    if _moved_removal_manager is not None:
        try:
            _moved_removal_manager.shutdown()
        except Exception:
            pass
        _moved_removal_manager = None


def get_list_removal_manager() -> Any:
    """按清单移除域名任务注册表单例；延迟导入避免循环依赖。"""
    global _list_removal_manager
    if _list_removal_manager is None:
        from .zone_removals.list_manager import ListRemovalManager

        _list_removal_manager = ListRemovalManager()
    return _list_removal_manager


def reset_list_removal_manager() -> None:
    """测试或重新配置时释放按清单移除线程池与任务。"""
    global _list_removal_manager
    if _list_removal_manager is not None:
        try:
            _list_removal_manager.shutdown()
        except Exception:
            pass
        _list_removal_manager = None


def get_zone_directory_manager() -> Any:
    """跨账号域名目录管理器单例；延迟导入避免循环依赖。"""
    global _zone_directory_manager
    if _zone_directory_manager is None:
        from .zone_directory.manager import ZoneDirectoryManager

        _zone_directory_manager = ZoneDirectoryManager()
    return _zone_directory_manager


def get_zone_directory_store() -> Any:
    """目录快照存储单例，供 services.zones 门面复用。"""
    return get_zone_directory_manager().store


def get_zone_refresh_manager() -> Any:
    """所选域名刷新任务管理器单例；复用目录快照存储。"""
    global _zone_refresh_manager
    if _zone_refresh_manager is None:
        from .zone_directory.refresh_manager import ZoneRefreshManager

        _zone_refresh_manager = ZoneRefreshManager(
            store=get_zone_directory_store()
        )
    return _zone_refresh_manager


def reset_zone_refresh_manager() -> None:
    """测试或配置切换时释放刷新任务线程池与任务快照。"""
    global _zone_refresh_manager
    if _zone_refresh_manager is not None:
        try:
            _zone_refresh_manager.shutdown()
        except Exception:
            pass
        _zone_refresh_manager = None


def get_zone_export_manager() -> Any:
    """在线详细导出任务管理器单例；复用目录快照存储查询展示名。"""
    global _zone_export_manager
    if _zone_export_manager is None:
        from .zone_directory.export_manager import ZoneExportManager

        _zone_export_manager = ZoneExportManager(
            store=get_zone_directory_store()
        )
    return _zone_export_manager


def reset_zone_export_manager() -> None:
    """测试或配置切换时释放导出任务线程池与任务快照。"""
    global _zone_export_manager
    if _zone_export_manager is not None:
        try:
            _zone_export_manager.shutdown()
        except Exception:
            pass
        _zone_export_manager = None


def reset_zone_directory_manager() -> None:
    """测试或配置切换时释放同步线程池、刷新/导出任务与目录快照存储。"""
    global _zone_directory_manager
    reset_zone_refresh_manager()
    reset_zone_export_manager()
    if _zone_directory_manager is not None:
        try:
            _zone_directory_manager.shutdown()
        except Exception:
            pass
        _zone_directory_manager = None


def get_site_probe_manager() -> Any:
    """网站拨测领域服务单例；延迟导入避免循环依赖。"""
    global _site_probe_manager
    if _site_probe_manager is None:
        from .site_probes.manager import SiteProbeManager

        _site_probe_manager = SiteProbeManager()
    return _site_probe_manager


def reset_site_probe_scheduler() -> None:
    """停止网站拨测定时线程（测试或配置切换用）。"""
    global _site_probe_scheduler
    if _site_probe_scheduler is not None:
        try:
            _site_probe_scheduler.stop()
        except Exception:
            pass
        _site_probe_scheduler = None


def get_site_probe_scheduler() -> Any:
    """网站拨测定时调度线程单例；随应用生命周期启停。"""
    global _site_probe_scheduler
    if _site_probe_scheduler is None:
        from .site_probes.scheduler import SiteProbeScheduler

        _site_probe_scheduler = SiteProbeScheduler(get_site_probe_manager())
    return _site_probe_scheduler


def reset_site_probe_manager() -> None:
    """测试或配置切换时停止定时线程并释放拨测轮次线程池。"""
    reset_site_probe_scheduler()
    global _site_probe_manager
    if _site_probe_manager is not None:
        try:
            _site_probe_manager.shutdown()
        except Exception:
            pass
        _site_probe_manager = None


def get_accounts() -> list[dict]:
    if not _config_path:
        return []
    return engine_adapter.get_accounts(_config_path)


def default_dirs() -> dict[str, str]:
    """快照/导出默认目录：派生自配置文件所在目录。"""
    import os

    parent = os.path.dirname(os.path.abspath(_config_path)) if _config_path else ""
    if parent and os.path.isdir(parent):
        return {
            "backup_dir": os.path.join(parent, "cf_backup"),
            "export_dir": os.path.join(parent, "cf_export"),
        }
    return {"backup_dir": "./cf_backup", "export_dir": "./cf_export"}
