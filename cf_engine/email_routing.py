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

    def get_email_routing_settings(
        self, zone_id: str, *, raise_errors: bool = False
    ) -> dict:
        """读取 zone 的邮箱路由设置（是否已启用等）。

        对应 `GET /zones/{zone_id}/email/routing`，返回 settings 对象；
        默认形状异常或接口失败时返回空 dict（调用方按“未启用”继续走启用流程）；
        只读状态检查等需要区分“未启用”和“读取失败”的场景可传 ``raise_errors=True``。
        """
        try:
            data = self._request("GET", f"/zones/{zone_id}/email/routing")
        except Exception:
            if raise_errors:
                raise
            return {}
        result = (data or {}).get("result", {})
        return result if isinstance(result, dict) else {}

    def get_email_routing_catch_all(self, zone_id: str) -> dict:
        """读取 zone 的 catch-all 邮箱路由规则（只读）。

        对应 `GET /zones/{zone_id}/email/routing/rules/catch_all`，返回规则对象；
        接口失败或形状异常时抛出异常，由调用方决定是否容错。
        """
        data = self._request(
            "GET", f"/zones/{zone_id}/email/routing/rules/catch_all"
        )
        result = (data or {}).get("result", {})
        if not isinstance(result, dict):
            raise Exception("catch-all 规则响应格式异常")
        return result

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
        return self.set_email_routing_catch_all(
            zone_id, enabled=True, forward_email=forward_email
        )

    def set_email_routing_catch_all(
        self,
        zone_id: str,
        *,
        enabled: bool = True,
        forward_email: Optional[str] = None,
        name: str = "",
    ) -> dict:
        """设置 catch-all 的启停与 forward 目标。

        启用时必须明确指定 ``forward_email``；禁用且未指定目标时保留云端
        当前动作，避免丢失原配置（无现有动作时回落 drop）。
        """
        target = (forward_email or "").strip()
        if enabled and not target:
            raise ValueError("启用 catch-all 时必须指定转发目标邮箱")
        existing: dict = {}
        if not target:
            existing = self.get_email_routing_catch_all(zone_id)
        if target:
            actions: list[dict] = [{"type": "forward", "value": [target]}]
        else:
            existing_actions = existing.get("actions")
            if isinstance(existing_actions, list) and existing_actions:
                actions = [dict(item) for item in existing_actions if isinstance(item, dict)]
                if not actions:
                    actions = [{"type": "drop"}]
            else:
                actions = [{"type": "drop"}]
        payload = {
            "name": name.strip()
            or str(existing.get("name") or f"catch-all-{zone_id}"),
            "enabled": bool(enabled),
            "matchers": [{"type": "all"}],
            "actions": actions,
        }
        return self._request(
            "PUT",
            f"/zones/{zone_id}/email/routing/rules/catch_all",
            json=payload,
        )

    def update_email_routing_settings(
        self, zone_id: str, *, support_subaddress: Optional[bool] = None
    ) -> dict:
        """更新 zone 级 Email Routing 设置（PATCH /zones/{zone_id}/email/routing）。

        文档说明 ``enabled`` 在该接口上是 no-op；启用/停用必须使用
        ``POST/DELETE /zones/{zone_id}/email/routing/dns``，因此这里只开放
        子地址设置，避免调用方误以为可以停用路由。
        """
        if support_subaddress is None:
            raise ValueError("至少需要指定一个要更新的设置项")
        return self._request(
            "PATCH",
            f"/zones/{zone_id}/email/routing",
            json={"support_subaddress": bool(support_subaddress)},
        )

    def disable_email_routing(self, zone_id: str) -> dict:
        """停用 zone 的邮箱路由并移除 Cloudflare 管理的路由 DNS 记录。

        对应 `DELETE /zones/{zone_id}/email/routing/dns`。
        """
        return self._request("DELETE", f"/zones/{zone_id}/email/routing/dns")

    def list_email_routing_rules(
        self, zone_id: str, enabled: Optional[bool] = None
    ) -> list[dict]:
        """分页列出 zone 的命名路由规则（不含 catch-all 规则）。"""
        rules: list[dict] = []
        page = 1
        max_pages = 100
        while page <= max_pages:
            self._check_stop()
            params: dict[str, object] = {"page": page, "per_page": 50}
            if enabled is not None:
                params["enabled"] = "true" if enabled else "false"
            data = self._request(
                "GET",
                f"/zones/{zone_id}/email/routing/rules",
                params=params,
            )
            result = data.get("result", []) if isinstance(data, dict) else []
            batch = (
                [rule for rule in result if isinstance(rule, dict)]
                if isinstance(result, list)
                else []
            )
            rules.extend(batch)
            info = data.get("result_info", {}) if isinstance(data, dict) else {}
            total_pages = 1
            if isinstance(info, dict):
                try:
                    total_pages = int(info.get("total_pages", 1) or 1)
                except (TypeError, ValueError):
                    total_pages = 1
            if page >= total_pages or not batch:
                break
            page += 1
        return rules

    def get_email_routing_rule(self, zone_id: str, rule_id: str) -> dict:
        """读取单条命名路由规则；rule_id 为空时拒绝请求。"""
        identifier = (rule_id or "").strip()
        if not identifier:
            raise ValueError("路由规则 ID 不能为空")
        data = self._request(
            "GET", f"/zones/{zone_id}/email/routing/rules/{identifier}"
        )
        result = data.get("result", {}) if isinstance(data, dict) else {}
        if not isinstance(result, dict):
            raise Exception("路由规则响应格式异常")
        return result

    def create_email_routing_rule(
        self,
        zone_id: str,
        address: str,
        *,
        forward_email: str,
        name: str = "",
        enabled: bool = True,
        priority: Optional[int] = None,
    ) -> dict:
        """创建命名路由规则（literal to 匹配完整收件地址，forward 动作）。"""
        target_address = (address or "").strip()
        if not target_address or "@" not in target_address:
            raise ValueError("路由规则地址必须是完整邮箱地址")
        target_email = (forward_email or "").strip()
        if not target_email:
            raise ValueError("转发目标邮箱不能为空")
        payload: dict[str, object] = {
            "name": name.strip()
            or f"forward {target_address} to {target_email}",
            "enabled": bool(enabled),
            "matchers": [
                {"type": "literal", "field": "to", "value": target_address}
            ],
            "actions": [{"type": "forward", "value": [target_email]}],
        }
        if priority is not None:
            payload["priority"] = int(priority)
        return self._request(
            "POST", f"/zones/{zone_id}/email/routing/rules", json=payload
        )

    def update_email_routing_rule(
        self,
        zone_id: str,
        rule_id: str,
        *,
        enabled: Optional[bool] = None,
        address: Optional[str] = None,
        forward_email: Optional[str] = None,
    ) -> dict:
        """更新命名规则的启停状态、literal to 收件地址或 forward 目标。

        API 要求 PUT 提交完整 actions/matchers，因此先读取当前规则再合并；
        保留当前 name 与 priority，不改变非目标字段。
        """
        identifier = (rule_id or "").strip()
        if not identifier:
            raise ValueError("路由规则 ID 不能为空")
        if enabled is None and address is None and forward_email is None:
            raise ValueError("至少需要指定 enabled、address 或 forward_email 中的一项变更")
        current = self.get_email_routing_rule(zone_id, identifier)
        actions: list[dict] = []
        for action in current.get("actions") or []:
            if not isinstance(action, dict):
                continue
            item: dict = {"type": action.get("type", "")}
            if "value" in action:
                raw_value = action.get("value")
                if isinstance(raw_value, list):
                    item["value"] = list(raw_value)
                elif raw_value is not None:
                    item["value"] = [raw_value]
            actions.append(item)
        matchers: list[dict] = []
        for matcher in current.get("matchers") or []:
            if isinstance(matcher, dict):
                matchers.append(dict(matcher))
        if not matchers:
            raise Exception("路由规则缺少匹配条件，无法更新")
        if forward_email is not None:
            target = forward_email.strip()
            if not target:
                raise ValueError("转发目标不能为空")
            forward_index = next(
                (
                    index
                    for index, action in enumerate(actions)
                    if action.get("type") == "forward"
                ),
                -1,
            )
            if forward_index < 0:
                raise ValueError("当前规则不是 forward 动作，无法修改转发目标")
            actions[forward_index] = {"type": "forward", "value": [target]}
        if address is not None:
            target_address = address.strip()
            if not target_address:
                raise ValueError("收件地址不能为空")
            matcher_index = next(
                (
                    index
                    for index, matcher in enumerate(matchers)
                    if matcher.get("type") == "literal"
                    and str(matcher.get("field") or "to") == "to"
                ),
                -1,
            )
            if matcher_index < 0:
                raise ValueError("当前规则不是 literal to 匹配，无法修改收件地址")
            matchers[matcher_index] = {
                **matchers[matcher_index],
                "value": target_address,
            }
        payload: dict[str, object] = {
            "matchers": matchers,
            "actions": actions,
            "enabled": bool(current.get("enabled", True))
            if enabled is None
            else bool(enabled),
        }
        name = str(current.get("name") or "").strip()
        if name:
            payload["name"] = name
        if current.get("priority") is not None:
            payload["priority"] = current.get("priority")
        return self._request(
            "PUT",
            f"/zones/{zone_id}/email/routing/rules/{identifier}",
            json=payload,
        )

    def delete_email_routing_rule(self, zone_id: str, rule_id: str) -> dict:
        """删除单条命名路由规则。"""
        identifier = (rule_id or "").strip()
        if not identifier:
            raise ValueError("路由规则 ID 不能为空")
        return self._request(
            "DELETE", f"/zones/{zone_id}/email/routing/rules/{identifier}"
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
