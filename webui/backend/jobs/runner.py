# -*- coding: utf-8 -*-
"""批量任务执行器：按账号构造 updater、分发操作模式并汇总结论。"""

from __future__ import annotations

from typing import Any

from .. import db, engine_adapter
from .models import MAX_RESULTS, Job


def _bind_progress(updater: Any, job: Job, account_name: str) -> None:
    def _cb(zone_name: str, state: str) -> None:
        job.record_zone(account_name, zone_name, state)

    updater.progress_cb = _cb


def _zone_targets_by_account(
    zone_targets: list[Any],
) -> dict[str, list[str]]:
    """把跨域名目标按账号分组；空 zone 作为账号级标记保留。"""
    grouped: dict[str, list[str]] = {}
    for item in zone_targets:
        if isinstance(item, dict):
            account_raw = item.get("account")
            zone_raw = item.get("zone", "")
        else:
            account_raw = getattr(item, "account", "")
            zone_raw = getattr(item, "zone", "")
        account = account_raw.strip() if isinstance(account_raw, str) else ""
        zone = zone_raw.strip().lower() if isinstance(zone_raw, str) else ""
        if not account:
            continue
        grouped.setdefault(account, []).append(zone)
    return grouped


def _collect_anomalies(job: Job, updater: Any) -> None:
    """把一个账号的请求异常并入任务；单条异常读取失败不影响任务。"""
    if updater is None:
        return
    try:
        rows = updater.request_anomalies()
    except Exception:
        return
    if not rows:
        return
    with job._lock:
        if len(job.anomalies) < MAX_RESULTS:
            job.anomalies.extend(rows[: MAX_RESULTS - len(job.anomalies)])


def run_operation_job(
    job: Job,
    accounts: list[dict],
    params: dict[str, Any],
    speed: dict[str, Any],
    proxy_pool: Any = None,
    dry_run: bool = True,
) -> None:
    """在工作线程中执行批量操作（供 JobManager.submit 回调）。"""
    mode = str(params.get("mode", "update"))
    workers = int(speed.get("workers", 2))
    interval = float(speed.get("interval", 0.5))
    max_retries = int(speed.get("max_retries", 5))
    retry_base = speed.get("retry_base")
    retry_max = speed.get("retry_max")
    by_name = {(a.get("name") or a.get("email") or "unknown"): a for a in accounts}

    resume_entries = params.get("resume_entries")
    domains = list(params.get("domains") or [])
    whitelist = list(params.get("whitelist") or [])
    zone_targets = list(params.get("zone_targets") or [])
    zone_targets_by_account = _zone_targets_by_account(zone_targets)
    if zone_targets:
        missing_target_accounts = [
            str(a.get("name") or a.get("email") or "unknown")
            for a in accounts
            if str(a.get("name") or a.get("email") or "unknown")
            not in zone_targets_by_account
        ]
        if missing_target_accounts:
            raise RuntimeError(
                "zone_targets 缺少账号目标: " + ", ".join(missing_target_accounts)
            )

    success = 0
    failed = 0
    cancelled_accounts = 0
    all_failures: list[dict[str, Any]] = []

    for account in accounts:
        if job.stop_event.is_set():
            name = account.get("name") or "unknown"
            job.set_account_status(name, "interrupted")
            cancelled_accounts += 1
            continue
        name = account.get("name") or account.get("email") or "unknown"
        job.current_account = name
        job.set_account_status(name, "running")
        updater: Any = None
        try:
            if zone_targets:
                account_targets = zone_targets_by_account[name]
                account_domains = (
                    []
                    if any(zone == "" for zone in account_targets)
                    else list(account_targets)
                )
            else:
                account_domains = list(domains)
            updater = engine_adapter.build_updater(
                account,
                workers=workers,
                interval=interval,
                max_retries=max_retries,
                proxy_pool=proxy_pool,
                stop_event=job.stop_event,
                retry_base_delay=float(retry_base)
                if retry_base is not None
                else engine_adapter.default_api_retry_base_delay(),
                retry_max_sleep=float(retry_max)
                if retry_max is not None
                else engine_adapter.default_api_retry_max_sleep(),
                explicit_domains=account_domains or None,
            )
            _bind_progress(updater, job, name)
            batch = _run_single_account(
                updater,
                mode,
                params,
                whitelist,
                account_domains,
                resume_entries,
                dry_run,
                name,
            )
            for item in batch.results:
                if len(job.results) < MAX_RESULTS:
                    job.results.append(
                        {
                            "account": item.account or name,
                            "zone": item.zone,
                            "name": item.name,
                            "type": item.record_type,
                            "old": item.old_content,
                            "new": item.new_content,
                            "status": item.status,
                            "message": item.message,
                        }
                    )
                if mode == "provision" and item.zone:
                    job.record_zone(
                        name,
                        item.zone,
                        "error" if item.status in {"error", "cancelled"} else "done",
                    )
            rows = engine_adapter.failure_rows_for_results(name, batch.results)
            all_failures.extend(rows)
            _collect_anomalies(job, updater)
            pending = batch.stats.errors + batch.stats.cancelled
            if job.stop_event.is_set():
                job.set_account_status(name, "interrupted")
                cancelled_accounts += 1
            elif pending > 0:
                job.set_account_status(name, "failed")
                failed += 1
            else:
                job.set_account_status(name, "done")
                success += 1
        except Exception as exc:  # noqa: BLE001 - 单账号失败不影响其它账号
            _collect_anomalies(job, updater)
            job.set_account_status(name, "failed")
            job.append_log(f"[ACCOUNT-ERR] {name}: {exc}")
            failed += 1
            all_failures.append(
                {
                    "account": name,
                    "zone": "",
                    "record_id": "",
                    "name": "",
                    "type": "ZONE",
                    "old_content": "",
                    "new_content": "",
                    "action": "fetch_zones",
                    "status": "error",
                    "attempts": 1,
                    "error": f"账号级失败: {exc}",
                    "timestamp": engine_adapter.utc_now_iso(),
                }
            )
        finally:
            job.accounts_done += 1
            _ = by_name  # 保持账号映射可审计

    with job._lock:
        job.failure_rows = all_failures[:MAX_RESULTS]
    interrupted = bool(job.stop_event.is_set())
    code, lines = engine_adapter.build_final_verdict(
        success, failed, cancelled_accounts, all_failures, interrupted
    )
    with job._lock:
        job.verdict_lines = list(lines)
        job.exit_code = code
    if interrupted:
        job.status = "cancelled"
    elif failed > 0 or cancelled_accounts > 0 or all_failures:
        job.status = "failed" if failed > 0 else "done"
    else:
        job.status = "done"
    try:
        db.audit(
            "execute",
            account=",".join(job.account_names),
            detail=f"{mode} dry={dry_run} code={code}",
        )
    except Exception:
        pass


