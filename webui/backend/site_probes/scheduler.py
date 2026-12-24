# -*- coding: utf-8 -*-
"""网站拨测定时线程：按固定短间隔唤醒管理器检查定时条件。

单次 tick 异常记录日志后线程继续存活；测试可直接调用
`manager.tick_schedule(now)`，不依赖真实等待。
"""

from __future__ import annotations

import logging
from threading import Event, Lock, Thread
from typing import Any

logger = logging.getLogger(__name__)


class SiteProbeScheduler:
    def __init__(
        self,
        manager: Any,
        tick_seconds: float = 1.0,
    ) -> None:
        self._manager = manager
        self._tick_seconds = max(0.05, float(tick_seconds))
        self._stop_event = Event()
        self._thread: Thread | None = None
        self._lock = Lock()

    @property
    def running(self) -> bool:
        with self._lock:
            return bool(self._thread is not None and self._thread.is_alive())

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = Thread(
                target=self._loop,
                name="site-probe-scheduler",
                daemon=True,
            )
            self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop_event.set()
        with self._lock:
            thread = self._thread
            self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=max(0.1, float(timeout)))

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._manager.tick_schedule()
            except Exception:  # noqa: BLE001 - 定时线程必须继续存活
                logger.exception("网站拨测定时检查失败")
            if self._stop_event.wait(self._tick_seconds):
                break
