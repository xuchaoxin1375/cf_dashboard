# -*- coding: utf-8 -*-
"""Cloudflare DNS 引擎的公共常量与默认值。"""

from __future__ import annotations

from typing import Any

VERSION = "20260929"


UPDATABLE_RECORD_TYPES = {"A", "AAAA", "CNAME"}


DELETE_RECORD_TYPES = {"A", "AAAA", "CNAME", "ALL"}


CF_GLOBAL_RATE_LIMIT_PER_5_MIN = 1200


CONSERVATIVE_REQUEST_INTERVAL = 0.5


CONSERVATIVE_ACCOUNT_WORKERS = 3


CONSERVATIVE_ZONE_WORKERS = 2


DEFAULT_RATE_LIMIT_SCOPE = "account"


DEFAULT_SPEED = "eco"


SPEED_PRESETS: dict[str, dict[str, float]] = {
    "eco": {
        "account_workers": 3,
        "workers": 2,
        "request_interval": 0.5,
    },
    "balanced": {
        "account_workers": 5,
        "workers": 4,
        "request_interval": 0.2,
    },
    "fast": {
        "account_workers": 8,
        "workers": 6,
        "request_interval": 0.1,
    },
    "turbo": {
        "account_workers": 20,
        "workers": 20,
        "request_interval": 0.0,
    },
}


HARD_MAX_WORKERS = 20


DEFAULT_API_MAX_RETRIES = 5


DEFAULT_API_RETRY_BASE_DELAY = 2.0


DEFAULT_API_RETRY_MAX_SLEEP = 300.0


RETRYABLE_HTTP_STATUS = frozenset(
    {
        408,
        409,
        425,
        429,
        500,
        502,
        503,
        504,
        520,
        521,
        522,
        523,
        524,
        525,
        526,
        527,
        530,
    }
)


ADAPTIVE_MAX_EXTRA_INTERVAL = 5.0


FAILURE_CSV_FIELDNAMES = [
    "account",
    "zone",
    "record_id",
    "name",
    "type",
    "old_content",
    "new_content",
    "action",
    "status",
    "attempts",
    "error",
    "timestamp",
]


FAILURE_STATUSES = frozenset(
    {
        "error",
        "error_delete_old_after_migrate",
        "cancelled",
    }
)


RETRY_CSV_FIELDNAMES = [
    "account",
    "zone",
    "zone_id",
    "method",
    "endpoint",
    "kind",
    "http_status",
    "attempts",
    "resolved",
    "error",
    "timestamp",
]


CF_IDENTICAL_RECORD_ERROR_CODE = 81058


ZONES_CSV_FIELDNAMES = [
    "account",
    "name",
    "status",
    "zone_id",
    "nameservers",
]


PROVISION_BASIC_SECURITY: dict[str, Any] = {
    "always_use_https": "on",
    "browser_check": "on",
    "security_level": "medium",
}


PROVISION_SPEED: dict[str, Any] = {
    "speed_brain": "on",
    "0rtt": "on",
    "early_hints": "on",
}


ZONE_FETCH_MAX_ATTEMPTS = 2


PROXY_DEFAULT_MODE = "round-robin"


PROXY_FAILURE_COOLDOWN = 60.0