def _run_single_account(
    updater: Any,
    mode: str,
    params: dict[str, Any],
    whitelist: list[str],
    domains: list[str],
    resume_entries: Any,
    dry_run: bool,
    account_name: str,
) -> Any:
    """按模式分发到引擎 batch_*；重跑过滤按账号计算。"""
    resume_zones = engine_adapter.resume_filter_for_account(
        resume_entries, account_name
    )
    include_sub = bool(params.get("include_subdomains", True))
    record_type = str(params.get("record_type", "auto"))
    old_content = params.get("old_content")
    new_content = params.get("new_content")
    backup_dir = params.get("backup_dir")
    raw_record_ids = params.get("record_ids") or []
    record_ids = (
        {str(item) for item in raw_record_ids if str(item).strip()}
        if raw_record_ids
        else None
    )

    mutating = mode in {
        "update",
        "delete_wildcard",
        "delete_ip",
        "delete_zone",
        "add",
        "set_attrs",
    }
    if backup_dir and mutating and not dry_run:
        ok, msg = updater.batch_backup(
            backup_dir,
            whitelist=whitelist or None,
            explicit_domains=domains or None,
            resume_zones=resume_zones,
        )
        if not ok:
            raise RuntimeError(msg)

    if mode == "update":
        return updater.batch_update(
            new_content=new_content,
            old_content=old_content,
            whitelist=whitelist or None,
            record_type=record_type,
            dry_run=dry_run,
            include_subdomains=include_sub,
            explicit_domains=domains or None,
            resume_zones=resume_zones,
            record_ids=record_ids,
        )
    if mode == "delete_wildcard":
        return updater.batch_delete_wildcard(
            whitelist=whitelist or None,
            record_type=record_type,
            old_content=old_content,
            dry_run=dry_run,
            explicit_domains=domains or None,
            resume_zones=resume_zones,
            record_ids=record_ids,
        )
    if mode == "delete_ip":
        return updater.batch_delete_ip(
            delete_ip=params.get("delete_ip"),
            whitelist=whitelist or None,
            record_type=record_type,
            dry_run=dry_run,
            include_subdomains=include_sub,
            explicit_domains=domains or None,
            resume_zones=resume_zones,
            record_ids=record_ids,
        )
    if mode == "delete_zone":
        return updater.batch_delete_zone(
            whitelist=whitelist or None,
            dry_run=dry_run,
            delete_zone_completely=str(params.get("delete_zone_mode", "dns")) == "full",
            explicit_domains=domains or None,
            resume_zones=resume_zones,
        )
    if mode == "add":
        return updater.batch_add_domain_and_records(
            add_domain=params.get("add_domain"),
            add_records=params.get("add_records"),
            proxied=bool(params.get("proxied", True)),
            ttl=int(params.get("ttl", 1) or 1),
            dry_run=dry_run,
            explicit_domains=domains or None,
            resume_zones=resume_zones,
            allow_multi_value=bool(params.get("allow_multi_value", False)),
        )
    if mode == "set_attrs":
        raw = params.get("set_proxied")
        set_proxied = None if raw is None else (str(raw) == "on")
        return updater.batch_set_attrs(
            set_proxied=set_proxied,
            set_ttl=params.get("set_ttl"),
            whitelist=whitelist or None,
            record_type=record_type,
            old_content=old_content,
            dry_run=dry_run,
            include_subdomains=include_sub,
            explicit_domains=domains or None,
            resume_zones=resume_zones,
            record_ids=record_ids,
        )
    if mode == "export":
        return updater.batch_export(
            export_dir=params.get("export_dir") or "./cf_export",
            fmt=params.get("export_fmt") or "json",
            whitelist=whitelist or None,
            explicit_domains=domains or None,
            resume_zones=resume_zones,
        )
    if mode == "provision":
        return _run_provision(updater, params, domains, dry_run)
    raise ValueError(f"不支持的模式: {mode}")


