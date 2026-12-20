# -*- coding: utf-8 -*-
"""任务执行线程的日志上下文与全局引擎日志监听注册。"""

from __future__ import annotations

import threading
from threading import Lock

from .. import engine_adapter

_job_local = threading.local()
_log_listener_registered = False
_log_listener_lock = Lock()


def _ensure_log_listener() -> None:
    global _log_listener_registered
    with _log_listener_lock:
        if _log_listener_registered:
            return

        def _relay(text: str) -> None:
            current = getattr(_job_local, "current", None)
            if current is not None:
                try:
                    current.append_log(text)
                except Exception:
                    pass

        engine_adapter.add_log_listener(_relay)
        _log_listener_registered = True
