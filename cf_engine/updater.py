# -*- coding: utf-8 -*-
"""Cloudflare DNS 操作入口。

`CloudflareDNSUpdater` 汇总传输、zone/记录/邮箱操作与批量执行能力，供 WebUI
适配层与领域网关按账号实例化。线程模型：每个账号一个 updater，单账号内多个
zone 可并发；requests.Session 通过 thread_local 按线程隔离。
"""

from __future__ import annotations

from .batch_add import BatchAddOperations


class CloudflareDNSUpdater(BatchAddOperations):
    """单个 Cloudflare 账号的 API 操作与批量任务执行入口。"""

    pass
