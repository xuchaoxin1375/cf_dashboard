# -*- coding: utf-8 -*-
"""账号配置、白名单与重跑清单读取。"""

from __future__ import annotations

import csv
import json
import os
import re
from typing import Any, Optional

from .domain import get_main_domain_name_from_str
from .log_bus import log_print


# 默认配置文件路径，可通过环境变量 CF_CONFIG_PATH 或启动参数覆盖。
CF_CONFIG_PATH = os.getenv(
    "CF_CONFIG_PATH",
    os.path.join(os.path.expanduser("~"), "Desktop", "deploy_configs", "cf_config.csv"),
)


def normalize_config_text(value: Any) -> str:
    """将配置值规范化为文本，并把常见表格空值统一转换为空字符串。"""
    if value is None:
        return ""

    text = str(value).strip()
    if text.lower() in {"", "nan", "none", "null", "<na>"}:
        return ""
    return text


_ACCOUNT_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_account_email(value: Any) -> str:
    """规范化账号注册邮箱；无效或空值返回空字符串，不做猜测。"""
    text = normalize_config_text(value)
    if not text or len(text) > 254 or ".." in text:
        return ""
    if not _ACCOUNT_EMAIL_RE.match(text):
        return ""
    return text.lower()


def mask_secret(value: Optional[str], show: bool = False) -> str:
    """列表展示账号时默认隐藏 token/key，避免误泄露。"""
    if not value:
        return ""
    if show:
        return value
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}...{value[-4:]}"


def load_resume_entries(path: str) -> list[tuple[str, str]]:
    """读取重跑清单 CSV，返回 (account, zone) 小写元组列表。

    account 为空表示适用于所有账号；zone 为空表示整个账号（账号级失败哨兵行），
    重跑时该账号不过滤、全量执行。
    """
    entries: list[tuple[str, str]] = []
    with open(path, "r", newline="", encoding="utf-8-sig") as file_obj:
        reader = csv.DictReader(file_obj)
        if reader.fieldnames is None:
            return entries
        lowered = {str(name or "").strip().lower() for name in reader.fieldnames}
        if "zone" not in lowered:
            raise ValueError(f"重跑文件缺少 zone 列: {path}")
        for row in reader:
            account = (
                str(row.get("account") or row.get("Account") or "").strip().lower()
            )
            zone = str(row.get("zone") or row.get("Zone") or "").strip().lower()
            entries.append((account, zone))
    return entries


def resume_filter_for_account(
    entries: Optional[list[tuple[str, str]]], account_name: str
) -> Optional[set[str]]:
    """计算当前账号的重跑过滤集合。

    返回 None 表示不过滤（无重跑文件，或清单含本账号整账号哨兵行）；
    返回集合（含空集合）表示仅处理其中 zone，空集合即本账号无待重跑域名。
    """
    if entries is None:
        return None
    current = (account_name or "").strip().lower()
    for account, zone in entries:
        if not zone and account in {"", current}:
            return None
    return {zone for account, zone in entries if zone and account in {"", current}}


def load_whitelist(filepath: str) -> list[str]:
    """
    加载白名单文件中的域名。

    文件规则：
    - 每行一个域名或 URL。
    - 空行忽略。
    - 以 # 开头的行视为注释。
    - URL 会尽量提取 hostname；www. 和 *. 会被去掉。
    """
    domains: list[str] = []
    seen: set[str] = set()

    try:
        with open(filepath, "r", encoding="utf-8") as file_obj:
            for line_no, raw_line in enumerate(file_obj, start=1):
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue

                domain = get_main_domain_name_from_str(line)
                if not domain:
                    log_print(f"[WARN] 白名单第 {line_no} 行未解析到有效域名: {line}")
                    continue

                if domain not in seen:
                    seen.add(domain)
                    domains.append(domain)
                    log_print(f"解析到白名单域名: {domain}")
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"白名单文件不存在: {filepath}") from exc

    return domains


