# -*- coding: utf-8 -*-
"""Cloudflare API 传输层：认证、限速、重试与请求异常记录。"""

from __future__ import annotations

import re
from threading import Event, Lock, local as thread_local
from typing import Any, Callable, NoReturn, Optional

import requests

from .constants import (
    DEFAULT_API_MAX_RETRIES,
    DEFAULT_API_RETRY_BASE_DELAY,
    DEFAULT_API_RETRY_MAX_SLEEP,
    RETRYABLE_HTTP_STATUS,
)
from .domain import is_rate_limit_api_payload
from .failures import classify_failure
from .log_bus import log_print
from .models import RequestAnomaly, utc_now_iso
from .proxy import ProxyPool
from .rate_limit import ApiRateLimiter, calc_retry_delay, interruptible_sleep


class CloudflareClientBase:
    """Cloudflare API 传输与认证基类；领域操作由后续模块扩展。"""

    BASE_URL = "https://api.cloudflare.com/client/v4"

    def __init__(
        self,
        auth_method: str,
        api_token: Optional[str] = None,
        api_email: Optional[str] = None,
        api_key: Optional[str] = None,
        max_workers: int = 5,
        print_lock: Optional[Lock] = None,
        stop_event: Optional[Event] = None,
        account_name: str = "unknown",
        rate_limiter: Optional[ApiRateLimiter] = None,
        api_max_retries: int = DEFAULT_API_MAX_RETRIES,
        api_retry_base_delay: float = DEFAULT_API_RETRY_BASE_DELAY,
        api_retry_max_sleep: float = DEFAULT_API_RETRY_MAX_SLEEP,
        explicit_domains: Optional[list[str]] = None,
        proxy_pool: Optional[ProxyPool] = None,
    ):
        self.max_workers = max_workers
        self.account_name = account_name
        self._explicit_domains = explicit_domains
        self._print_lock = print_lock or Lock()
        self._stop_event = stop_event or Event()
        self._thread_local = thread_local()
        self._rate_limiter = rate_limiter
        self._proxy_pool = proxy_pool
        # 可选进度回调 progress_cb(zone_name, state)，state 为 done/error/cancelled。
        # Web 任务层可设置以接收 zone 级进度；回调异常不影响引擎。
        self.progress_cb: Optional[Callable[[str, str], None]] = None
        # 可选输出监听器(例如 Web 批量建域解析重试日志)；回调异常不影响日志与请求。
        self._output_listener: Optional[Callable[[str], None]] = None
        self._api_max_retries = max(0, int(api_max_retries))
        self._api_retry_base_delay = max(0.1, float(api_retry_base_delay))
        self._api_retry_max_sleep = max(1.0, float(api_retry_max_sleep))
        # 账号 ID 缓存:zone 创建、邮箱转发等接口需要,按凭证解析一次即可。
        self._account_id: Optional[str] = None
        self._account_id_loaded = False
        # 请求异常历史：请求出现失败尝试（含重试后成功）就记一条，
        # 供账号结束后输出“请求异常汇总/清单”。zone id→name 缓存用于定位。
        self._anomalies: list[RequestAnomaly] = []
        self._anomaly_lock = Lock()
        self._zone_names: dict[str, str] = {}

        if auth_method == "token":
            if not api_token:
                raise ValueError("API Token 不能为空")
            self._headers = {
                "Authorization": f"Bearer {api_token}",
                "Content-Type": "application/json",
            }
        elif auth_method == "key":
            if not api_email or not api_key:
                raise ValueError("API Email 和 API Key 不能为空")
            self._headers = {
                "X-Auth-Email": api_email,
                "X-Auth-Key": api_key,
                "Content-Type": "application/json",
            }
        else:
            raise ValueError("auth_method 仅支持 token 或 key")

    def _get_session(self) -> requests.Session:
        """为当前线程获取/创建 requests.Session。"""
        session = getattr(self._thread_local, "session", None)
        if session is None:
            session = requests.Session()
            session.headers.update(self._headers)
            self._thread_local.session = session
        return session

    def set_output_listener(
        self, listener: Optional[Callable[[str], None]]
    ) -> None:
        """设置本 updater 的输出监听器；回调异常不影响日志与请求。"""
        self._output_listener = listener

    def stop_requested(self) -> bool:
        """是否已请求停止(供 Web 侧只读判断)。"""
        return self._stop_event.is_set()

    def _safe_print(self, *args, **kwargs) -> None:
        """多线程环境下串行打印，并通知可选输出监听器。"""
        listener = self._output_listener
        if listener is not None:
            sep = kwargs.get("sep", " ")
            if sep is None:
                sep = " "
            try:
                listener(sep.join(str(arg) for arg in args))
            except Exception:
                pass
        with self._print_lock:
            log_print(*args, **kwargs)

    def _should_stop(self) -> bool:
        return self._stop_event.is_set()

    def _check_stop(self) -> None:
        if self._should_stop():
            raise KeyboardInterrupt

    def api_request(self, method: str, endpoint: str, **kwargs) -> dict:
        """受控公开传输入口，供 Web 适配层复用限速、重试与异常记录。"""
        return self._request(method, endpoint, **kwargs)

    def _request(self, method: str, endpoint: str, **kwargs) -> dict:
        """
        统一处理 Cloudflare API 请求、限速和重试。

        限流处理策略：
        - 请求前先经过 ApiRateLimiter，控制本脚本进程内的总体请求间隔。
        - 收到 HTTP 429 时，优先使用 retry-after，其次使用 Ratelimit 头中的 t。
        - 对 RETRYABLE_HTTP_STATUS（含 Cloudflare 520~527/530）与短暂网络错误
          做有限次数指数退避重试；401/403/404 等语义错误直接失败记账。
        - HTTP 200 + success:false 若为限流载荷，同样走 429 退避重试。
        - 每次限流/可重试错误会通知限速器临时叠加等待；成功则逐步衰减，
          因此小账号快速场景不受影响，大批量限流场景自动变慢但不丢。
        """
        url = f"{self.BASE_URL}{endpoint}"
        last_error = ""
        last_status = ""
        failed_attempts: list[str] = []
        failed_statuses: list[str] = []

        def record_final_failure(
            message: str,
            http_status: str = "",
            cause: BaseException | None = None,
        ) -> NoReturn:
            """记录最终失败（含重试耗尽）并抛出，保证异常报告不遗漏。"""
            self._record_request_anomaly(
                method=method,
                endpoint=endpoint,
                attempts=len(failed_attempts) + 1,
                error=message,
                resolved=False,
                http_status=http_status,
            )
            if cause is not None:
                raise Exception(message) from cause  # noqa: TRY002 - 保持既有异常契约
            raise Exception(message)  # noqa: TRY002 - 保持既有异常契约

        for attempt in range(self._api_max_retries + 1):
            self._check_stop()
            if self._rate_limiter:
                self._rate_limiter.wait()
            proxy_url = self._proxy_pool.next_proxy() if self._proxy_pool else None
            proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None

            try:
                resp = self._get_session().request(
                    method, url, timeout=30, proxies=proxies, **kwargs
                )
            except requests.RequestException as exc:
                if self._proxy_pool and proxy_url:
                    self._proxy_pool.report_failure(proxy_url)
                if self._rate_limiter:
                    self._rate_limiter.note_rate_limited()
                last_error = f"网络请求失败: {exc}"
                last_status = ""
                if attempt >= self._api_max_retries:
                    record_final_failure(last_error, "", exc)
                failed_attempts.append(last_error)
                failed_statuses.append("")

                delay = min(
                    self._api_retry_base_delay * (2**attempt),
                    self._api_retry_max_sleep,
                )
                self._safe_print(
                    f"[RETRY] {method} {endpoint} 网络错误，{delay:.1f}s 后重试 "
                    f"({attempt + 1}/{self._api_max_retries})"
                )
                interruptible_sleep(delay, self._stop_event)
                continue

            status = resp.status_code
            if status in RETRYABLE_HTTP_STATUS:
                if self._rate_limiter:
                    self._rate_limiter.note_rate_limited()
                last_error = f"HTTP {status}: {resp.text[:300]}"
                last_status = str(status)
                if attempt >= self._api_max_retries:
                    record_final_failure(last_error, last_status)
                failed_attempts.append(last_error)
                failed_statuses.append(last_status)

                delay = calc_retry_delay(
                    resp.headers,
                    attempt_index=attempt,
                    base_delay=self._api_retry_base_delay,
                    max_sleep=self._api_retry_max_sleep,
                )
                label = "触发 Cloudflare 限流" if status == 429 else "服务端临时错误"
                self._safe_print(
                    f"[RETRY] {method} {endpoint} {label} {status}，"
                    f"{delay:.1f}s 后重试 ({attempt + 1}/{self._api_max_retries})"
                )
                interruptible_sleep(delay, self._stop_event)
                continue

            try:
                data = resp.json()
            except ValueError as exc:
                # 可重试状态已在上一步处理；此处非 JSON 视为硬失败。
                record_final_failure(
                    f"HTTP {status}: 返回非 JSON 内容: {resp.text[:300]}",
                    str(status) if not resp.ok else "",
                    exc,
                )

            if not resp.ok or not data.get("success"):
                if is_rate_limit_api_payload(data):
                    if self._rate_limiter:
                        self._rate_limiter.note_rate_limited()
                    last_error = (
                        f"HTTP {status}, API 限流载荷: {data.get('errors', [])}"
                    )
                    last_status = str(status) if not resp.ok else ""
                    if attempt >= self._api_max_retries:
                        record_final_failure(last_error, last_status)
                    failed_attempts.append(last_error)
                    failed_statuses.append(last_status)
                    delay = calc_retry_delay(
                        resp.headers,
                        attempt_index=attempt,
                        base_delay=self._api_retry_base_delay,
                        max_sleep=self._api_retry_max_sleep,
                    )
                    self._safe_print(
                        f"[RETRY] {method} {endpoint} 限流载荷，"
                        f"{delay:.1f}s 后重试 ({attempt + 1}/{self._api_max_retries})"
                    )
                    interruptible_sleep(delay, self._stop_event)
                    continue
                record_final_failure(
                    f"HTTP {status}, API 请求失败: {data.get('errors', [])}",
                    str(status) if not resp.ok else "",
                )

            if failed_attempts:
                self._record_request_anomaly(
                    method=method,
                    endpoint=endpoint,
                    attempts=len(failed_attempts) + 1,
                    error=failed_attempts[-1],
                    resolved=True,
                    http_status=failed_statuses[-1] if failed_statuses else "",
                )
            if self._rate_limiter:
                self._rate_limiter.note_success()
            if self._proxy_pool and proxy_url:
                self._proxy_pool.report_success(proxy_url)
            return data

        record_final_failure(
            last_error or f"API 请求失败: {method} {endpoint}", last_status
        )

    def _zone_name_for_endpoint(self, endpoint: str) -> tuple[str, str]:
        """从 /zones/<id>/... 端点解析 zone id 与已知名称。"""
        match = re.search(r"/zones/([0-9a-fA-F]{32})(?:/|$)", endpoint)
        if not match:
            return "", ""
        zone_id = match.group(1)
        return zone_id, self._zone_names.get(zone_id, "")

    def _record_request_anomaly(
        self,
        method: str,
        endpoint: str,
        attempts: int,
        error: str,
        resolved: bool,
        http_status: str = "",
    ) -> None:
        """记录一条请求异常（含重试后成功），线程安全。"""
        zone_id, zone = self._zone_name_for_endpoint(endpoint)
        kind = classify_failure(error)[0]
        anomaly = RequestAnomaly(
            account=self.account_name,
            method=method,
            endpoint=endpoint,
            zone_id=zone_id,
            zone=zone,
            kind=kind,
            http_status=http_status,
            attempts=attempts,
            resolved=resolved,
            error=error,
            timestamp=utc_now_iso(),
        )
        with self._anomaly_lock:
            self._anomalies.append(anomaly)

    def request_anomalies(self) -> list[dict[str, Any]]:
        """返回本账号的请求异常清单（按发生顺序，供汇总/导出）。"""
        with self._anomaly_lock:
            return [anomaly.to_row() for anomaly in self._anomalies]

    def get_account_id(self) -> Optional[str]:
        """解析当前凭证可访问的账号 ID(取第一个),结果缓存。

        部分接口(创建 zone、邮箱转发)需要 account id。若凭证无权访问
        /accounts(例如仅 zone 级权限),返回 None 而不是抛错,由调用方决定降级行为。
        """
        if self._account_id_loaded:
            return self._account_id
        self._account_id_loaded = True
        try:
            data = self._request("GET", "/accounts", params={"page": 1, "per_page": 50})
        except Exception as exc:  # noqa: BLE001 - 无权限时降级为 None
            self._safe_print(f"  [WARN] 获取账号 ID 失败,将不带 account 继续: {exc}")
            self._account_id = None
            return None
        for account in data.get("result", []):
            if not isinstance(account, dict):
                continue
            account_id = account.get("id")
            if account_id:
                self._account_id = account_id
                return account_id
        self._account_id = None
        return None
