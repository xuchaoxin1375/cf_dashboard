# -*- coding: utf-8 -*-
"""域名、IP 与 DNS 记录类型的规范化与校验。"""

from __future__ import annotations

import ipaddress
import re
from typing import Optional
from urllib.parse import urlparse

from .constants import (
    CF_IDENTICAL_RECORD_ERROR_CODE,
    DELETE_RECORD_TYPES,
    UPDATABLE_RECORD_TYPES,
)


def is_identical_record_error(exc: BaseException | str) -> bool:
    """判断异常是否为 Cloudflare 81058（同名同内容记录已存在）。"""
    text = str(exc)
    if str(CF_IDENTICAL_RECORD_ERROR_CODE) in text:
        return True
    return "identical record" in text.lower()


def get_main_domain_name_from_str(value: str, normalize: bool = True) -> str:
    """
    从一行文本、URL 或 Markdown 链接中尽量提取 hostname/domain。

    注意：
    - 该函数不依赖公共后缀列表，因此不会严格判断“主域/根域”。
    - 用于白名单时，建议白名单里直接写 Cloudflare zone 名，例如 example.com。
    - 若输入为 https://www.example.com/path，会返回 example.com。
    - 若输入为 *.example.com，会返回 example.com，便于和 zone 名匹配。

    Args:
        value: 待解析字符串，可以是域名、URL、Markdown 链接等。
        normalize: 是否小写化并去除首尾空白。

    Returns:
        解析到的域名/hostname；失败返回空字符串。
    """
    if value is None:
        return ""

    text = str(value).strip()
    if not text:
        return ""

    # 兼容 Markdown 链接，例如：[example](https://www.example.com/path)
    md_link = re.search(r"\((https?://[^)]+)\)", text, flags=re.IGNORECASE)
    if md_link:
        text = md_link.group(1)

    # 去掉常见包裹符号，避免 "[example.com]" 这类格式影响解析。
    text = text.strip().strip("[]()<>\"'")

    # urlparse 需要 scheme 才能可靠识别 netloc；没有 scheme 时补 //。
    parse_target = (
        text if re.match(r"^[a-z][a-z0-9+.-]*://", text, re.I) else f"//{text}"
    )
    parsed = urlparse(parse_target)
    host = parsed.hostname or ""

    # 如果 urlparse 没解析出 hostname，再用正则兜底提取域名片段。
    if not host:
        fallback = re.search(
            r"(?:https?://)?(?:www\.)?((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9][a-z0-9-]{0,61})",
            text,
            flags=re.IGNORECASE,
        )
        host = fallback.group(1) if fallback else ""

    host = host.strip().strip(".")
    if normalize:
        host = re.sub(r"\s+", "", host).lower()

    # 白名单匹配 Cloudflare zone 时，www. 和 *. 通常不是 zone 名本身。
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("*."):
        host = host[2:]

    # 简单域名格式校验；不支持下划线，符合 DNS hostname 常见约束。
    if not re.fullmatch(
        r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",
        host,
        flags=re.IGNORECASE,
    ):
        return ""

    return host


def get_ip_version(value: str) -> Optional[int]:
    """返回 IP 版本：IPv4 -> 4，IPv6 -> 6；不是合法 IP 返回 None。"""
    try:
        return ipaddress.ip_address(str(value).strip()).version
    except ValueError:
        return None


def infer_record_type_from_content(content: str) -> str:
    """
    根据新内容自动推断记录类型。

    - IPv4 -> A
    - IPv6 -> AAAA
    - 其他内容无法自动推断，若要更新 CNAME 请显式指定 CNAME 类型。
    """
    version = get_ip_version(content)
    if version == 4:
        return "A"
    if version == 6:
        return "AAAA"
    raise ValueError(
        "record_type=auto 只能根据合法 IPv4/IPv6 自动判断；"
        "如需更新 CNAME，请显式指定 CNAME 类型"
    )


def resolve_update_record_type(
    record_type: str, new_content: str, old_content: Optional[str]
) -> str:
    """
    解析更新模式最终要处理的记录类型，并对 IP 类型做基础校验。

    设计原则：
    - 默认 auto，降低 IPv4/IPv6 使用门槛。
    - A 必须对应 IPv4，AAAA 必须对应 IPv6，避免误把 IPv6 写入 A 记录。
    - CNAME 内容不是 IP，不强制用 ipaddress 校验。
    """
    if not new_content:
        raise ValueError("更新模式必须提供新的内容")

    if record_type == "ALL":
        raise ValueError("更新模式不支持 ALL 类型；请使用 auto/A/AAAA/CNAME")

    final_type = (
        infer_record_type_from_content(new_content)
        if record_type == "auto"
        else record_type
    )
    if final_type not in UPDATABLE_RECORD_TYPES:
        raise ValueError(f"更新模式不支持记录类型: {record_type}")

    new_version = get_ip_version(new_content)
    old_version = get_ip_version(old_content) if old_content else None

    if final_type == "A":
        if new_version != 4:
            raise ValueError("A 记录的新内容必须是合法 IPv4 地址")
        if old_content and old_version not in {4, 6}:
            raise ValueError(
                "A 记录的旧内容必须是合法 IPv4/IPv6 地址；"
                "如需更新 CNAME 请显式指定 CNAME 类型"
            )

    if final_type == "AAAA":
        if new_version != 6:
            raise ValueError("AAAA 记录的新内容必须是合法 IPv6 地址")
        if old_content and old_version not in {4, 6}:
            raise ValueError(
                "AAAA 记录的旧内容必须是合法 IPv4/IPv6 地址；"
                "如需更新 CNAME 请显式指定 CNAME 类型"
            )

    return final_type


