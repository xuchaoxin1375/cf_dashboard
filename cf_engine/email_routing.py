# -*- coding: utf-8 -*-
"""Cloudflare Email Routing 目标地址、启用与 catch-all 配置。"""

from __future__ import annotations

from typing import Optional

from .dns import DnsOperations


class EmailRoutingOperations(DnsOperations):
    """账号级邮箱目标与 zone 级邮箱路由配置。"""

    def list_email_routing_addresses(
        self, account_id: Optional[str] = None
    ) -> list[dict]:
        """列出账号下已配置的邮箱转发目标地址。"""
        aid = account_id or self.get_account_id()
        if not aid:
            raise Exception("无法获取账号 ID,不能管理邮箱转发地址")
        data = self._request(
            "GET",
            f"/accounts/{aid}/email/routing/addresses",
            params={"page": 1, "per_page": 50},
        )
        return data.get("result", [])

    def create_email_routing_address(
        self, email: str, account_id: Optional[str] = None
    ) -> dict:
        """创建邮箱转发目标地址(需要收件人点击验证邮件后才会 verified)。"""
        aid = account_id or self.get_account_id()
        if not aid:
            raise Exception("无法获取账号 ID,不能创建邮箱转发地址")
        return self._request(
            "POST",
            f"/accounts/{aid}/email/routing/addresses",
            json={"email": email},
        )

    def ensure_email_routing_address(
        self, email: str, account_id: Optional[str] = None
    ) -> tuple[bool, str]:
        """确保目标邮箱存在,返回 (是否已验证, 状态)。

        状态: verified / unverified / created_pending_verification。
        """
        target = (email or "").strip().lower()
        if not target:
            return False, "empty"
        for address in self.list_email_routing_addresses(account_id):
            # API 在不同账号/版本下可能返回字符串列表或对象列表，二者均兼容；
            # 字符串元素无法确认验证状态，一律按未验证处理，不启用路由。
            if isinstance(address, str):
                addr_email, addr_verified = address, False
            elif isinstance(address, dict):
                addr_email = str(address.get("email", ""))
                addr_verified = bool(address.get("verified"))
            else:
                continue
            if addr_email.strip().lower() == target:
                return addr_verified, "verified" if addr_verified else "unverified"
        self.create_email_routing_address(target, account_id)
        return False, "created_pending_verification"

    def get_email_routing_settings(self, zone_id: str) -> dict:
        """读取 zone 的邮箱路由设置（是否已启用等）。

        对应 `GET /zones/{zone_id}/email/routing`，返回 settings 对象；
        形状异常时返回空 dict（调用方按“未启用”继续走启用流程）。
        """
        try:
            data = self._request("GET", f"/zones/{zone_id}/email/routing")
        except Exception:
            return {}
        result = (data or {}).get("result", {})
        return result if isinstance(result, dict) else {}

    def get_email_routing_required_records(self, zone_id: str) -> list[dict]:
        """获取启用邮箱路由所需的 DNS 记录(MX/SPF/DKIM)。

        对应 `GET /zones/{zone_id}/email/routing/dns`，返回 DNSRecord 数组
        （`{type, name, content, priority, ttl}`）。注意：`POST` 同路径是
        “启用路由”端点（返回 settings 对象），不可用于取记录。
        """
        data = self._request("GET", f"/zones/{zone_id}/email/routing/dns")
        return data.get("result", [])

    def enable_email_routing(self, zone_id: str) -> dict:
        """启用 zone 的邮箱路由（新版规范端点；旧 `POST .../enable` 已废弃）。

        对应 `POST /zones/{zone_id}/email/routing/dns`，返回 settings 对象。
        同 pending zone 会 403（Active zone required），调用前须确认已激活。
        """
        return self._request("POST", f"/zones/{zone_id}/email/routing/dns")

    def update_email_routing_catch_all(self, zone_id: str, forward_email: str) -> dict:
        """设置 catch-all 规则,把所有收件转发到指定邮箱。"""
        payload = {
            "name": f"catch-all-{zone_id}",
            "enabled": True,
            "matchers": [{"type": "all"}],
            "actions": [{"type": "forward", "value": [forward_email]}],
        }
        return self._request(
            "PUT", f"/zones/{zone_id}/email/routing/rules/catch_all", json=payload
        )

    def configure_email_routing(
        self,
        zone_id: str,
        zone_name: str,
        forward_email: str,
        catch_all: bool = True,
    ) -> tuple[str, str, list[str]]:
        """完整配置邮箱路由:补齐所需 DNS、启用路由、设置 catch-all。

        未验证的目标地址只确保存在并返回 pending_verification；在目标邮箱
        验证完成前不修改 DNS、MX 或路由，避免 catch-all 未生效就切换收信。

        Returns:
            (status, message, records_status)
            status: ok / pending_verification / error
        """
        if not (forward_email or "").strip():
            return "error", "邮箱转发目标为空", []
        verified, addr_status = self.ensure_email_routing_address(forward_email)
        records_status: list[str] = []
        if not verified:
            return (
                "pending_verification",
                f"目标邮箱 {forward_email} 未验证({addr_status});"
                "未修改 DNS、MX 或路由；请先完成邮箱验证后重跑",
                records_status,
            )
        try:
            required = self.get_email_routing_required_records(zone_id)
        except Exception as exc:  # noqa: BLE001
            return "error", f"获取邮箱路由所需记录失败: {exc}", records_status

        # 不同账号/版本下 result 可能是对象数组，也可能包一层 dict；
        # 先归一化，归一化失败则报明错（带实际形状），不再以 AttributeError 裸崩。
        normalized: Optional[list] = None
        if isinstance(required, list):
            normalized = required
        elif isinstance(required, dict):
            for key in ("records", "result", "items", "data"):
                if isinstance(required.get(key), list):
                    normalized = required[key]
                    break
        if normalized is None or any(
            not isinstance(record, dict) for record in normalized
        ):
            preview = str(required)[:200]
            return (
                "error",
                f"邮箱路由所需记录格式异常: {type(required).__name__}:{preview}",
                records_status,
            )
        required = normalized

        for record in required:
            name = str(record.get("name", ""))
            record_type = str(record.get("type", ""))
            content = str(record.get("content", ""))
            priority = record.get("priority")
            status, msg = self.ensure_dns_record(
                zone_id,
                zone_name,
                name,
                record_type,
                content,
                proxied=bool(record.get("proxied", False)),
                ttl=int(record.get("ttl", 1) or 1),
                priority=int(priority) if priority is not None else None,
            )
            detail = f"（{msg}）" if msg else ""
            records_status.append(f"{record_type} {name}: {status}{detail}")

        # 已启用则跳过启用调用（幂等）；settings 查不到时按未启用继续走启用流程。
        if not self.get_email_routing_settings(zone_id).get("enabled"):
            try:
                self.enable_email_routing(zone_id)
            except Exception as exc:  # noqa: BLE001
                return "error", f"启用邮箱路由失败: {exc}", records_status

        if not catch_all:
            return "ok", "邮箱路由已启用(未设置 catch-all)", records_status
        try:
            self.update_email_routing_catch_all(zone_id, forward_email)
        except Exception as exc:  # noqa: BLE001
            return "error", f"设置 catch-all 失败: {exc}", records_status
        return "ok", f"邮箱转发已配置到 {forward_email}", records_status