def _run_provision(
    updater: Any, params: dict[str, Any], domains: list[str], dry_run: bool
) -> Any:
    """Web 侧 provision：DNS/激活/邮箱/SSL/安全/加速配置。

    dry_run 只预览待写记录与待配步骤，不调用任何写接口。
    """
    stats = engine_adapter.operation_stats()
    results: list[Any] = []
    server_ip = str(params.get("server_ip", "") or "")
    forward = str(params.get("forward_email", "") or "")
    ssl_mode = str(params.get("ssl_mode", "") or "")
    if ssl_mode and ssl_mode not in {"flexible", "full", "strict", "off"}:
        raise ValueError(f"不支持的 SSL 模式: {ssl_mode}")
    try:
        act_timeout = float(params.get("activation_timeout") or 300.0)
        act_interval = float(params.get("activation_interval") or 5.0)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"激活等待参数无效: {exc}") from exc
    if act_timeout <= 0 or act_interval <= 0:
        raise ValueError("激活等待参数必须大于 0")
    create_zone = bool(params.get("create_zone", False))
    for domain in domains:
        if updater.stop_requested():
            stats.inc_cancelled()
            results.append(
                engine_adapter.operation_result(
                    zone=domain,
                    name="",
                    record_type="ZONE",
                    old_content=None,
                    new_content=None,
                    status="cancelled",
                    message="任务被取消",
                    account=updater.account_name,
                )
            )
            continue
        try:
            zone = updater.get_zone_by_name(domain)
            if zone is None and create_zone:
                if dry_run:
                    stats.inc_dry_run()
                    results.append(
                        engine_adapter.operation_result(
                            zone=domain,
                            name=domain,
                            record_type="ZONE",
                            old_content=None,
                            new_content=None,
                            status="dry_run_add_domain",
                            message="provision 预览：将创建 zone",
                            account=updater.account_name,
                        )
                    )
                    continue
                created = updater.create_zone(domain)
                zone = created.get("result", {}) or {}
                stats.inc_created()
                results.append(
                    engine_adapter.operation_result(
                        zone=str(zone.get("name", domain)),
                        name=str(zone.get("name", domain)),
                        record_type="ZONE",
                        old_content=None,
                        new_content=None,
                        status="added_domain",
                        message="provision 已创建 zone",
                        account=updater.account_name,
                    )
                )
            if zone is None:
                stats.inc_errors()
                results.append(
                    engine_adapter.operation_result(
                        zone=domain,
                        name="",
                        record_type="ZONE",
                        old_content=None,
                        new_content=None,
                        status="error",
                        message="账号中未找到该 zone（可开启建域后重跑）",
                        account=updater.account_name,
                    )
                )
                continue
            zone_id = zone.get("id", "")
            zone_name = zone.get("name", domain)
            specs = list(params.get("add_records") or [])
            records: list[dict[str, Any]] = []
            if specs:
                for spec in specs:
                    name, rtype, content = engine_adapter.parse_add_record_spec(spec)
                    records.append(
                        {
                            "name": name,
                            "type": rtype,
                            "content": content,
                            "proxied": bool(params.get("proxied", True)),
                            "ttl": int(params.get("ttl", 1) or 1),
                            "priority": None,
                        }
                    )
            elif server_ip:
                records = engine_adapter.build_records_for_domain(
                    domain,
                    {},
                    server_ip,
                    bool(params.get("proxied", True)),
                    int(params.get("ttl", 1) or 1),
                )
            if dry_run:
                if records:
                    for record in records:
                        stats.inc_dry_run()
                        results.append(
                            engine_adapter.operation_result(
                                zone=zone_name,
                                name=str(record.get("name", "")),
                                record_type=str(record.get("type", "")),
                                old_content=None,
                                new_content=str(record.get("content", "")),
                                status="dry_run_add_record",
                                message="provision 预览",
                                account=updater.account_name,
                            )
                        )
                else:
                    stats.inc_dry_run()
                    results.append(
                        engine_adapter.operation_result(
                            zone=zone_name,
                            name=zone_name,
                            record_type="ZONE",
                            old_content=None,
                            new_content=None,
                            status="dry_run_add_record",
                            message=(
                                f"provision 预览: dns={params.get('do_dns')} "
                                f"activation={params.get('do_activation')} "
                                f"email={bool(forward)} ssl={ssl_mode or '-'}"
                            ),
                            account=updater.account_name,
                        )
                    )
                continue
            options = engine_adapter.zone_provision_options(
                records=records,
                forward_email=forward,
                ssl_mode=ssl_mode,
                do_dns=bool(params.get("do_dns", True)),
                do_activation=bool(params.get("do_activation", True)),
                do_email=bool(params.get("do_email", True)),
                do_ssl=bool(ssl_mode) and bool(params.get("do_ssl", True)),
                do_security=bool(params.get("do_security", True)),
                do_optimize=bool(params.get("do_optimize", True)),
                activation_timeout=act_timeout,
                activation_interval=act_interval,
                verbose=False,
            )
            statuses = engine_adapter.provision_zone(
                updater, zone_id, zone_name, domain, options
            )
            summary = (
                f"dns={statuses.get('record_status')} act={statuses.get('activation')} "
                f"mail={statuses.get('email_status')} ssl={statuses.get('ssl_status')} "
                f"sec={statuses.get('security_status')}"
            )
            if statuses.get("error"):
                summary += f" err={statuses['error']}"
            bad = any(
                str(v).startswith("error:")
                or str(v).startswith("pending_verification:")
                for v in [
                    statuses.get("email_status", ""),
                    statuses.get("ssl_status", ""),
                ]
            )
            if bad:
                stats.inc_errors()
            else:
                stats.inc_updated()
            results.append(
                engine_adapter.operation_result(
                    zone=zone_name,
                    name=zone_name,
                    record_type="ZONE",
                    old_content=None,
                    new_content=summary,
                    status="error" if bad else "updated",
                    message=summary,
                    account=updater.account_name,
                )
            )
        except Exception as exc:  # noqa: BLE001
            stats.inc_errors()
            results.append(
                engine_adapter.operation_result(
                    zone=domain,
                    name="",
                    record_type="ZONE",
                    old_content=None,
                    new_content=None,
                    status="error",
                    message=str(exc),
                    account=updater.account_name,
                )
            )
    return engine_adapter.batch_run_result(results, stats)
