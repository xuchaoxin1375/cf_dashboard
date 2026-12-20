# -*- coding: utf-8 -*-
"""请求限速、重试等待解析与自适应限速器。"""

from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from threading import Event, Lock
from typing import Mapping, Optional

from .constants import ADAPTIVE_MAX_EXTRA_INTERVAL


def interruptible_sleep(seconds: float, stop_event: Optional[Event] = None) -> None:
    """
    可被 Ctrl+C / stop_event 中断的 sleep。

    普通 time.sleep(300) 在收到 429 后可能长时间卡住。这里把长 sleep 切成短片，
    便于用户中断任务，也便于多线程任务尽快响应 stop_event。
    """
    if seconds <= 0:
        return

    deadline = time.monotonic() + seconds
    while True:
        if stop_event and stop_event.is_set():
            raise KeyboardInterrupt
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 0.5))


def parse_retry_after_seconds(value: Optional[str]) -> Optional[float]:
    """
    解析 Retry-After 响应头。

    RFC 允许 Retry-After 为秒数或 HTTP-date；Cloudflare 文档说明 REST API
    的 retry-after 为秒数，但这里兼容两种格式。
    """
    if not value:
        return None

    raw_value = value.strip()
    try:
        return max(0.0, float(raw_value))
    except ValueError:
        pass

    try:
        retry_at = parsedate_to_datetime(raw_value)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None

    if retry_at.tzinfo is None:
        retry_at = retry_at.replace(tzinfo=timezone.utc)
    return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())


def parse_ratelimit_reset_seconds(value: Optional[str]) -> Optional[float]:
    """
    从 Cloudflare Ratelimit 头中提取需要等待的 reset 时间。

    Cloudflare 示例：
        Ratelimit: "default";r=50;t=30
    其中 r 是剩余额度，t 是窗口重置秒数。若发现 r=0，则返回需要等待的 t。
    """
    if not value:
        return None

    waits: list[float] = []
    for remaining, reset_after in re.findall(r"r=(\d+)\s*;\s*t=(\d+)", value):
        try:
            if int(remaining) <= 0:
                waits.append(float(reset_after))
        except ValueError:
            continue

    if not waits:
        return None
    return max(waits)


def calc_retry_delay(
    headers: Mapping[str, str],
    attempt_index: int,
    base_delay: float,
    max_sleep: float,
) -> float:
    """
    计算限流/临时错误后的退避时间。

    优先级：
    1. retry-after：Cloudflare 明确告诉客户端等待多久。
    2. Ratelimit 中 r=0 的 t：等待当前窗口重置。
    3. 指数退避：兜底处理响应头缺失或网络错误。
    """
    delay = parse_retry_after_seconds(headers.get("retry-after"))
    if delay is None:
        delay = parse_ratelimit_reset_seconds(headers.get("Ratelimit"))
    if delay is None:
        delay = base_delay * (2**attempt_index)
    return min(max(0.0, delay), max_sleep)


class ApiRateLimiter:
    """
    本进程内共享的 Cloudflare API 调用限速器（ floor + 自适应叠加 ）。

    设计要点：
    - 账号多、zone 多时，即使每个账号/zone 线程并发，实际 API 请求仍会被统一限速。
    - 限速器只影响本脚本进程内的请求，无法感知其他脚本或 Cloudflare Dashboard。
      因此保守模式默认使用 0.5 秒/请求，为外部调用留出余量。
    - 该限速器是“最小请求间隔”模型，简单、可维护，不依赖第三方包。
    - 自适应部分只在触发 429/可重试错误后临时叠加等待；无错误时保持用户配置
      的 floor 不变，小账号快速场景不受影响（不漏优先、速度其次）。
    """

    def __init__(self, min_interval: float = 0.0, stop_event: Optional[Event] = None):
        self.min_interval = max(0.0, float(min_interval or 0.0))
        self._stop_event = stop_event or Event()
        self._lock = Lock()
        self._next_allowed_at = 0.0
        self._adaptive_extra = 0.0

    @property
    def enabled(self) -> bool:
        return self.min_interval > 0 or self._adaptive_extra > 0

    @property
    def adaptive_extra(self) -> float:
        with self._lock:
            return self._adaptive_extra

    def note_rate_limited(self) -> None:
        """记录一次限流/可重试错误，临时放大后续等待间隔。"""
        with self._lock:
            if self._adaptive_extra <= 0:
                self._adaptive_extra = 0.5
            else:
                self._adaptive_extra = min(
                    ADAPTIVE_MAX_EXTRA_INTERVAL, self._adaptive_extra * 2.0
                )

    def note_success(self) -> None:
        """记录一次成功，逐步衰减自适应叠加。"""
        with self._lock:
            if self._adaptive_extra > 0:
                self._adaptive_extra = max(0.0, self._adaptive_extra * 0.9)
                if self._adaptive_extra < 0.05:
                    self._adaptive_extra = 0.0

    def wait(self) -> None:
        """在发起 API 请求前调用，确保相邻请求至少间隔 floor + 自适应秒数。"""
        while True:
            if self._stop_event.is_set():
                raise KeyboardInterrupt

            with self._lock:
                interval = self.min_interval + self._adaptive_extra
                if interval <= 0:
                    return
                now = time.monotonic()
                wait_seconds = self._next_allowed_at - now
                if wait_seconds <= 0:
                    self._next_allowed_at = now + interval
                    return

            interruptible_sleep(min(wait_seconds, 0.5), self._stop_event)
