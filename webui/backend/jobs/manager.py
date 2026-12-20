# -*- coding: utf-8 -*-
"""任务管理器：线程池调度、取消、历史落盘与缓存失效。"""

from __future__ import annotations

import itertools
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from typing import Any, Callable, Optional

from .. import db
from ..services import records as records_service
from ..services import zones as zones_service
from .context import _ensure_log_listener, _job_local
from .models import Job

_counter = itertools.count(1)


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())


class JobManager:
    """任务管理器：提交/查询/取消/历史。"""

    def __init__(self, max_workers: int = 4) -> None:
        self._pool = ThreadPoolExecutor(max_workers=max_workers)
        self._jobs: dict[str, Job] = {}
        self._lock = Lock()
        _ensure_log_listener()

    def submit(
        self,
        label: str,
        kind: str,
        func: Callable[..., None],
        account_names: list[str],
        **kwargs: Any,
    ) -> str:
        job_id = f"job-{next(_counter):04d}"
        params = dict(kwargs.get("params") or {})
        speed = dict(kwargs.get("speed") or {})
        job = Job(
            id=job_id,
            label=label,
            kind=kind,
            mode=str(params.get("mode", "update")),
            account_names=list(account_names),
            params=params,
            speed=speed,
            dry_run=bool(kwargs.get("dry_run", True)),
            status="pending",
            created_at=_now_iso(),
        )
        for name in account_names:
            job.account_status[name] = "pending"
        with self._lock:
            self._jobs[job_id] = job
        self._pool.submit(self._run, job, func, kwargs)
        return job_id

    def _run(self, job: Job, func: Callable[..., None], kwargs: Any) -> None:
        _job_local.current = job
        job.status = "running"
        try:
            func(job, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 任务异常转失败态，不抛给线程池
            job.status = "failed"
            job.error = str(exc)
            job.append_log(f"[JOB-ERR] {exc}")
        finally:
            if job.status == "running":
                job.status = "done"
            job.finished_at = _now_iso()
            # 执行任务可能改动多个账号/域名；结束后清空记录缓存，避免刷新读到旧记录。
            # 建域/删域/provision 还会改变域名列表，一并失效 zone 缓存。
            if job.kind != "preview":
                records_service.invalidate()
                if job.mode in {"add", "delete_zone", "provision"}:
                    zones_service.invalidate()
            try:
                db.upsert_history(
                    {
                        "id": job.id,
                        "mode": job.mode,
                        "status": job.status,
                        "label": job.label,
                        "accounts": ",".join(job.account_names),
                        "exit_code": job.exit_code,
                        "created_at": job.created_at,
                        "finished_at": job.finished_at,
                    }
                )
            except Exception:
                pass
            _job_local.current = None

    def get(self, job_id: str) -> Optional[Job]:
        with self._lock:
            return self._jobs.get(job_id)

    def list(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            jobs = list(self._jobs.values())[-limit:]
        return [j.snapshot() for j in reversed(jobs)]

    def cancel(self, job_id: str) -> bool:
        job = self.get(job_id)
        if job is None or job.status not in {"pending", "running"}:
            return False
        job.stop_event.set()
        job.append_log("[JOB] 已请求取消，等待工作线程退出")
        return True