def load_config(config_path: str) -> dict:
    """读取配置文件，支持 JSON、CSV、Excel（.xlsx/.xls）格式。

    表格格式要求（表头）：
        account, cf_api_email, password, cf_api_key, email_routing_verified,
        cf_account_email（可选）

    返回统一结构：
        {
          "accounts": {
            "account-name": {
              "cf_api_email": "...",
              "cf_api_key": "...",
              ...
            }
          }
        }
    """
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    ext = os.path.splitext(config_path)[1].lower()

    # JSON 格式
    if ext == ".json":
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f) or {}
            # 已包含 accounts 包装层时直接返回
            if isinstance(data, dict) and "accounts" in data:
                return data
            # 否则假定它是 accounts 列表/字典
            return {"accounts": data}

    # 表格格式（CSV / Excel）
    elif ext in {".csv", ".xlsx", ".xls"}:
        try:
            import pandas as pd
        except ImportError as exc:
            raise ValueError("读取表格格式需要 pandas 与 openpyxl，请执行 uv sync 同步依赖") from exc

        if ext == ".csv":
            df = pd.read_csv(config_path)
        else:
            df = pd.read_excel(config_path)

        # 标准化列名（去除空格、大小写）
        df.columns = [str(c).strip().lower() for c in df.columns]

        required = {"cf_api_email", "cf_api_key"}
        if not required.issubset(set(df.columns)):
            raise ValueError(
                f"表格缺少必要列 {required}，当前列: {list(df.columns)}"
            )

        accounts_dict: dict[str, dict[str, Any]] = {}
        for row_number, (_, row) in enumerate(df.iterrows(), start=2):
            email = normalize_config_text(row.get("cf_api_email"))
            key = normalize_config_text(row.get("cf_api_key"))
            if not email or not key:
                account_name = normalize_config_text(row.get("account")) or "未命名账号"
                log_print(
                    f"[WARN] 配置文件第 {row_number} 行 {account_name} "
                    f"缺少有效的 cf_api_email 或 cf_api_key，已跳过"
                )
                continue

            name = normalize_config_text(row.get("account")) or email.split("@")[0]
            acc: dict[str, Any] = {
                "cf_api_email": email,
                "cf_api_key": key,
            }
            if "password" in df.columns:
                pwd = row.get("password")
                if bool(pd.notna(pwd)):
                    pwd_str = normalize_config_text(pwd)
                    if pwd_str:
                        acc["password"] = pwd_str
            if "email_routing_verified" in df.columns:
                val = row.get("email_routing_verified")
                if bool(pd.notna(val)):
                    acc["email_routing_verified"] = bool(val)
            if "cf_account_email" in df.columns:
                account_email = normalize_config_text(row.get("cf_account_email"))
                if account_email:
                    acc["cf_account_email"] = account_email

            accounts_dict[name] = acc

        return {"accounts": accounts_dict}

    else:
        raise ValueError(f"不支持的配置文件格式: {ext}")


def get_cf_accounts(config_path: str) -> list[dict]:
    """
    从配置文件读取 Cloudflare 账号。

    支持格式：
      - JSON
      - CSV / Excel 表格

    表格表头（必需）：
        cf_api_email, cf_api_key
    可选列：
        account, password, email_routing_verified, cf_account_email

    返回的账号对象统一为：
      {
        "name": "account-name",
        "auth_method": "token" 或 "key",
        "token": "..." 或 None,
        "email": "..." 或 None,
        "key": "..." 或 None,
        "account_email": "..." 或 ""
      }
    Token 账号的 account_email 仅取有效 cf_account_email；Key 账号缺省回退
    有效的 cf_api_email。email 字段仍只表示 Key 认证邮箱，不混用。
    """
    cf_config = load_config(config_path)
    raw_accounts = cf_config.get("accounts", {})

    # accounts 支持 dict 与 list 两种结构。
    if isinstance(raw_accounts, list):
        iterable_accounts = [
            (acc.get("name") or acc.get("cf_api_email") or f"account-{idx}", acc)
            for idx, acc in enumerate(raw_accounts, start=1)
            if isinstance(acc, dict)
        ]
    elif isinstance(raw_accounts, dict):
        iterable_accounts = list(raw_accounts.items())
    else:
        iterable_accounts = []

    accounts: list[dict] = []
    for name, acc_obj in iterable_accounts:
        token = normalize_config_text(acc_obj.get("cf_api_token"))
        email = normalize_config_text(acc_obj.get("cf_api_email"))
        key = normalize_config_text(acc_obj.get("cf_api_key"))
        account_name = normalize_config_text(name) or email or "unknown"
        account_email = normalize_account_email(acc_obj.get("cf_account_email"))
        # 透传可选字段（默认服务器 IP、邮箱路由验证状态），供上层编排使用。
        extras: dict = {}
        server_ip = normalize_config_text(acc_obj.get("default_server_ip"))
        if server_ip:
            extras["default_server_ip"] = server_ip
        if "email_routing_verified" in acc_obj:
            extras["email_routing_verified"] = bool(
                acc_obj.get("email_routing_verified")
            )

        if token:
            accounts.append(
                {
                    "name": account_name,
                    "auth_method": "token",
                    "token": token,
                    "email": None,
                    "key": None,
                    "account_email": account_email,
                    **extras,
                }
            )
        elif email and key:
            accounts.append(
                {
                    "name": account_name,
                    "auth_method": "key",
                    "token": None,
                    "email": email,
                    "key": key,
                    "account_email": account_email or normalize_account_email(email),
                    **extras,
                }
            )
        else:
            log_print(
                f"[WARN] 账号 {account_name}"
                + (f" <{email}>" if email else "")
                + " 缺少有效认证字段，已跳过"
            )

    return accounts
