# -*- coding: utf-8 -*-
"""浏览器验收固定样本数据（不访问真实 Cloudflare 账号）。"""

from __future__ import annotations

import os


DETAIL_CSV_FIELDNAMES = [
    "account",
    "account_email",
    "name",
    "status",
    "zone_id",
    "nameservers",
    "cf_account_id",
    "cf_account_name",
    "plan_name",
    "zone_type",
    "paused",
    "development_mode",
    "created_on",
    "activated_on",
    "modified_on",
    "original_name_servers",
    "email_routing_enabled",
    "catch_all_enabled",
    "catch_all_forward_to",
    "email_routing_error",
    "source",
    "synced_at",
    "exported_at",
    "error",
]
OFFLINE_EMAIL_NOTE = "离线导出不包含邮箱转发信息"
DETAIL_EXPORTED_AT = "2026-11-15T17:00:05.000+00:00"

ACCOUNTS = {
    "items": [
        {
            "name": "t1",
            "auth": "token",
            "email": "不可用",
            "secret": "secr...",
            "has_secret": True,
        }
    ]
}
ZONES = {
    "total": 2,
    "page": 1,
    "per_page": 200,
    "items": [
        {
            "name": "example.com",
            "status": "active",
            "id": "z1",
            "name_servers": ["ns1.example.com", "ns2.example.com"],
        },
        {
            "name": "shop.example.net",
            "status": "active",
            "id": "z2",
            "name_servers": ["ns1.example.net", "ns2.example.net"],
        },
    ],
    "account": "t1",
}
RECORDS = {
    "total": 3,
    "page": 1,
    "per_page": 50,
    "items": [
        {
            "id": "r1",
            "type": "A",
            "name": "example.com",
            "content": "203.0.113.10",
            "ttl": 1,
            "proxied": True,
            "comment": "",
            "priority": None,
        },
        {
            "id": "r2",
            "type": "A",
            "name": "www.example.com",
            "content": "203.0.113.10",
            "ttl": 1,
            "proxied": True,
            "comment": "",
            "priority": None,
        },
        {
            "id": "r3",
            "type": "CNAME",
            "name": "api.example.com",
            "content": "origin.example.net",
            "ttl": 300,
            "proxied": False,
            "comment": "api",
            "priority": None,
        },
    ],
    "account": "t1",
    "zone": "example.com",
}
JOB = {
    "job_id": "job-9001",
    "id": "job-9001",
    "label": "预览 update",
    "kind": "preview",
    "mode": "update",
    "status": "running",
    "accounts_done": 0,
    "accounts_total": 1,
    "current_account": "t1",
    "account_status": {"t1": "running"},
    "zone_summary": {"t1": {"total": 1, "done": 0}},
    "result_count": 0,
    "failure_count": 0,
    "anomaly_count": 0,
    "dry_run": True,
    "scope": {
        "accounts": ["t1"],
        "domains": ["example.com"],
        "whitelist_count": 0,
        "add_domain": None,
        "delete_ip": None,
    },
    "exit_code": None,
    "error": "",
    "created_at": "2026-11-15T17:00:00+08:00",
    "finished_at": "",
    "verdict": [],
}
PREVIEW_JOB = {
    **JOB,
    "job_id": "job-9002",
    "id": "job-9002",
    "status": "done",
    "accounts_done": 1,
    "zone_summary": {"t1": {"total": 1, "done": 1}},
    "failure_count": 0,
    "result_count": 3,
    "finished_at": "2026-11-15T17:00:10+08:00",
    "verdict": ["预览完成：将更新 3 条记录"],
}
PREVIEW_RESULTS = [
    {
        "account": "t1",
        "zone": "example.com",
        "name": "example.com",
        "type": "A",
        "old": "203.0.113.10",
        "new": "198.51.100.77",
        "status": "dry_run_update",
        "message": "预览",
    },
    {
        "account": "t1",
        "zone": "example.com",
        "name": "www.example.com",
        "type": "A",
        "old": "203.0.113.10",
        "new": "198.51.100.77",
        "status": "dry_run_update",
        "message": "预览",
    },
    {
        "account": "t1",
        "zone": "example.com",
        "name": "api.example.com",
        "type": "CNAME",
        "old": "origin.example.net",
        "new": "198.51.100.77",
        "status": "dry_run_update",
        "message": "预览",
    },
]
HISTORY = [
    {
        "id": "job-9002",
        "mode": "update",
        "status": "done",
        "label": "预览 update x1账号",
        "accounts": "t1",
        "exit_code": 0,
        "created_at": "2026-11-15T17:00:00+08:00",
        "finished_at": "2026-11-15T17:00:10+08:00",
    },
    {
        "id": "job-9001",
        "mode": "update",
        "status": "failed",
        "label": "执行 update x1账号",
        "accounts": "t1",
        "exit_code": 1,
        "created_at": "2026-11-15T16:00:00+08:00",
        "finished_at": "2026-11-15T16:01:00+08:00",
    },
]
AUDIT = [
    {
        "id": 1,
        "ts": "2026-11-15T17:00:10+08:00",
        "kind": "bulk_update",
        "account": "t1",
        "detail": "example.com 更新 2 条，失败 0 条",
    }
]
META = {
    "version": "20260929",
    "speed_presets": {
        "eco": {"account_workers": 3, "workers": 2, "request_interval": 0.5}
    },
    "defaults": {},
    "dirs": {"backup_dir": "./cf_backup", "export_dir": "./cf_export"},
    "requires_auth": False,
    "config_path": os.path.join(
        os.path.expanduser("~"), "Desktop", "deploy_configs", "cf_config.csv"
    ).replace("\\", "/"),
    "proxy": {
        "mode": "round-robin",
        "count": 0,
        "total": 0,
        "enabled": False,
        "enabled_count": 0,
    },
}
EMAIL_ADDRESSES = [
    {
        "id": "a1",
        "email": "owner@example.com",
        "verified": True,
        "created": "",
        "modified": "",
    },
    {
        "id": "a2",
        "email": "pending@example.net",
        "verified": False,
        "created": "",
        "modified": "",
    },
]
EMAIL_STATUS = {
    "zone": "example.com",
    "zone_id": "z1",
    "zone_status": "active",
    "routing_enabled": False,
    "settings_status": "ready",
    "support_subaddress": False,
    "settings_error": "",
    "catch_all": {
        "enabled": False,
        "forward_to": [],
        "name": "catch-all",
        "action_type": "",
    },
    "catch_all_error": "",
    "required_records": [
        {
            "type": "MX",
            "name": "example.com",
            "content": "route1.mx.cloudflare.net",
            "priority": 10,
        }
    ],
    "mx_records": [
        {
            "name": "example.com",
            "content": "route1.mx.cloudflare.net",
            "priority": 10,
        }
    ],
    "non_cloudflare_mx": [],
    "records_error": "",
    "rules": [
        {
            "id": "rule-1",
            "name": "forward support@example.com to owner@example.com",
            "enabled": True,
            "matcher_type": "literal",
            "address": "support@example.com",
            "action_type": "forward",
            "forward_to": ["owner@example.com"],
            "source": "api",
            "priority": 1,
            "editable": True,
            "read_only_reason": "",
        },
        {
            "id": "rule-wrangler",
            "name": "wrangler managed",
            "enabled": True,
            "matcher_type": "literal",
            "address": "w@example.com",
            "action_type": "forward",
            "forward_to": ["owner@example.com"],
            "source": "wrangler",
            "priority": 2,
            "editable": False,
            "read_only_reason": "由 Wrangler 管理的规则只读；请在 Wrangler 或 Cloudflare 控制台维护",
        },
        {
            "id": "rule-drop",
            "name": "drop spam",
            "enabled": True,
            "matcher_type": "literal",
            "address": "spam@example.com",
            "action_type": "drop",
            "forward_to": [],
            "source": "api",
            "priority": 3,
            "editable": False,
            "read_only_reason": "仅支持管理转发（forward）规则；Drop、Worker 等动作只读，请在 Cloudflare 控制台维护",
        },
    ],
    "rules_error": "",
}
