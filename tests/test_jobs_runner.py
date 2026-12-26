# -*- coding: utf-8 -*-
"""任务执行器经受控引擎适配层的回归测试。

覆盖 run_operation_job 的 updater 构造、重试默认值、重跑过滤、账号级失败
汇总与 provision 结果映射，并守卫后端模块只经 engine_adapter 访问 cf_engine。
"""

from __future__ import annotations

import ast
import os
import sys
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend import engine_adapter  # noqa: E402
from webui.backend import jobs  # noqa: E402
from webui.backend.jobs import runner as job_runner  # noqa: E402

ACCOUNT = {"name": "t1", "auth_method": "token", "token": "dummy-token"}


class JobsRunnerAdapterTest(unittest.TestCase):
    def test_build_updater_forwards_job_options(self):
        captured: dict[str, Any] = {}

        class FakeLimiter:
            def __init__(self, min_interval: float, stop_event: Any) -> None:
                captured["limiter"] = (min_interval, stop_event)
                captured["limiter_obj"] = self

        class FakeUpdater:
            def __init__(self, **kwargs: Any) -> None:
                captured["updater"] = kwargs

        stop = threading.Event()
        with mock.patch.object(
            engine_adapter, "ApiRateLimiter", FakeLimiter
        ), mock.patch.object(
            engine_adapter, "CloudflareDNSUpdater", FakeUpdater
        ):
            updater = engine_adapter.build_updater(
                ACCOUNT,
                workers=4,
                interval=0.25,
                max_retries=3,
                stop_event=stop,
                retry_base_delay=1.5,
                retry_max_sleep=45.0,
                explicit_domains=["example.com"],
            )
        self.assertIsInstance(updater, FakeUpdater)
        self.assertEqual(captured["limiter"], (0.25, stop))
        kwargs = captured["updater"]
        self.assertEqual(kwargs["max_workers"], 4)
        self.assertEqual(kwargs["api_max_retries"], 3)
        self.assertEqual(kwargs["api_retry_base_delay"], 1.5)
        self.assertEqual(kwargs["api_retry_max_sleep"], 45.0)
        self.assertEqual(kwargs["explicit_domains"], ["example.com"])
        self.assertIs(kwargs["stop_event"], stop)
        self.assertIs(kwargs["rate_limiter"], captured["limiter_obj"])

    def test_run_operation_job_builds_updater_and_records_progress(self):
        captured: dict[str, Any] = {}

        class FakeUpdater:
            def __init__(self) -> None:
                self.progress_cb = None
                self.batch_kwargs: dict[str, Any] = {}

            def batch_update(self, **kwargs: Any) -> Any:
                self.batch_kwargs = kwargs
                stats = engine_adapter.operation_stats()
                stats.inc_dry_run()
                result = engine_adapter.operation_result(
                    zone="example.com",
                    name="www.example.com",
                    record_type="A",
                    old_content="192.0.2.10",
                    new_content="192.0.2.20",
                    status="dry_run_update",
                    account="t1",
                )
                return engine_adapter.batch_run_result([result], stats)

            def request_anomalies(self) -> list[dict[str, Any]]:
                return [{"kind": "rate_limit"}]

        fake_updater = FakeUpdater()

        def fake_build_updater(account: dict, **kwargs: Any) -> Any:
            captured["account"] = account
            captured["kwargs"] = kwargs
            return fake_updater

        job = jobs.Job(
            id="job-run-1",
            label="update",
            kind="preview",
            account_names=["t1"],
            mode="update",
        )
        with mock.patch.object(
            engine_adapter, "build_updater", side_effect=fake_build_updater
        ), mock.patch.object(job_runner.db, "audit"):
            jobs.run_operation_job(
                job,
                accounts=[ACCOUNT],
                params={
                    "mode": "update",
                    "new_content": "192.0.2.20",
                    "domains": ["example.com"],
                    "resume_entries": [("t1", "example.com")],
                },
                speed={
                    "workers": 3,
                    "interval": 0.0,
                    "max_retries": 4,
                    "retry_base": 1.5,
                    "retry_max": 30,
                },
                proxy_pool=None,
                dry_run=True,
            )

        self.assertIs(captured["account"], ACCOUNT)
        kwargs = captured["kwargs"]
        self.assertEqual(kwargs["workers"], 3)
        self.assertEqual(kwargs["interval"], 0.0)
        self.assertEqual(kwargs["max_retries"], 4)
        self.assertEqual(kwargs["retry_base_delay"], 1.5)
        self.assertEqual(kwargs["retry_max_sleep"], 30.0)
        self.assertEqual(kwargs["explicit_domains"], ["example.com"])
        self.assertIs(kwargs["stop_event"], job.stop_event)
        self.assertEqual(fake_updater.batch_kwargs["resume_zones"], {"example.com"})
        self.assertIsNotNone(fake_updater.progress_cb)
        self.assertEqual(job.status, "done")
        self.assertEqual(job.exit_code, 0)
        self.assertEqual(job.account_status, {"t1": "done"})
        self.assertEqual(job.results[0]["status"], "dry_run_update")
        self.assertEqual(job.results[0]["account"], "t1")
        self.assertEqual(job.anomalies, [{"kind": "rate_limit"}])
        self.assertFalse(job.failure_rows)
        self.assertTrue(job.verdict_lines)

    def test_run_operation_job_uses_adapter_retry_defaults(self):
        captured: dict[str, Any] = {}

        class FakeUpdater:
            def __init__(self) -> None:
                self.progress_cb = None

            def batch_update(self, **kwargs: Any) -> Any:
                return engine_adapter.batch_run_result(
                    [], engine_adapter.operation_stats()
                )

            def request_anomalies(self) -> list[dict[str, Any]]:
                return []

        def fake_build_updater(account: dict, **kwargs: Any) -> Any:
            captured.update(kwargs)
            return FakeUpdater()

        job = jobs.Job(
            id="job-run-2",
            label="update",
            kind="preview",
            account_names=["t1"],
            mode="update",
        )
        with mock.patch.object(
            engine_adapter, "build_updater", side_effect=fake_build_updater
        ), mock.patch.object(
            engine_adapter, "default_api_retry_base_delay", return_value=2.5
        ), mock.patch.object(
            engine_adapter, "default_api_retry_max_sleep", return_value=120.0
        ), mock.patch.object(job_runner.db, "audit"):
            jobs.run_operation_job(
                job,
                accounts=[ACCOUNT],
                params={"mode": "update", "new_content": "192.0.2.20"},
                speed={"workers": 1, "interval": 0},
                dry_run=True,
            )
        self.assertEqual(captured["retry_base_delay"], 2.5)
        self.assertEqual(captured["retry_max_sleep"], 120.0)
        self.assertIsNone(captured["explicit_domains"])
        self.assertEqual(job.status, "done")

    def test_run_operation_job_account_error_records_failure(self):
        class FakeUpdater:
            def __init__(self) -> None:
                self.progress_cb = None

            def batch_update(self, **kwargs: Any) -> Any:
                raise RuntimeError("模拟账号失败")

            def request_anomalies(self) -> list[dict[str, Any]]:
                return []

        job = jobs.Job(
            id="job-run-3",
            label="update",
            kind="preview",
            account_names=["t1"],
            mode="update",
        )
        with mock.patch.object(
            engine_adapter, "build_updater", return_value=FakeUpdater()
        ), mock.patch.object(job_runner.db, "audit"):
            jobs.run_operation_job(
                job,
                accounts=[ACCOUNT],
                params={"mode": "update", "new_content": "192.0.2.20"},
                speed={"workers": 1, "interval": 0},
                dry_run=True,
            )
        self.assertEqual(job.status, "failed")
        self.assertEqual(job.exit_code, 1)
        self.assertEqual(job.account_status, {"t1": "failed"})
        self.assertEqual(len(job.failure_rows), 1)
        row = job.failure_rows[0]
        self.assertEqual(row["account"], "t1")
        self.assertIn("账号级失败: 模拟账号失败", row["error"])
        self.assertTrue(row["timestamp"])
        self.assertTrue(any("未完美执行" in line for line in job.verdict_lines))

    def test_run_operation_job_provision_maps_results_and_zone_progress(self):
        captured: dict[str, Any] = {}

        class FakeUpdater:
            account_name = "t1"

            def __init__(self) -> None:
                self.progress_cb = None

            def request_anomalies(self) -> list[dict[str, Any]]:
                return []

            def stop_requested(self) -> bool:
                return False

            def get_zone_by_name(self, domain: str) -> dict[str, str]:
                return {"id": "zone-1", "name": domain}

        fake_updater = FakeUpdater()

        def fake_provision(
            updater: Any,
            zone_id: str,
            zone_name: str,
            domain: str,
            options: Any,
        ) -> dict[str, str]:
            captured["provision"] = (updater, zone_id, zone_name, domain, options)
            return {
                "record_status": "ok",
                "activation": "skipped",
                "email_status": "skipped",
                "ssl_status": "skipped",
                "security_status": "skipped",
                "error": "",
            }

        job = jobs.Job(
            id="job-run-4",
            label="provision",
            kind="execute",
            account_names=["t1"],
            mode="provision",
        )
        with mock.patch.object(
            engine_adapter, "build_updater", return_value=fake_updater
        ), mock.patch.object(
            engine_adapter, "provision_zone", side_effect=fake_provision
        ), mock.patch.object(job_runner.db, "audit"):
            jobs.run_operation_job(
                job,
                accounts=[ACCOUNT],
                params={
                    "mode": "provision",
                    "domains": ["example.com"],
                    "server_ip": "203.0.113.10",
                    "proxied": True,
                    "ttl": 60,
                    "do_dns": True,
                    "do_activation": False,
                    "do_email": False,
                    "do_ssl": False,
                    "do_security": False,
                    "do_optimize": False,
                    "activation_timeout": 30,
                    "activation_interval": 2,
                },
                speed={"workers": 1, "interval": 0},
                dry_run=False,
            )

        updater, zone_id, zone_name, domain, options = captured["provision"]
        self.assertIs(updater, fake_updater)
        self.assertEqual((zone_id, zone_name, domain), ("zone-1", "example.com", "example.com"))
        self.assertEqual(len(options.records), 2)
        self.assertEqual(options.records[0]["name"], "@")
        self.assertEqual(options.records[0]["content"], "203.0.113.10")
        self.assertEqual(options.records[0]["ttl"], 60)
        self.assertFalse(options.do_activation)
        self.assertEqual(job.status, "done")
        self.assertEqual(job.exit_code, 0)
        self.assertEqual(job.results[0]["status"], "updated")
        self.assertIn("dns=ok", job.results[0]["new"])
        self.assertEqual(job.zone_detail("t1")["rows"], [{"zone": "example.com", "state": "done"}])

    def test_run_operation_job_zone_targets_bound_per_account(self):
        accounts = [
            {"name": "t1", "auth_method": "token", "token": "dummy-token"},
            {"name": "t2", "auth_method": "token", "token": "dummy-token"},
        ]
        captured_updater: dict[str, dict[str, Any]] = {}
        captured_batch: dict[str, dict[str, Any]] = {}

        class FakeUpdater:
            def __init__(self, account_name: str) -> None:
                self.account_name = account_name
                self.progress_cb = None

            def batch_update(self, **kwargs: Any) -> Any:
                captured_batch[self.account_name] = kwargs
                return engine_adapter.batch_run_result(
                    [], engine_adapter.operation_stats()
                )

            def request_anomalies(self) -> list[Any]:
                return []

        def fake_build_updater(account: dict, **kwargs: Any) -> Any:
            name = account["name"]
            captured_updater[name] = kwargs
            return FakeUpdater(name)

        job = jobs.Job(
            id="job-zone-targets",
            label="update",
            kind="preview",
            account_names=["t1", "t2"],
            mode="update",
        )
        with mock.patch.object(
            engine_adapter, "build_updater", side_effect=fake_build_updater
        ), mock.patch.object(job_runner.db, "audit"):
            jobs.run_operation_job(
                job,
                accounts=accounts,
                params={
                    "mode": "update",
                    "new_content": "192.0.2.20",
                    "zone_targets": [
                        {"account": "t1", "zone": ""},
                        {"account": "t2", "zone": "only2.example"},
                    ],
                },
                speed={"workers": 1, "interval": 0},
                dry_run=True,
            )
        # t1 账号级目标不限制域名，t2 只接收自己的具体域名。
        self.assertIsNone(captured_updater["t1"]["explicit_domains"])
        self.assertEqual(captured_updater["t2"]["explicit_domains"], ["only2.example"])
        self.assertIsNone(captured_batch["t1"]["explicit_domains"])
        self.assertEqual(captured_batch["t2"]["explicit_domains"], ["only2.example"])
        self.assertEqual(job.account_status, {"t1": "done", "t2": "done"})
        self.assertEqual(job.status, "done")

        # 两个账号都有具体目标时互不广播，即使域名同名。
        captured_updater.clear()
        captured_batch.clear()
        job2 = jobs.Job(
            id="job-zone-targets-2",
            label="update",
            kind="preview",
            account_names=["t1", "t2"],
            mode="update",
        )
        with mock.patch.object(
            engine_adapter, "build_updater", side_effect=fake_build_updater
        ), mock.patch.object(job_runner.db, "audit"):
            jobs.run_operation_job(
                job2,
                accounts=accounts,
                params={
                    "mode": "update",
                    "new_content": "192.0.2.20",
                    "zone_targets": [
                        {"account": "t1", "zone": "shared.example"},
                        {"account": "t2", "zone": "other.example"},
                    ],
                },
                speed={"workers": 1, "interval": 0},
                dry_run=True,
            )
        self.assertEqual(captured_updater["t1"]["explicit_domains"], ["shared.example"])
        self.assertEqual(captured_updater["t2"]["explicit_domains"], ["other.example"])
        self.assertEqual(captured_batch["t1"]["explicit_domains"], ["shared.example"])
        self.assertEqual(captured_batch["t2"]["explicit_domains"], ["other.example"])

    def test_run_operation_job_forwards_record_ids(self):
        cases = [
            ("update", {"new_content": "198.51.100.10"}),
            ("set_attrs", {"set_proxied": "on"}),
            ("delete_wildcard", {}),
            ("delete_ip", {"delete_ip": "198.51.100.10"}),
        ]
        for mode, extra in cases:
            with self.subTest(mode=mode):
                captured: dict[str, Any] = {}

                class FakeUpdater:
                    def __init__(self) -> None:
                        self.progress_cb = None

                    def _record(self, name: str, **kwargs: Any) -> Any:
                        captured[name] = kwargs
                        return engine_adapter.batch_run_result(
                            [], engine_adapter.operation_stats()
                        )

                    def batch_update(self, **kwargs: Any) -> Any:
                        return self._record("batch_update", **kwargs)

                    def batch_set_attrs(self, **kwargs: Any) -> Any:
                        return self._record("batch_set_attrs", **kwargs)

                    def batch_delete_wildcard(self, **kwargs: Any) -> Any:
                        return self._record("batch_delete_wildcard", **kwargs)

                    def batch_delete_ip(self, **kwargs: Any) -> Any:
                        return self._record("batch_delete_ip", **kwargs)

                    def request_anomalies(self) -> list[dict[str, Any]]:
                        return []

                job = jobs.Job(
                    id=f"job-record-ids-{mode}",
                    label=mode,
                    kind="preview",
                    account_names=["t1"],
                    mode=mode,
                )
                with mock.patch.object(
                    engine_adapter,
                    "build_updater",
                    return_value=FakeUpdater(),
                ), mock.patch.object(job_runner.db, "audit"):
                    jobs.run_operation_job(
                        job,
                        accounts=[ACCOUNT],
                        params={
                            "mode": mode,
                            "domains": ["example.com"],
                            "record_ids": ["r1", "r2"],
                            **extra,
                        },
                        speed={"workers": 1, "interval": 0},
                        dry_run=True,
                    )
                method = f"batch_{mode}"
                self.assertEqual(captured[method]["record_ids"], {"r1", "r2"})
                self.assertEqual(job.status, "done")

    def test_backend_modules_access_engine_only_through_adapter(self):
        backend_dir = Path(engine_adapter.__file__).resolve().parent
        offenders: list[str] = []
        for path in sorted(backend_dir.rglob("*.py")):
            if path.name == "engine_adapter.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import) and any(
                    alias.name == "cf_engine" or alias.name.startswith("cf_engine.")
                    for alias in node.names
                ):
                    offenders.append(f"{path.relative_to(backend_dir)}:{node.lineno}")
                elif isinstance(node, ast.ImportFrom) and (
                    node.module == "cf_engine"
                    or str(node.module or "").startswith("cf_engine.")
                ):
                    offenders.append(f"{path.relative_to(backend_dir)}:{node.lineno}")
                elif (
                    isinstance(node, ast.Attribute)
                    and node.attr == "engine"
                    and isinstance(node.value, ast.Name)
                    and node.value.id == "engine_adapter"
                ):
                    offenders.append(f"{path.relative_to(backend_dir)}:{node.lineno}")
        self.assertEqual(offenders, [])
        self.assertFalse(
            (backend_dir.parent.parent / "cloudflare_dns_tool.py").exists()
        )


if __name__ == "__main__":
    unittest.main()
