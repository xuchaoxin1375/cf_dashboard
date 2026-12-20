# -*- coding: utf-8 -*-
"""引擎日志输出与全局监听器总线。"""

from __future__ import annotations

import builtins
from threading import Lock
from typing import Callable



_LOG_LISTENERS: list[Callable[[str], None]] = []
_LOG_LISTENERS_LOCK = Lock()


def add_log_listener(listener: Callable[[str], None]) -> None:
    """注册全局日志监听器（幂等）；回调异常不影响正常输出。"""
    with _LOG_LISTENERS_LOCK:
        if listener not in _LOG_LISTENERS:
            _LOG_LISTENERS.append(listener)


def remove_log_listener(listener: Callable[[str], None]) -> None:
    """移除已注册的全局日志监听器。"""
    with _LOG_LISTENERS_LOCK:
        try:
            _LOG_LISTENERS.remove(listener)
        except ValueError:
            pass


def log_print(*args, **kwargs) -> None:
    """输出到控制台，并分发给已注册的全局日志监听器。"""
    sep = kwargs.get("sep", " ")
    if sep is None:
        sep = " "
    message = sep.join(str(arg) for arg in args)
    with _LOG_LISTENERS_LOCK:
        listeners = list(_LOG_LISTENERS)
    for listener in listeners:
        try:
            listener(message)
        except Exception:
            pass
    builtins.print(*args, **kwargs)
