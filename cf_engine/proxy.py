# -*- coding: utf-8 -*-
"""出口代理校验、代理文件读取与线程安全代理池。"""

from __future__ import annotations

import time
from threading import Lock, local as thread_local
from urllib.parse import urlparse

from .constants import PROXY_DEFAULT_MODE, PROXY_FAILURE_COOLDOWN
from .log_bus import log_print


def sanitize_proxy_url(url: str) -> str:
    """脱敏代理 URL：去掉 userinfo，仅保留 scheme://host:port，用于日志展示。"""
    try:
        parsed = urlparse(str(url).strip())
        host = parsed.hostname or ""
        port = f":{parsed.port}" if parsed.port else ""
        scheme = (parsed.scheme or "http").lower()
        return f"{scheme}://{host}{port}" if host else "***"
    except (ValueError, TypeError):
        return "***"


def validate_proxy_url(url: str) -> str:
    """校验代理 URL，返回规范化后的原始串（保留凭证供 requests 使用）。

    仅支持 http/https（requests 原生支持，无需额外依赖）。
    """
    text = str(url or "").strip()
    parsed = urlparse(text)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError(
            f"代理地址格式错误，需为 http(s)://[user:pass@]host:port，收到: {url}"
        )
    return text


def load_proxy_file(path: str) -> list[str]:
    """读取代理文件，每行一个 URL，空行与 # 注释忽略。"""
    proxies: list[str] = []
    try:
        with open(path, "r", encoding="utf-8") as file_obj:
            for line_no, raw_line in enumerate(file_obj, start=1):
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                try:
                    proxies.append(validate_proxy_url(line))
                except ValueError as exc:
                    log_print(f"[WARN] 代理文件第 {line_no} 行无效，已跳过: {exc}")
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"代理文件不存在: {path}") from exc
    return proxies


class ProxyPool:
    """线程安全的出口代理池（HTTP/HTTPS）。

    作用与边界（诚实说明）：
    - 代理切换改变的是出口 IP 与链路，可缓解 egress-IP 级限流/封禁、
      本地链路故障，并在网络错误时自动切换，提高重试成功率；
    - Cloudflare REST 配额按 credential 计算（1200/5min），换代理
      不能提高该配额，配额侧仍需依靠请求间隔配置。
    - 模式：round-robin（逐请求轮转，默认）、sticky（每线程固定一个）、
      failover（首个健康代理，仅故障时切换）。
    - 网络错误（RequestException）触发故障标记与冷却；429/5xx 属于
      服务端语义，不标记代理故障（round-robin 下次自然换出口）。
    """

    def __init__(
        self,
        urls: list[str],
        mode: str = PROXY_DEFAULT_MODE,
        failure_cooldown: float = PROXY_FAILURE_COOLDOWN,
    ):
        if mode not in {"round-robin", "sticky", "failover"}:
            raise ValueError(f"不支持的代理模式: {mode}")
        unique = list(dict.fromkeys(urls))
        if not unique:
            raise ValueError("代理池为空")
        self._urls = unique
        self._mode = mode
        self._cooldown = max(1.0, float(failure_cooldown))
        self._lock = Lock()
        self._counter = 0
        self._current = 0
        self._unhealthy: dict[str, float] = {}
        self._local = thread_local()

    @property
    def urls(self) -> list[str]:
        return list(self._urls)

    @property
    def mode(self) -> str:
        return self._mode

    def sanitized_list(self) -> str:
        return ", ".join(sanitize_proxy_url(url) for url in self._urls)

    def _healthy(self, url: str, now: float) -> bool:
        return self._unhealthy.get(url, 0.0) <= now

    def _pick_fallback(self) -> str:
        """全部不健康时仍选最早过期的，保证请求不被饿死。"""
        return min(self._urls, key=lambda url: self._unhealthy.get(url, 0.0))

    def next_proxy(self) -> str:
        """取下一个出口代理（必定返回一个，不断流）。"""
        now = time.monotonic()
        with self._lock:
            if self._mode == "sticky":
                idx = getattr(self._local, "proxy_index", None)
                if idx is None or not self._healthy(self._urls[idx], now):
                    idx = self._counter % len(self._urls)
                    self._counter += 1
                    self._local.proxy_index = idx
                url = self._urls[idx]
                return url if self._healthy(url, now) else self._pick_fallback()
            if self._mode == "failover":
                url = self._urls[self._current % len(self._urls)]
                if self._healthy(url, now):
                    return url
                for step in range(1, len(self._urls) + 1):
                    candidate = self._urls[(self._current + step) % len(self._urls)]
                    if self._healthy(candidate, now):
                        self._current += step
                        return candidate
                return self._pick_fallback()
            # round-robin
            for _ in range(len(self._urls)):
                url = self._urls[self._counter % len(self._urls)]
                self._counter += 1
                if self._healthy(url, now):
                    return url
            return self._pick_fallback()

    def report_success(self, url: str) -> None:
        with self._lock:
            self._unhealthy.pop(url, None)

    def report_failure(self, url: str) -> None:
        with self._lock:
            self._unhealthy[url] = time.monotonic() + self._cooldown
