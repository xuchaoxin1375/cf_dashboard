# -*- coding: utf-8 -*-
"""zone 列表、创建、激活检查与 zone 级设置。"""

from __future__ import annotations

import time
from typing import Any, Callable, Mapping, Optional

from .client import CloudflareClientBase
from .domain import get_main_domain_name_from_str
from .rate_limit import interruptible_sleep


class ZoneOperations(CloudflareClientBase):
    """Cloudflare zone 查询、创建与设置操作。"""

    def zone_exists(self, domain: str) -> bool:
        """快速检查某域名/zone 是否存在于当前账号。"""
        target = (get_main_domain_name_from_str(domain) or domain.strip()).lower()
        data = self._request(
            "GET",
            "/zones",
            params={"name": target, "page": 1, "per_page": 1, "status": "active"},
        )
        for zone in data.get("result", []):
            if zone.get("name", "").lower() == target:
                return True
        return False

    def get_all_zones(self) -> list[dict]:
        """分页读取当前账号下所有 zone。"""
        zones: list[dict] = []
        page = 1
        while True:
            self._check_stop()
            data = self._request("GET", "/zones", params={"page": page, "per_page": 50})
            zones.extend(data.get("result", []))

            result_info = data.get("result_info", {})
            total_pages = int(result_info.get("total_pages", 1) or 1)
            if page >= total_pages:
                break
            page += 1
            # 分页间隔走可中断 sleep；真正的请求节流由 ApiRateLimiter 承担。
            interruptible_sleep(0.2, self._stop_event)
        for zone in zones:
            zone_id = str(zone.get("id") or "")
            zone_name = str(zone.get("name") or "")
            if zone_id and zone_name:
                self._zone_names[zone_id] = zone_name
        return zones

    def get_zone_by_name(self, domain: str) -> Optional[dict]:
        """按域名查询 zone 详情;不存在返回 None。"""
        target = (get_main_domain_name_from_str(domain) or domain.strip()).lower()
        data = self._request(
            "GET", "/zones", params={"name": target, "page": 1, "per_page": 1}
        )
        for zone in data.get("result", []):
            if zone.get("name", "").lower() == target:
                return zone
        return None

    def get_zone(self, zone_id: str) -> dict:
        """读取单个 zone 详情。"""
        return self._request("GET", f"/zones/{zone_id}")

    def create_zone(
        self, domain: str, account_id: Optional[str] = None, zone_type: str = "full"
    ) -> dict:
        """在当前账号下添加新域名(zone)。

        优先带上 account id(创建 zone 的推荐写法);拿不到 account id 时保持旧行为。
        """
        payload: dict[str, Any] = {"name": domain, "type": zone_type}
        resolved_account = account_id or self.get_account_id()
        if resolved_account:
            payload["account"] = {"id": resolved_account}
        return self._request("POST", "/zones", json=payload)

    def delete_zone(self, zone_id: str) -> dict:
        """删除整个 zone（域名）。此操作不可逆，请谨慎使用。"""
        return self._request("DELETE", f"/zones/{zone_id}")

    def trigger_activation_check(self, zone_id: str) -> dict:
        """触发一次 zone 激活检查（催激活），仅对 pending/moved zone 有意义。

        对应 `PUT /zones/{zone_id}/activation_check`。成功仅表示已进入 Cloudflare
        的优先重查队列，**不等于立即激活**（通常数分钟到数小时，取决于 NS 是否已生效）。
        """
        return self._request("PUT", f"/zones/{zone_id}/activation_check")

    def wait_zone_active(
        self,
        zone_id: str,
        timeout: float = 300.0,
        interval: float = 5.0,
        on_tick: Optional[Callable[[str, float], None]] = None,
    ) -> tuple[bool, str]:
        """轮询 zone 状态直到 active 或超时。

        Returns:
            (是否已激活, 最后一次观察到的状态)
        """
        deadline = time.monotonic() + max(0.0, timeout)
        last_status = ""
        while True:
            self._check_stop()
            try:
                zone = self.get_zone(zone_id)
                last_status = str((zone.get("result") or {}).get("status") or "")
            except Exception as exc:  # noqa: BLE001 - 轮询期间的临时错误继续重试
                last_status = f"error: {exc}"
            if last_status == "active":
                return True, last_status
            remaining = deadline - time.monotonic()
            if on_tick:
                on_tick(last_status, max(0.0, remaining))
            if remaining <= 0:
                return False, last_status
            interruptible_sleep(min(interval, remaining), self._stop_event)

    def update_zone_setting(self, zone_id: str, setting_id: str, value: Any) -> dict:
        """更新单个 zone 设置(如 ssl、speed_brain、always_use_https)。"""
        return self._request(
            "PATCH", f"/zones/{zone_id}/settings/{setting_id}", json={"value": value}
        )

    def apply_zone_settings(
        self, zone_id: str, settings: Mapping[str, Any]
    ) -> list[tuple[str, str, str]]:
        """批量应用 zone 设置,逐项容错。

        Returns:
            [(setting_id, status, message)];status 为 ok/error。
        """
        results: list[tuple[str, str, str]] = []
        for setting_id, value in settings.items():
            try:
                self.update_zone_setting(zone_id, setting_id, value)
                results.append((setting_id, "ok", ""))
            except Exception as exc:  # noqa: BLE001 - 单项失败不影响其它设置
                results.append((setting_id, "error", str(exc)))
        return results