def record_type_for_ip_version(ip_version: int) -> str:
    """根据 IP 版本返回对应 DNS 记录类型。"""
    if ip_version == 4:
        return "A"
    if ip_version == 6:
        return "AAAA"
    raise ValueError(f"不支持的 IP 版本: {ip_version}")


def is_ip_family_migration(
    old_content: Optional[str], new_content: Optional[str]
) -> bool:
    """判断是否为 IPv4 <-> IPv6 跨记录类型迁移。"""
    if not old_content or not new_content:
        return False
    old_version = get_ip_version(old_content)
    new_version = get_ip_version(new_content)
    return (
        old_version in {4, 6} and new_version in {4, 6} and old_version != new_version
    )


def resolve_delete_ip_record_type(delete_ip: str, record_type: str) -> str:
    """
    解析“删除指向指定 IP 的记录”最终要读取的记录类型。

    删除 IPv4 时只需要扫描 A 记录；删除 IPv6 时只需要扫描 AAAA 记录。
    如果显式指定了不匹配的记录类型，则提前报错，避免误解。
    """
    ip_version = get_ip_version(delete_ip)
    if ip_version not in {4, 6}:
        raise ValueError("删除目标必须是合法 IPv4 或 IPv6 地址")

    inferred_type = record_type_for_ip_version(ip_version)
    if record_type in {"auto", "ALL", inferred_type}:
        return inferred_type

    raise ValueError(
        f"删除目标 {delete_ip} 对应记录类型为 {inferred_type}，"
        f"但当前记录类型 {record_type} 不匹配"
    )


def resolve_delete_record_type(record_type: str) -> str:
    """
    解析删除通配符模式最终使用的记录类型。

    删除模式没有 new_content，无法按 IP 自动判断，因此：
    - auto -> ALL
    - A/AAAA/CNAME -> 只删除对应类型的通配符记录
    - ALL -> 删除所有类型的通配符记录
    """
    if record_type == "auto":
        return "ALL"
    if record_type not in DELETE_RECORD_TYPES:
        raise ValueError("删除模式仅支持 auto/A/AAAA/CNAME/ALL 类型")
    return record_type


def is_wildcard_record_name(record_name: str) -> bool:
    """判断 Cloudflare 返回的记录名是否以星号开头，例如 *.example.com。"""
    return str(record_name or "").strip().startswith("*")


def normalize_content_for_compare(value: Optional[str]) -> str:
    """归一化 DNS 内容用于相等比对，不改变实际下发的原始值。

    - 去首尾空白；CNAME 忽略大小写与尾点；
    - IP 地址用 ipaddress 压缩表示，避免 IPv6 多种写法被误判为不同。
    """
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    lowered = text.lower().rstrip(".")
    try:
        return ipaddress.ip_address(text).compressed.lower()
    except ValueError:
        return lowered


def contents_equal(first: Optional[str], second: Optional[str]) -> bool:
    """比对两条 DNS 内容是否等价（归一化后）。"""
    return normalize_content_for_compare(first) == normalize_content_for_compare(second)


def is_rate_limit_api_payload(data: object) -> bool:
    """判断 success:false 的响应体是否实质为限流（值得重试）。

    Cloudflare 有时以 HTTP 200 + success:false 返回限流错误，
    此时不能按普通失败直接记账，应走 429 退避重试。
    """
    if not isinstance(data, dict):
        return False
    errors = data.get("errors")
    if not isinstance(errors, list):
        return False
    for item in errors:
        if not isinstance(item, dict):
            continue
        try:
            code = int(item.get("code", 0) or 0)
        except (TypeError, ValueError):
            code = 0
        message = str(item.get("message", "") or "").lower()
        if code in {10000, 8000000, 8000001}:
            return True
        if "rate limit" in message or "too many requests" in message:
            return True
    return False


def parse_add_record_spec(spec: str) -> tuple[str, str, str]:
    """解析 add_records 记录规格，兼容 IPv6 内容中的冒号。

    支持 name:type:content、name-type-content、空格分隔。中间的 type
    通过已知类型 token 定位，避免 IPv6 的冒号破坏切分。名称含连字符时
    优先用冒号分隔，避免把名称片段误判为类型。
    """
    text = (spec or "").strip()
    if not text:
        raise ValueError("记录格式为空")
    # 名称不允许冒号，内容可能含冒号（IPv6）；先按前两个冒号切分。
    if ":" in text:
        name, _, rest = text.partition(":")
        if ":" in rest:
            rtype, _, content = rest.partition(":")
            if (
                name.strip()
                and re.fullmatch(r"[A-Za-z]+", rtype.strip())
                and content.strip()
            ):
                return name.strip(), rtype.strip().upper(), content.strip()
    match = re.match(
        r"^(?P<name>.+?)[\s:\-]+(?P<rtype>[A-Za-z]+)[\s:\-]+(?P<content>.+)$",
        text,
    )
    if not match:
        raise ValueError(
            "格式错误，支持 name:type:content / name-type-content / name type content，"
            f"收到: {spec}"
        )
    name = match.group("name").strip()
    rtype = match.group("rtype").strip().upper()
    content = match.group("content").strip()
    if not name or not rtype or not content:
        raise ValueError(
            "格式错误，支持 name:type:content / name-type-content / name type content，"
            f"收到: {spec}"
        )
    return name, rtype, content
